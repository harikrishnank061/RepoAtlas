from app import retrieval


def test_dense_retrieval_can_find_without_lexical_overlap():
    chunks = [
        {
            "path": "a.py",
            "symbol": "",
            "content": "def reserve(): pass",
            "start_line": 1,
            "end_line": 1,
            "embedding": [1, 0],
        },
        {
            "path": "b.py",
            "symbol": "",
            "content": "def deliver(): pass",
            "start_line": 1,
            "end_line": 1,
            "embedding": [0, 1],
        },
    ]
    assert retrieval.search(chunks, "inventory", [1, 0])[0]["path"] == "a.py"
    assert retrieval.search(chunks, "xyzzy") == []
