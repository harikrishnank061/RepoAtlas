# RepoAtlas

**Understand the code behind the answer.** A full-stack, source-grounded codebase intelligence product with repository ingestion, retrieval-augmented answers, exact citations, source exploration, dependency maps, and reproducible evaluation.

**[Try the live sample demo](https://repoatlas-tau.vercel.app)** · [View UAT results](artifacts/uat-results.json)

![RepoAtlas desktop workspace](artifacts/desktop.png)

## Live demonstration

The [Vercel deployment](https://repoatlas-tau.vercel.app) is a **public sample demo**: it loads the bundled Atlas Shop codebase and supports questions, citations, source browsing, dependency mapping, and the evaluation view. The serverless filesystem is temporary, so investigation history can reset between instances or deployments. Public uploads, GitHub imports, and deletion are disabled there. Run locally for the complete import workflow and persistent SQLite snapshots. Live model generation requires your own API key in a local installation; the public demo is deliberately evidence-only.

## Start in Windows

```powershell
git clone https://github.com/harikrishnank061/RepoAtlas.git
cd RepoAtlas
.\start.ps1
```

Open **http://127.0.0.1:8010**, select **Try sample repository**, and ask: **What happens to inventory when a payment is declined?**

The launcher creates an isolated Python environment and installs dependencies. Python 3.10+ and an internet connection for the first installation are required. No Node build, cloud database, or API key is required for the offline evidence workflow.

### Project layout

```text
RepoAtlas/
├── app/                  FastAPI routes, indexing, retrieval, persistence, model adapter
├── static/               Responsive browser interface
├── demo/                 Fictional Atlas Shop repository
├── tests/                Isolated API, ingestion, retrieval, provider, regression tests
├── scripts/              Benchmark, browser UAT, live GitHub check, UAT launcher
├── artifacts/            Screenshots, benchmark, UAT and verification reports
├── .github/workflows/     CI checks
├── Dockerfile             Container image
├── compose.yaml           Local container orchestration
├── pyproject.toml         Python runtime dependencies and tool configuration
└── README.md              Setup, architecture, validation, and limits
```

Manual setup (also works on macOS/Linux):

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt -c requirements-lock.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

## Two explicit operating modes

| Capability | No API key | OpenAI key configured |
| --- | --- | --- |
| ZIP / public GitHub ingestion | Yes | Yes |
| Code chunks and exact source citations | Yes | Yes |
| BM25 and symbol-aware reranking | Yes | Yes |
| Dense embeddings and rank fusion | No | Yes, for repositories imported in AI mode |
| Generated explanations | No: source evidence is shown explicitly | Yes, grounded in retrieved chunks |
| Source browser, graph, history, Markdown export | Yes | Yes |

To enable the complete RAG pipeline, copy `.env.example` to `.env`, set `OPENAI_API_KEY`, and restart the server. Model names are configurable. Import a fresh repository snapshot to create embeddings; previously indexed offline snapshots remain lexical. Changing embedding models also requires re-importing. API usage is billed by your provider. Indexed source chunks are sent to OpenAI for embeddings; questions and retrieved context are sent for generation. No paid calls are needed to try the bundled demonstration.

The UI labels evidence-only results clearly. There is no fabricated offline AI answer. Generation failures or invalid citation numbers fall back to retrieved evidence with a visible warning. Citation validation checks reference IDs, not whether every claim is semantically supported.

## Product walkthrough

1. **Connect:** Import a public GitHub URL (optional branch/ref), upload a ZIP, or load Atlas Shop.
2. **Investigate:** Ask a question. Review the generation mode, retrieval method, latency, and ranked sources.
3. **Verify:** Click `[1]` or a source card to view the exact highlighted lines.
4. **Explore:** Browse files and filter paths in the source explorer.
5. **Trace:** Choose a module in the dependency map. Inspect direct imports and reverse dependents.
6. **Keep:** Reopen previous questions or export an investigation to Markdown.
7. **Measure:** Open Evaluation to inspect the bundled expected-file retrieval benchmark.

GitHub imports resolve to immutable commit snapshots. Exported GitHub citations link to that commit, so line references survive later repository changes. ZIP archives remain local snapshots with line references inside the app.

## Architecture

```mermaid
flowchart LR
    UI[Browser UI] --> API[FastAPI]
    ZIP[Source ZIP] --> Ingest[Bounded archive reader]
    GH[Public GitHub commit archive] --> Ingest
    Ingest --> Chunks[AST and line-aware chunks]
    Ingest --> Graph[Static import graph]
    Chunks --> DB[(SQLite snapshots and history)]
    Graph --> DB
    Chunks -. AI mode .-> Emb[OpenAI embeddings]
    Emb --> DB
    API --> Search[BM25 and optional dense retrieval]
    DB --> Search
    Search --> Rank[Rank fusion and symbol reranking]
    Rank --> Evidence[Cited evidence]
    Evidence -. AI mode .-> LLM[OpenAI Responses API]
    LLM --> Check[Citation ID validation]
    Check --> UI
    Evidence --> UI
```

**Backend:** Python, FastAPI, SQLite (WAL, foreign keys, atomic indexing), httpx. **Frontend:** responsive vanilla JavaScript, CSS, accessible semantic HTML and SVG. No client secrets; the main product UI has no CDN dependencies. The optional Swagger API viewer at `/docs` loads viewer assets from jsDelivr. **Retrieval:** identifier-aware tokenization, BM25, optional dense cosine ranking, reciprocal rank fusion, deterministic query-coverage and symbol/path reranking. The reranker is a transparent heuristic, not a trained cross-encoder.

Python files use AST boundaries for top-level functions/classes, preserving decorators. Large sections use overlapping windows. Other languages use recognized declaration boundaries where possible and line windows otherwise. Line numbers refer to the indexed, redacted snapshot. Dependency resolution supports local Python and relative JS/TS imports; it is not whole-program static analysis.

## Verification and evaluation

```sh
pip install -r requirements-dev.txt -c requirements-lock.txt
python -m pytest -q
node --check static/app.js
python scripts/evaluate.py
```

The test suite covers archive safety and bounds, source isolation, exact citation ranges, chunking, dependency resolution, idempotent demo import, delete cascades, provider contracts and fallback, immutable GitHub snapshots, and the end-to-end API workflow. Provider calls and GitHub networking are mocked in unit tests. See `artifacts/VERIFICATION.md` and `artifacts/uat-results.json` for checks actually performed during development.

For real-browser acceptance checks, install `requirements-uat.txt` and run `python scripts/run_uat.py`. It launches an isolated temporary server and database, then uses installed Microsoft Edge by default. Alternatively run `playwright install chromium` and set `BROWSER_CHANNEL=chromium`. Desktop/mobile screenshots and the machine-readable UAT report are written to `artifacts/`. `requirements-lock.txt` records the tested Python dependency versions and is used as an installation constraint by the launcher and Docker build.

`scripts/evaluate.py` writes `artifacts/evaluation.json`, which powers the Evaluation tab. It measures expected-file hit rate at five results and mean reciprocal rank on 12 developer-authored questions over the eight-file demo. This is a small smoke benchmark, not a held-out accuracy claim. It does not measure answer faithfulness, dense retrieval quality, or performance on arbitrary repositories.

## API

Interactive schema: **http://127.0.0.1:8010/docs**

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Status and configured generation mode |
| `GET /api/repos` | Indexed snapshots |
| `POST /api/repos/demo` | Import bundled sample |
| `POST /api/repos/github` | Import `{ "url": "…", "branch": "…" }` |
| `POST /api/repos/upload?name=…` | Raw ZIP request body |
| `POST /api/repos/{id}/ask` | Ask `{ "question": "…" }` |
| `GET /api/repos/{id}/source?path=…` | Read indexed source |
| `GET /api/repos/{id}/files` | Browse source paths |
| `GET /api/repos/{id}/graph` | Static import relationships |
| `GET /api/repos/{id}/history` | Last 30 investigations |
| `DELETE /api/repos/{id}` | Delete snapshot and its records |
| `GET /api/evaluation` | Bundled benchmark report |

## Docker

```sh
docker compose up --build
```

The container runs as an unprivileged user. Compose binds only to loopback and persists snapshots in a named volume. This is a **single-user local application**, not a public multi-tenant service. Add authentication, authorization, request quotas, a queue for indexing, deployment-specific host restrictions, and operational monitoring before exposing it publicly. Docker configuration is included; consult the verification record for whether it was run in this environment.

## Scope and engineering tradeoffs

- ZIP input is capped at 20 MB compressed / 40 MB expanded; supported files at 1,500; chunks at 3,000; each source file at 200 KB. Excluded files are counted.
- Archives are never extracted, and repository code is never imported or executed. Symlinks, traversal paths, hidden files, dependency/build folders, and known credential files are excluded or rejected.
- Common credential patterns are redacted as defense in depth. This is **not a comprehensive secret scanner**; upload only source you intend to index. Source and history are stored in plaintext SQLite.
- GitHub import supports public repositories only. API rate limits or oversized archives can require a smaller ZIP upload.
- Indexing is synchronous per request, with atomic publication after completion. Small repositories are the target; lexical statistics and vector scores are computed per query. Larger-scale deployments should use a persistent inverted index/vector database and background jobs.
- Snapshots are immutable. Re-import to refresh; there is no webhook or incremental indexing.
- Dependency graphs resolve direct local imports; aliases, dynamic dependencies, and other languages may be absent. Graphs show at most six neighbors on each side, while the lists show all direct neighbors.
- Questions are independent, with saved history for replay. There is no conversational memory or automatic follow-up rewriting.
- The bundled sample is fictional and designed for demonstrations. It is not production commerce software.

## Portfolio presentation

Use a three-minute walkthrough: import the demo → investigate a payment failure → open source citations → explore the order module's dependencies → show evaluation limitations. Then import this project itself or another small public repository to demonstrate ingestion beyond the sample.

Discuss the design choices: immutable snapshots for stable citations, transaction-safe publication, truthful offline fallback, heuristic versus learned reranking, and why an expected-file smoke test is not enough to establish answer quality. Report measured results rather than claiming universal accuracy.

