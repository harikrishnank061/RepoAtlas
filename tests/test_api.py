from app import api, provider
from app import database as storage
from tests.helpers import archive


def test_end_to_end_demo_question_source_history_delete(client):
    response = client.post("/api/repos/demo")
    assert response.status_code == 201
    repo = response.json()
    assert repo["file_count"] == 8
    assert repo["embedding_model"] == ""
    assert client.post("/api/repos/demo").json()["id"] == repo["id"]
    prefix = f"/api/repos/{repo['id']}"
    result = client.post(
        prefix + "/ask", json={"question": "How does calculate_total apply discounts and delivery charges?"}
    ).json()
    assert result["mode"] == "evidence-only"
    assert result["sources"][0]["path"] == "shop/pricing.py"
    assert "[1]" in result["answer"]
    source = client.get(prefix + "/source", params={"path": "shop/pricing.py"}).json()
    first = result["sources"][0]
    assert (
        "\n".join(source["content"].splitlines()[first["start_line"] - 1 : first["end_line"]])
        == first["content"]
    )
    assert client.get(prefix + "/history").json()[0]["id"] == result["id"]
    edges = client.get(prefix + "/graph").json()["edges"]
    assert {"source": "shop/orders.py", "target": "shop/pricing.py"} in edges
    assert client.delete(prefix).status_code == 204
    assert client.get(prefix + "/history").status_code == 404
    with storage.database() as db:
        assert db.execute("SELECT count(*) FROM chunks").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM queries").fetchone()[0] == 0


def test_upload_and_isolation(client):
    a = client.post(
        "/api/repos/upload?name=alpha", content=archive({"a.py": "def alpha():\n    return 42"})
    ).json()
    b = client.post(
        "/api/repos/upload?name=beta", content=archive({"b.py": "def beta():\n    return 11"})
    ).json()
    result = client.post(f"/api/repos/{a['id']}/ask", json={"question": "beta"}).json()
    assert result["mode"] == "insufficient-evidence"
    assert client.get(f"/api/repos/{b['id']}/source", params={"path": "a.py"}).status_code == 404
    assert client.post("/api/repos/upload", content=b"not a zip").status_code == 400


def test_generated_answer_and_provider_fallback(client, monkeypatch):
    repo = client.post("/api/repos/demo").json()
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    monkeypatch.setattr(
        provider,
        "generate",
        lambda q, s: ("The cache expires entries during reads [1].", {"total_tokens": 20}),
    )
    path = f"/api/repos/{repo['id']}/ask"
    result = client.post(path, json={"question": "TTL cache expiration"}).json()
    assert result["mode"] == "generated" and result["usage"]["total_tokens"] == 20
    monkeypatch.setattr(provider, "generate", lambda q, s: ("Invented source [999].", {}))
    result = client.post(path, json={"question": "TTL cache expiration"}).json()
    assert result["mode"] == "evidence-only" and "citation checks" in result["warning"]


def test_ingestion_provider_failure_is_atomic(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")

    def fail(texts):
        raise provider.ProviderError("Unavailable")

    monkeypatch.setattr(provider, "embed", fail)
    assert client.post("/api/repos/demo").status_code == 502
    assert client.get("/api/repos").json() == []


def test_github_import_resolves_immutable_snapshot(client, monkeypatch):
    import httpx

    sha = "a" * 40
    zipped = archive({"sample/main.py": "def example():\n    return 1"})

    def handle(request):
        if request.url.host == "api.github.com":
            return httpx.Response(200, json={"sha": sha})
        assert request.url.host == "codeload.github.com" and sha in request.url.path
        return httpx.Response(200, content=zipped)

    original_client = httpx.Client
    monkeypatch.setattr(
        api.httpx, "Client", lambda **kwargs: original_client(transport=httpx.MockTransport(handle), **kwargs)
    )
    result = client.post("/api/repos/github", json={"url": "https://github.com/example/sample.git"})
    assert result.status_code == 201
    assert result.json()["revision"] == sha


def test_invalid_requests_and_origin_guard(client):
    assert client.post("/api/repos/github", json={"url": "http://127.0.0.1/private"}).status_code == 400
    assert client.post("/api/repos/demo", headers={"origin": "https://untrusted.example"}).status_code == 403
    repo = client.post("/api/repos/demo").json()
    assert client.post(f"/api/repos/{repo['id']}/ask", json={"question": "  "}).status_code == 400
    assert client.get("/").status_code == 200
    assert "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]
