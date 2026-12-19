"""Repository indexing and immutable snapshot persistence."""

import json
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException

from . import ingest, provider
from .config import DEMO_DEPLOYMENT
from .database import database


def repo_or_404(repo_id):
    with database() as db:
        row = db.execute("SELECT * FROM repos WHERE id=?", (repo_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Repository not found.")
    return dict(row)


def index_archive(data, name, origin="", revision=""):
    try:
        files, skipped = ingest.read_archive(
            data, strip_root=origin == "demo" or origin.startswith("https://github.com/")
        )
        chunks = [chunk for file in files for chunk in ingest.chunk_file(file)]
        if not chunks:
            raise ValueError("No indexable source chunks found.")
        if len(chunks) > ingest.MAX_CHUNKS:
            raise ValueError("Repository exceeds 3,000 chunks. Upload a smaller source subset.")
        vectors = (
            provider.embed([c["path"] + "\n" + c["content"] for c in chunks])
            if provider.configured()
            else [None] * len(chunks)
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except provider.ProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    edges = ingest.dependency_edges(files)
    repo_id = (
        uuid.uuid5(uuid.NAMESPACE_URL, "repoatlas:bundled-v1").hex if origin == "demo" else uuid.uuid4().hex
    )
    with database() as db:
        db.execute(
            "INSERT INTO repos VALUES (?,?,?,?,?,?,?,?,?)",
            (
                repo_id,
                name[:100],
                origin,
                revision,
                datetime.now(timezone.utc).isoformat(),
                len(files),
                len(chunks),
                skipped,
                provider.embedding_model() if provider.configured() else "",
            ),
        )
        db.executemany(
            "INSERT INTO files VALUES (?,?,?)", [(repo_id, f["path"], f["content"]) for f in files]
        )
        db.executemany(
            "INSERT INTO chunks(repo_id,path,start_line,end_line,symbol,content,embedding) VALUES (?,?,?,?,?,?,?)",
            [
                (
                    repo_id,
                    c["path"],
                    c["start_line"],
                    c["end_line"],
                    c["symbol"],
                    c["content"],
                    json.dumps(v) if v is not None else None,
                )
                for c, v in zip(chunks, vectors)
            ],
        )
        db.executemany(
            "INSERT INTO edges VALUES (?,?,?)", [(repo_id, e["source"], e["target"]) for e in edges]
        )
    return repo_or_404(repo_id)


def list_repos():
    with database() as db:
        return [dict(r) for r in db.execute("SELECT * FROM repos ORDER BY created_at DESC")]


def delete_repo(repo_id: str):
    if DEMO_DEPLOYMENT:
        raise HTTPException(403, "Public demo snapshots cannot be deleted.")
    repo_or_404(repo_id)
    with database() as db:
        db.execute("DELETE FROM repos WHERE id=?", (repo_id,))


def list_files(repo_id: str):
    repo_or_404(repo_id)
    with database() as db:
        return [
            dict(r)
            for r in db.execute(
                "SELECT path, length(content) AS size FROM files WHERE repo_id=? ORDER BY path", (repo_id,)
            )
        ]


def source(repo_id: str, path: str):
    repo_or_404(repo_id)
    with database() as db:
        row = db.execute(
            "SELECT path,content FROM files WHERE repo_id=? AND path=?", (repo_id, path)
        ).fetchone()
    if not row:
        raise HTTPException(404, "Source file not found.")
    return dict(row)


def graph(repo_id: str):
    files = list_files(repo_id)
    with database() as db:
        edges = [dict(r) for r in db.execute("SELECT source,target FROM edges WHERE repo_id=?", (repo_id,))]
    return {
        "nodes": [f["path"] for f in files],
        "edges": edges,
        "scope": "Statically resolved local Python and JavaScript/TypeScript imports. Dynamic imports and aliases may be missing.",
    }


def history(repo_id: str):
    repo_or_404(repo_id)
    with database() as db:
        return [
            json.loads(r["result"])
            for r in db.execute(
                "SELECT result FROM queries WHERE repo_id=? ORDER BY created_at DESC LIMIT 30", (repo_id,)
            )
        ]
