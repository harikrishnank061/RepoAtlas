"""HTTP endpoints. Business logic lives in repositories and questions."""

import io
import json
import os
import re
import ssl
import zipfile

import httpx
from fastapi import APIRouter, HTTPException, Request

from . import ingest, provider, questions, repositories
from .config import DEMO_DEPLOYMENT, ROOT
from .database import database
from .repositories import index_archive, repo_or_404
from .schemas import GithubInput

router = APIRouter()


@router.get("/api/health")
def health():
    return {
        "status": "ok",
        "generation": "openai" if provider.configured() else "evidence-only",
        "model": os.getenv("OPENAI_MODEL", "gpt-4.1-mini") if provider.configured() else None,
        "deployment": "demo" if DEMO_DEPLOYMENT else "local",
    }


@router.post("/api/repos/demo", status_code=201)
def load_demo():
    with database() as db:
        existing = db.execute(
            "SELECT id FROM repos WHERE origin='demo' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    if existing:
        return repo_or_404(existing["id"])
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for path in sorted((ROOT / "demo").rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, "atlas-shop/" + path.relative_to(ROOT / "demo").as_posix())
    return index_archive(stream.getvalue(), "atlas-shop", "demo", "bundled-v1")


@router.post("/api/repos/upload", status_code=201)
async def upload(request: Request, name: str = "uploaded-repository"):
    if DEMO_DEPLOYMENT:
        raise HTTPException(
            403, "Public demo accepts the bundled sample only. Run locally to import your own repository."
        )
    name = name.strip()
    if not name or len(name) > 100 or any(ord(c) < 32 for c in name):
        raise HTTPException(400, "Repository name must contain 1–100 printable characters.")
    data = bytearray()
    async for part in request.stream():
        data.extend(part)
        if len(data) > ingest.MAX_ARCHIVE:
            raise HTTPException(413, "Archive exceeds the 20 MB upload limit.")
    from starlette.concurrency import run_in_threadpool

    return await run_in_threadpool(index_archive, bytes(data), name, "upload", "")


@router.post("/api/repos/github", status_code=201)
def github_repo(body: GithubInput):
    if DEMO_DEPLOYMENT:
        raise HTTPException(
            403, "Public demo accepts the bundled sample only. Run locally to import a GitHub repository."
        )
    match = re.fullmatch(
        r"https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?", body.url.strip()
    )
    if not match:
        raise HTTPException(400, "Use a public repository URL such as https://github.com/owner/repository.")
    owner, name = match.groups()
    if owner in {".", ".."} or name in {".", ".."} or ".." in body.branch:
        raise HTTPException(400, "Invalid repository or branch.")
    if body.branch and not re.fullmatch(r"[A-Za-z0-9_./-]+", body.branch):
        raise HTTPException(400, "Invalid branch name.")
    try:
        with httpx.Client(
            timeout=45,
            verify=ssl.create_default_context(),
            follow_redirects=False,
            headers={"User-Agent": "RepoAtlas/1.0"},
        ) as client:
            from urllib.parse import quote

            ref = quote(body.branch or "HEAD", safe="")
            response = client.get(f"https://api.github.com/repos/{owner}/{name}/commits/{ref}")
            response.raise_for_status()
            sha = response.json()["sha"]
            if not re.fullmatch(r"[a-f0-9]{40}", sha):
                raise ValueError("Invalid revision")
            data = bytearray()
            with client.stream("GET", f"https://codeload.github.com/{owner}/{name}/zip/{sha}") as download:
                download.raise_for_status()
                for part in download.iter_bytes():
                    data.extend(part)
                    if len(data) > ingest.MAX_ARCHIVE:
                        raise HTTPException(
                            413, "Repository archive exceeds 20 MB. Upload a smaller source ZIP."
                        )
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        raise HTTPException(
            400,
            "Unable to download this public repository. Check the URL and branch, or upload a ZIP. GitHub may be rate limiting requests.",
        ) from exc
    return index_archive(bytes(data), f"{owner}/{name}", f"https://github.com/{owner}/{name}", sha)


@router.get("/api/evaluation")
def evaluation():
    path = ROOT / "artifacts" / "evaluation.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "status": "not-run",
        "message": "Run python scripts/evaluate.py to generate the bundled retrieval benchmark.",
    }


router.add_api_route("/api/repos", repositories.list_repos, methods=["GET"])
router.add_api_route("/api/repos/{repo_id}", repositories.delete_repo, methods=["DELETE"], status_code=204)
router.add_api_route("/api/repos/{repo_id}/files", repositories.list_files, methods=["GET"])
router.add_api_route("/api/repos/{repo_id}/source", repositories.source, methods=["GET"])
router.add_api_route("/api/repos/{repo_id}/graph", repositories.graph, methods=["GET"])
router.add_api_route("/api/repos/{repo_id}/history", repositories.history, methods=["GET"])
router.add_api_route("/api/repos/{repo_id}/ask", questions.ask, methods=["POST"])
