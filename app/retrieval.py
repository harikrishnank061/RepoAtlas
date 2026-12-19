"""BM25 + optional dense retrieval, reciprocal rank fusion and transparent reranking."""

import math
import re
from collections import Counter

STOP = set(
    "a an the is are was were do does how what where why when which this that it to of for in on and or with from be can would should i me my we you explain show code file function please happens if change".split()
)


def tokenize(text):
    split = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return [
        t
        for t in re.findall(r"[a-zA-Z][a-zA-Z0-9]*", split.lower().replace("_", " "))
        if t not in STOP and len(t) > 1
    ]


def cosine(a, b):
    if len(a) != len(b):
        return 0.0
    denom = math.sqrt(sum(x * x for x in a) * sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / denom if denom else 0.0


def search(chunks, question, query_vector=None, limit=6):
    tokens = set(tokenize(question))
    if limit <= 0 or (not tokens and query_vector is None):
        return []
    docs = [Counter(tokenize(c["path"] + " " + c["symbol"] + " " + c["content"])) for c in chunks]
    average = sum(sum(d.values()) for d in docs) / max(len(docs), 1)
    frequencies = {t: sum(t in d for d in docs) for t in tokens}
    lexical, dense = {}, {}
    for i, (chunk, doc) in enumerate(zip(chunks, docs)):
        score = 0.0
        length = sum(doc.values())
        for term in tokens:
            count = doc.get(term, 0)
            if count:
                idf = math.log(1 + (len(docs) - frequencies[term] + 0.5) / (frequencies[term] + 0.5))
                score += idf * count * 2.5 / (count + 1.5 * (0.25 + 0.75 * length / max(average, 1)))
        lexical[i] = score
        if query_vector is not None and chunk.get("embedding"):
            dense[i] = cosine(query_vector, chunk["embedding"])
    candidates = {i for i, score in lexical.items() if score > 0}
    candidates.update(i for i, score in dense.items() if score >= 0.30)
    if not candidates:
        return []
    fused = Counter()
    for ranking in (lexical, dense):
        for rank, i in enumerate(sorted(candidates, key=lambda i: ranking.get(i, 0), reverse=True), 1):
            if ranking.get(i, 0) > 0:
                fused[i] += 1 / (60 + rank)
    for i in candidates:
        # Explicit, inspectable reranker: query coverage plus exact symbol/path overlap.
        coverage = len(tokens.intersection(docs[i])) / max(len(tokens), 1)
        names = set(tokenize(chunks[i]["path"] + " " + chunks[i]["symbol"]))
        fused[i] += 0.012 * coverage + 0.008 * len(tokens.intersection(names)) / max(len(tokens), 1)
    output = []
    for i in sorted(candidates, key=lambda i: fused[i], reverse=True):
        c = chunks[i]
        if any(
            s["path"] == c["path"]
            and min(s["end_line"], c["end_line"]) - max(s["start_line"], c["start_line"]) > 15
            for s in output
        ):
            continue
        output.append(
            {k: v for k, v in c.items() if k != "embedding"}
            | {
                "score": round(fused[i], 5),
                "bm25": round(lexical[i], 3),
                "similarity": round(dense[i], 3) if i in dense else None,
            }
        )
        if len(output) == limit:
            break
    return output
