import pytest

from app import ingest
from tests.helpers import archive


@pytest.mark.parametrize("name", ["../bad.py", "/etc/bad.py", "C:/bad.py", "src/../../bad.py"])
def test_archive_rejects_unsafe_paths(name):
    with pytest.raises(ValueError, match="unsafe path"):
        ingest.read_archive(archive({name: "print('no')"}))


def test_secret_filter_and_redaction():
    files, skipped = ingest.read_archive(
        archive(
            {
                "repo/.env": "PRIVATE_KEY=foo",
                "repo/node_modules/main.js": "secret",
                "repo/credentials.json": '{"token":"secret"}',
                "repo/main.py": 'api_key = "abcdefghijklmno"\nprint("hello")',
            }
        )
    )
    assert len(files) == 1 and skipped == 3
    assert "abcdefghijklmno" not in files[0]["content"]
    assert "[REDACTED]" in files[0]["content"]


def test_multiline_redaction_preserves_line_numbers():
    content = 'key = """-----BEGIN PRIVATE KEY-----\nsecret-value\n-----END PRIVATE KEY-----"""\ndef target():\n    return 1\n'
    redacted = ingest.redact(content)
    assert "secret-value" not in redacted
    assert content.splitlines().index("def target():") == redacted.splitlines().index("def target():")


def test_archive_size_limits(monkeypatch):
    monkeypatch.setattr(ingest, "MAX_EXPANDED", 5)
    with pytest.raises(ValueError, match="expands"):
        ingest.read_archive(archive({"test.py": "0123456789"}))


def test_chunk_boundaries_preserve_source_and_decorators():
    content = "# header\n\n@decorator\ndef example():\n    return 1\n\n" + "\n".join(
        f"value_{i} = {i}" for i in range(150)
    )
    chunks = ingest.chunk_file({"path": "test.py", "content": content})
    symbol = next(c for c in chunks if c["symbol"] == "example")
    assert symbol["start_line"] == 3
    for c in chunks:
        assert c["content"] == "\n".join(content.splitlines()[c["start_line"] - 1 : c["end_line"]])
        assert c["end_line"] - c["start_line"] < 65


def test_js_graph_resolves_relative_imports():
    files = [
        {"path": "src/app.ts", "content": "import {x} from './utils';"},
        {"path": "src/utils.ts", "content": "export const x=1;"},
    ]
    assert ingest.dependency_edges(files) == [{"source": "src/app.ts", "target": "src/utils.ts"}]
