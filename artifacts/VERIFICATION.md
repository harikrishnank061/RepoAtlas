# Verification record

Completed locally on 2026-12-19.

| Check | Observed result |
| --- | --- |
| Isolated Python 3.13 environment | Created `.venv`; installed dependencies; recorded versions in `requirements-lock.txt` |
| Automated backend suite | **56 passed**, 93% branch-aware coverage |
| JavaScript syntax | `node --check static/app.js` passed |
| Retrieval smoke benchmark | **12 questions; hit rate @ 5 = 100%; MRR = 0.917; 15 source chunks** |
| Real browser desktop | Headless Microsoft Edge; 1440 px viewport; no JavaScript errors |
| Real browser mobile | 390 px viewport; no document-level horizontal overflow; screenshot inspected |
| Browser product workflow | **27 acceptance scenarios passed** in an isolated temporary workspace; see `uat-results.json` |
| Untrusted source rendering | Script-shaped source rendered as text; did not execute |
| Swagger API viewer | `/docs` loaded and displayed the RepoAtlas schema |
| Public GitHub integration | Live import of `pypa/sampleproject`: eight files; commit snapshot resolved; retrieval and immutable GitHub citation URLs verified; test snapshot deleted |
| TLS | Uses OS-trusted CA certificates with certificate verification enabled; resolved local Windows CA-store compatibility |
| Docker | Image built; Python 3.12 container imported bundled demo and returned expected cache source |
| Local app | Served on loopback at `http://127.0.0.1:8010` during handover |
| GitHub Actions | Public repository workflow completed successfully on the initial push |
| Vercel production | Native FastAPI deployment returned HTTP 200 for the UI, static JavaScript, health, and repository APIs |
| Live demo API | Bundled repository loaded; cited question returned the expected pricing source; public GitHub import was rejected as intended |
| Live browser | Microsoft Edge loaded the public sample repository, submitted a question, and rendered evidence and citations |

## What these checks do not prove

- No paid model API calls were made. Embedding and generation request/response contracts, persisted retrieval behavior, citation failure handling, and provider fallback are covered with mocks and deterministic vectors. Live OpenAI model quality and account compatibility remain unverified until a key is configured.
- The retrieval score is a developer-authored demo smoke benchmark. It is not an independent, held-out result or a measure of generated-answer accuracy.
- The public Vercel deployment is a limited sample demo. It has temporary serverless storage and does not support public repository imports or persistent user history.
- No production load test, independent security audit, or multi-user deployment was performed. This application intentionally targets a local single-user portfolio demonstration.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m pytest -q
node --check static/app.js
.\.venv\Scripts\python.exe scripts/evaluate.py
.\.venv\Scripts\python.exe scripts/run_uat.py
.\.venv\Scripts\python.exe scripts/check_github.py
docker compose build
```

Screenshots: `desktop.png`, `investigation.png`, and `mobile.png`. Raw benchmark: `evaluation.json`.
