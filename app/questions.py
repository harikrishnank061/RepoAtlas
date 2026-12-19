"""Retrieval orchestration, answer validation, and investigation history."""

import json
import re
import time
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException

from . import provider, retrieval
from .database import database
from .repositories import repo_or_404
from .schemas import QuestionInput


def retrieve(repo_id, question):
    repo = repo_or_404(repo_id)
    with database() as db:
        chunks = [dict(r) for r in db.execute("SELECT * FROM chunks WHERE repo_id=?", (repo_id,))]
    for c in chunks:
        c["embedding"] = json.loads(c["embedding"]) if c["embedding"] else None
    vector = None
    warning = None
    if repo["embedding_model"] and provider.configured():
        if repo["embedding_model"] == provider.embedding_model():
            try:
                vector = provider.embed([question])[0]
            except provider.ProviderError as exc:
                warning = str(exc) + " Using lexical retrieval."
        else:
            warning = "Embedding model changed. Re-import this repository to enable dense retrieval."
    results = retrieval.search(chunks, question, vector)
    for index, result in enumerate(results, 1):
        result["citation"] = index
        if repo["origin"].startswith("https://github.com/"):
            from urllib.parse import quote

            result["url"] = (
                f"{repo['origin']}/blob/{repo['revision']}/{quote(result['path'])}#L{result['start_line']}-L{result['end_line']}"
            )
    return results, "hybrid" if vector is not None else "BM25 + symbol reranking", warning


def ask(repo_id: str, body: QuestionInput):
    started = time.perf_counter()
    question = body.question.strip()
    if len(question) < 2:
        raise HTTPException(400, "Enter a question with at least two characters.")
    sources, method, warning = retrieve(repo_id, question)
    usage, mode = {}, "evidence-only"
    if not sources:
        answer = "I could not find supporting evidence in this repository. Try naming a function, module, or feature."
        mode = "insufficient-evidence"
    elif provider.configured():
        try:
            answer, usage = provider.generate(question, sources)
            ids = [int(n) for n in re.findall(r"\[(\d+)\]", answer)]
            if not ids or any(n < 1 or n > len(sources) for n in ids):
                raise provider.ProviderError("Generated answer did not pass citation checks.")
            mode = "generated"
        except provider.ProviderError as exc:
            warning = str(exc) + " Showing retrieved evidence instead."
            answer = evidence_answer(sources)
    else:
        answer = evidence_answer(sources)
    result = {
        "answer": answer,
        "sources": sources,
        "mode": mode,
        "retrieval": method,
        "warning": warning,
        "usage": usage,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "question": question,
        "id": uuid.uuid4().hex,
    }
    with database() as db:
        db.execute(
            "INSERT INTO queries VALUES (?,?,?,?,?)",
            (result["id"], repo_id, question, json.dumps(result), datetime.now(timezone.utc).isoformat()),
        )
    return result


def evidence_answer(sources):
    return (
        "Evidence-only mode: these are matching source locations, not an AI-generated explanation.\n\n"
        + "\n\n".join(
            f"[{i}] {s['path']} · lines {s['start_line']}–{s['end_line']}"
            + (f" · {s['symbol']}" if s["symbol"] else "")
            for i, s in enumerate(sources, 1)
        )
    )
