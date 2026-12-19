from app import provider


def test_provider_adapter_contract(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-not-real")
    requests = []

    def fake_post(url, **kwargs):
        import httpx

        requests.append((url, kwargs["json"]))
        if url.endswith("embeddings"):
            return httpx.Response(
                200,
                json={"data": [{"index": 1, "embedding": [0, 1]}, {"index": 0, "embedding": [1, 0]}]},
                request=httpx.Request("POST", url),
            )
        return httpx.Response(
            200,
            json={
                "output": [{"type": "message", "content": [{"type": "output_text", "text": "Answer [1]"}]}],
                "usage": {"total_tokens": 7},
            },
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(provider.httpx, "post", fake_post)
    assert provider.embed(["a", "b"]) == [[1, 0], [0, 1]]
    answer, usage = provider.generate(
        "question", [{"path": "a.py", "start_line": 1, "end_line": 2, "content": "x=1"}]
    )
    assert answer == "Answer [1]" and usage["total_tokens"] == 7
    assert requests[-1][1]["store"] is False
