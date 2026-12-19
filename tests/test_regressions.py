"""Failure paths and regression cases discovered during the release audit."""

import io
import json
import stat
import zipfile

import httpx
import pytest

from app import database as storage
from app import ingest, provider, retrieval
from tests.helpers import archive


def test_uploaded_paths_are_preserved_and_github_wrapper_is_explicit():
    data = archive({"src/main.py": "x = 1"})
    assert ingest.read_archive(data)[0][0]["path"] == "src/main.py"
    assert ingest.read_archive(data, strip_root=True)[0][0]["path"] == "main.py"


def test_duplicate_paths_are_rejected():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        z.writestr("a.py", "x=1")
        with pytest.warns(UserWarning, match="Duplicate"):
            z.writestr("a.py", "x=2")
    with pytest.raises(ValueError, match="duplicate"):
        ingest.read_archive(stream.getvalue())


def test_binary_symlinks_and_large_files_are_skipped(monkeypatch):
    monkeypatch.setattr(ingest, "MAX_FILE", 50)
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        link = zipfile.ZipInfo("link.py")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        z.writestr(link, "../secret")
        z.writestr("binary.py", b"\xff\xfe\x00")
        z.writestr("large.py", "x" * 60)
        z.writestr("good.py", "x=1")
    files, skipped = ingest.read_archive(stream.getvalue())
    assert [f["path"] for f in files] == ["good.py"] and skipped == 3


@pytest.mark.parametrize("files", [{"photo.png": "pixels"}, {"a.py": "  "}, {"a.py": "x\x00y"}])
def test_archives_with_no_usable_source_fail(files):
    with pytest.raises(ValueError, match="No supported"):
        ingest.read_archive(archive(files))


def test_archive_count_limit(monkeypatch):
    monkeypatch.setattr(ingest, "MAX_FILES", 1)
    with pytest.raises(ValueError, match="Too many supported"):
        ingest.read_archive(archive({"a.py": "x=1", "b.py": "x=2"}))


def test_corrupted_compression_fails_without_partial_publication(client):
    data = bytearray(archive({"a.py": "x=1"}))
    # Unsupported ZIP compression method in both local and directory records.
    data[8:10] = (99).to_bytes(2, "little")
    central = data.index(b"PK\x01\x02")
    data[central + 10 : central + 12] = (99).to_bytes(2, "little")
    assert client.post("/api/repos/upload", content=bytes(data)).status_code == 400
    assert client.get("/api/repos").json() == []


def test_upload_body_limit(client, monkeypatch):
    monkeypatch.setattr(ingest, "MAX_ARCHIVE", 10)
    assert client.post("/api/repos/upload", content=b"x" * 11).status_code == 413


@pytest.mark.parametrize("name", ["", "   ", "x" * 101, "bad\nname"])
def test_upload_name_validation(client, name):
    response = client.post("/api/repos/upload", params={"name": name}, content=archive({"a.py": "x=1"}))
    assert response.status_code == 400


def test_chunk_limit_is_atomic(client, monkeypatch):
    monkeypatch.setattr(ingest, "MAX_CHUNKS", 1)
    assert client.post("/api/repos/demo").status_code == 400
    assert client.get("/api/repos").json() == []


def test_invalid_python_falls_back_to_line_chunks():
    file = {"path": "broken.py", "content": "def invalid(\n  return 1"}
    assert ingest.chunk_file(file)[0]["content"] == file["content"]
    assert ingest.dependency_edges([file]) == []


def test_empty_and_zero_limit_retrieval():
    assert retrieval.search([], "hello") == []
    assert retrieval.search([], "the and is") == []
    assert retrieval.cosine([0, 0], [1, 1]) == 0
    assert retrieval.cosine([1], [1, 2]) == 0
    chunks = [
        {"path": "a.py", "symbol": "", "content": "x", "start_line": 1, "end_line": 1, "embedding": [1, 0]}
    ]
    assert retrieval.search(chunks, "the", query_vector=[1, 0])[0]["path"] == "a.py"
    assert retrieval.search(chunks, "x", limit=0) == []


def test_missing_repository_endpoints(client):
    for endpoint in ("files", "graph", "history", "source?path=a.py"):
        assert client.get("/api/repos/missing/" + endpoint).status_code == 404
    assert client.delete("/api/repos/missing").status_code == 404
    assert client.post("/api/repos/missing/ask", json={"question": "hello"}).status_code == 404


def test_database_rollback(client):
    with pytest.raises(RuntimeError):
        with storage.database() as db:
            db.execute("INSERT INTO repos(id,name) VALUES (?,?)", ("rollback", "rollback"))
            raise RuntimeError("Interrupted write")
    assert client.get("/api/repos").json() == []


def test_host_validation_and_same_origin(client):
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert client.post("/api/repos/demo", headers={"origin": "http://testserver"}).status_code == 201


@pytest.mark.parametrize(
    "url,branch",
    [
        ("https://github.com/a/b/tree/main", ""),
        ("https://github.com/a/b", "../private"),
        ("https://github.com/a/b", "main?x=1"),
        ("https://github.com/../repo", ""),
    ],
)
def test_invalid_github_inputs(client, url, branch):
    assert client.post("/api/repos/github", json={"url": url, "branch": branch}).status_code == 400


def test_hybrid_pipeline_persists_vectors_and_falls_back(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-placeholder")
    monkeypatch.setattr(provider, "embed", lambda texts: [[1.0, 0.0] for _ in texts])
    monkeypatch.setattr(provider, "generate", lambda q, s: ("The supplied implementation is here [1].", {}))
    repo = client.post("/api/repos/demo").json()
    path = f"/api/repos/{repo['id']}/ask"
    result = client.post(path, json={"question": "cache expiration"}).json()
    assert result["retrieval"] == "hybrid" and result["mode"] == "generated"
    with storage.database() as db:
        assert json.loads(db.execute("SELECT embedding FROM chunks LIMIT 1").fetchone()[0]) == [1.0, 0.0]

    def fail(texts):
        raise provider.ProviderError("Model service unavailable")

    monkeypatch.setattr(provider, "embed", fail)
    result = client.post(path, json={"question": "cache expiration"}).json()
    assert result["retrieval"].startswith("BM25") and "lexical" in result["warning"]
    monkeypatch.setenv("OPENAI_EMBEDDING_MODEL", "another-model")
    result = client.post(path, json={"question": "cache expiration"}).json()
    assert "model changed" in result["warning"]


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"data": None},
        {"data": [{}]},
        {"data": [{"index": 0, "embedding": []}]},
        {"data": [{"index": 0, "embedding": [float("nan")]}]},
        {"data": [{"index": 0, "embedding": ["1"]}]},
        {"data": [{"index": 1, "embedding": [1]}]},
    ],
)
def test_malformed_embeddings_are_provider_errors(monkeypatch, body):
    monkeypatch.setattr(provider, "request", lambda *args: body)
    with pytest.raises(provider.ProviderError):
        provider.embed(["input"])


def test_inconsistent_embedding_dimensions_rejected(monkeypatch):
    monkeypatch.setattr(
        provider,
        "request",
        lambda *args: {"data": [{"index": 0, "embedding": [1]}, {"index": 1, "embedding": [1, 0]}]},
    )
    with pytest.raises(provider.ProviderError):
        provider.embed(["one", "two"])


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"output": None},
        {"output": [None]},
        {"output": [{"type": "message", "content": [{"type": "output_text"}]}]},
    ],
)
def test_malformed_generation_is_provider_error(monkeypatch, body):
    monkeypatch.setattr(provider, "request", lambda *args: body)
    with pytest.raises(provider.ProviderError):
        provider.generate("hello", [])


@pytest.mark.parametrize("status,body", [(401, {"error": "private body"}), (200, []), (429, {})])
def test_provider_http_failures_do_not_leak_secrets(monkeypatch, status, body):
    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-placeholder")
    monkeypatch.setattr(
        provider.httpx,
        "post",
        lambda url, **kwargs: httpx.Response(status, json=body, request=httpx.Request("POST", url)),
    )
    with pytest.raises(provider.ProviderError) as error:
        provider.request("embeddings", {})
    assert "unit-test-placeholder" not in str(error.value)
    assert "private body" not in str(error.value)
