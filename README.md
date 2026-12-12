# Samarth eGov AI

Samarth eGov AI is a local-first retrieval-augmented chatbot for Samarth eGov PDF and DOCX manuals. It extracts page- and section-aware text, indexes chunks in ChromaDB, retrieves relevant context with cosine search and Maximal Marginal Relevance (MMR), and generates grounded responses with Ollama. The FastAPI app includes a browser chat UI, conversation history, citations, document preview, manual upload and re-indexing, and SSE streaming.

## Stack

- FastAPI and Uvicorn
- Ollama (`qwen2.5:3b` for chat, `nomic-embed-text` for embeddings)
- ChromaDB with a persistent local cosine index
- SQLite via SQLAlchemy (WAL mode)
- PyMuPDF for PDF extraction; `python-docx` for DOCX extraction
- Vanilla JavaScript frontend served by FastAPI

## Requirements

- Python 3.10 or later
- [Ollama](https://ollama.com/) installed and running locally
- The chat and embedding models listed above

Pull the models once:

```powershell
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
```

## Install and configure

From the repository root, create and activate a virtual environment, then install the application dependencies:

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
python -m pip install fastapi "uvicorn[standard]" ollama chromadb pymupdf python-docx sqlalchemy httpx python-dotenv numpy
```

Copy `.env.example` to `.env` if you want to change the local defaults. The app reads settings from `app/core/config.py`; `.env` values override those defaults. Put manuals in `data/manuals/`, or upload them through the web UI after starting the app.

## Index manuals

Run ingestion from the repository root:

```powershell
python -m app.ingest
```

The app stores vectors in `chroma_db/` and document metadata in `data/samarth_ai.db`.

The default collection is `samarth_manuals_cosine`, created with cosine distance. ChromaDB cannot change an existing collection's distance metric in place. When upgrading from the old `samarth_manuals` collection, the new collection will be populated when you run ingestion. The embedding model remains `nomic-embed-text`.

## Run locally

Start one Uvicorn process from the repository root:

```powershell
venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

For development with automatic reload:

```powershell
venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Use a single process. Do not add Uvicorn workers: ChromaDB `PersistentClient` is not safe for multiple application processes.

- Chat UI: <http://127.0.0.1:8000>
- API docs: <http://127.0.0.1:8000/docs>
- Liveness: <http://127.0.0.1:8000/health/live>
- Readiness: <http://127.0.0.1:8000/health/ready>

## API overview

- `POST /api/v1/chat` — non-streaming chat response
- `POST /api/v1/chat/stream` — SSE chat stream
- `POST /chat` — legacy non-streaming chat route
- `GET/POST /api/v1/conversations`, `GET/PATCH/DELETE /api/v1/conversations/{id}` — conversation management
- `POST /api/v1/messages/{id}/feedback` — submit thumbs feedback and an optional comment
- `GET /api/v1/documents` — list indexed manuals
- `POST /api/v1/documents/upload` — upload a PDF or DOCX manual
- `POST /api/v1/documents/ingest` — index manuals from `data/manuals/`
- `POST /api/v1/documents/{filename}/reingest` — re-index one manual
- `GET /api/v1/documents/{filename}/file` — retrieve a manual file
- `DELETE /api/v1/documents/{filename}` — delete a manual and its vectors
- `GET /api/v1/jobs/{job_id}` — check ingestion job progress

Chat requests use an in-memory sliding-window limit per client IP. Ollama work is bounded by an async concurrency limiter; when the queue stays full past its wait limit, non-streaming chat returns HTTP 429 and streaming chat sends an SSE error event. Both limits are process-local and reset when the app restarts.

Example non-streaming request:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/v1/chat `
  -H "Content-Type: application/json" `
  -d '{"question":"How do I import students?"}'
```

## Evaluation benchmark

Fill in the 50 question slots in `eval/questions.json`. Each entry has an ID, question, expected source, expected page or section, and an `answerable` flag. Include questions with `"answerable": false` to check whether retrieval returns context for questions the manuals cannot answer.

Run the benchmark after the manuals are indexed and Ollama is running:

```powershell
python eval/run_eval.py
```

The runner calls retrieval only; it does not generate answers with the LLM. For unanswerable questions, a “wrong answer” is therefore a proxy: it counts when retrieval returns context. Blank questions are skipped. Hit@k uses answerable questions with both expected source and expected page/section filled in; source-only hit rate uses answerable questions with an expected source.

Override retrieval settings to compare runs:

```powershell
python eval/run_eval.py --top-k 4 --fetch-k 12 --mmr-lambda 0.65 --min-relevance-score 0.60
```

The runner also accepts `--questions PATH` to select another benchmark file and `--hybrid` or `--no-hybrid` to choose retrieval mode. `--top-k`, `--fetch-k`, `--mmr-lambda`, and `--min-relevance-score` override the matching settings for one run. For example:

```powershell
python eval/run_eval.py --hybrid --top-k 4 --fetch-k 12 --mmr-lambda 0.65 --min-relevance-score 0.60
```

Results are printed as a summary table and saved under `eval/results/` with a UTC timestamp. You can also pass a different benchmark file with `--questions path\to\questions.json`.

## Load test

With the server running, send parallel requests to the non-streaming endpoint:

```powershell
venv\Scripts\python.exe scripts/load_test.py --url http://127.0.0.1:8000/api/v1/chat --requests 20 --concurrency 8
```

The script reports status counts, HTTP 429 responses, error rate, and p50/p95 latency. To test streaming, point it at the stream endpoint and add `--stream`:

```powershell
venv\Scripts\python.exe scripts/load_test.py --url http://127.0.0.1:8000/api/v1/chat/stream --stream --requests 20 --concurrency 8
```

Use `--question` to change the prompt. Keep request counts modest on a local Ollama instance because model generation is resource intensive.

## Configuration

### Demo settings

The `.env.example` demo defaults use `MIN_RELEVANCE_SCORE=0.60`, `CONTEXT_SCORE_MARGIN=0.0`, `MAX_HISTORY_CHARS=1000`, `OLLAMA_MAX_CONCURRENT=1`, and `OLLAMA_KEEP_ALIVE=24h`. Copy the file to `.env` and adjust these values for local runs.

Common `.env` settings and defaults:

| Setting | Default | Purpose |
| --- | --- | --- |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama API address |
| `LLM_MODEL` | `qwen2.5:3b` | Chat model |
| `EMBEDDING_MODEL` | `nomic-embed-text` | Embedding model; keep the same model for existing vectors |
| `OLLAMA_TIMEOUT_SECONDS` | `120` | Chat request timeout |
| `OLLAMA_EMBED_TIMEOUT_SECONDS` | `30` | Embedding request timeout |
| `OLLAMA_MAX_CONCURRENT` | `1` | Maximum concurrent Ollama chat pipelines |
| `OLLAMA_KEEP_ALIVE` | `24h` | How long Ollama keeps a model loaded after a request |
| `OLLAMA_QUEUE_WAIT_SECONDS` | `15` | Maximum wait for an Ollama concurrency slot |
| `RATE_LIMIT_REQUESTS` | `20` | Chat requests allowed per client in the window |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Sliding-window duration in seconds |
| `COLLECTION_NAME` | `samarth_manuals_cosine` | ChromaDB collection name |
| `TOP_K` / `FETCH_K` | `4` / `12` | Final retrieval count / vector candidate count |
| `MMR_LAMBDA` | `0.65` | MMR relevance-diversity balance (0–1) |
| `MIN_RELEVANCE_SCORE` | `0.60` | Minimum cosine relevance score |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `1000` / `200` | Chunking settings |
| `EMBEDDING_BATCH_SIZE` | `16` | Chunks embedded per Ollama request during ingestion |
| `MEMORY_WINDOW_TURNS` / `MAX_HISTORY_CHARS` | `6` / `1000` | Conversation context limits |
| `MAX_UPLOAD_SIZE_MB` | `25` | Maximum manual upload size |
| `DATA_DIR` | `data/manuals` | Source manual directory |
| `CHROMA_DIR` | `chroma_db` | Persistent vector-store directory |
| `DATABASE_URL` | `sqlite:///./data/samarth_ai.db` | SQLAlchemy database URL |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins |

SQLite connections enable WAL, a 5-second busy timeout, normal synchronous mode, and foreign keys.

## Tests

Install the test tools and run the test suite:

```powershell
venv\Scripts\python.exe -m pip install -r requirements-test.txt
venv\Scripts\python.exe -m pytest -v
```

To write Allure result files as well:

```powershell
venv\Scripts\python.exe -m pytest -v --alluredir=allure-results --clean-alluredir
```

If the Allure command-line tool is installed, generate and view the report:

```powershell
.\scripts\allure.ps1 generate allure-results -Clean -Output allure-report
.\scripts\allure.ps1 open allure-report
```
