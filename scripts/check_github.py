"""Optional live integration check. Downloads a small public repository; no paid API calls."""

import os

import httpx

base = os.getenv("REPOATLAS_URL", "http://127.0.0.1:8010")
with httpx.Client(base_url=base, timeout=120) as client:
    health = client.get("/api/health").json()
    if health["generation"] != "evidence-only":
        raise SystemExit("Run this check without an API key to avoid paid embedding calls.")
    response = client.post("/api/repos/github", json={"url": "https://github.com/pypa/sampleproject"})
    response.raise_for_status()
    repo = response.json()
    try:
        assert len(repo["revision"]) == 40
        result = client.post(f"/api/repos/{repo['id']}/ask", json={"question": "sample package"})
        result.raise_for_status()
        assert result.json()["sources"]
        assert all(repo["revision"] in s["url"] for s in result.json()["sources"])
        print(
            f"Live GitHub import passed: {repo['file_count']} files; immutable snapshot citations verified."
        )
    finally:
        client.delete(f"/api/repos/{repo['id']}").raise_for_status()
