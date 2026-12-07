# Samarth eGov AI

A local-first Retrieval-Augmented Generation (RAG) chatbot and API for answering questions from Samarth eGov manuals (`.pdf` and `.docx`). It extracts page- and section-aware text from PDF and Word manuals, splits text into overlapping chunks, creates batched embeddings with Ollama, indexes them in ChromaDB with SHA-256 uniqueness hashing and rich metadata, retrieves diverse context using Maximal Marginal Relevance (MMR), persists conversations in SQLite, streams answers over SSE, and includes a built-in web chatbot UI with one-click PDF/DOCX citation preview.

## Stack

- **Backend API:** FastAPI + Uvicorn
- **LLM & Embeddings:** Ollama (`qwen2.5:3b` for chat, `nomic-embed-text` for embeddings)
- **Vector Store:** ChromaDB (persistent local index)
- **Persistence:** SQLite via SQLAlchemy (conversations, messages, feedback, document metadata, ingestion jobs)
- **Document Extraction:** PyMuPDF (`.pdf` page-by-page extraction) & `python-docx` (`.docx` section/table/page extraction)
- **Frontend:** Responsive HTML/CSS/JS chatbot served directly by FastAPI (SSE streaming, conversation sidebar, inline PDF/DOCX preview drawer, manual upload & re-index manager)

## Prerequisites

- Python 3.10 or later
- [Ollama](https://ollama.com/) running locally

Pull the models used by the application:

```bash
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
```

## Setup

```bash
python -m venv venv
venv\Scripts\activate
pip install fastapi "uvicorn[standard]" ollama chromadb pymupdf python-docx sqlalchemy httpx python-dotenv numpy
```

Optional: copy `.env.example` to `.env` to customize models, MMR parameters, upload limits, or CORS origins.

Add one or more PDF manuals to `data/manuals/`, or upload them directly from the web UI after starting the server.

## Ingest Manuals (CLI)

You can still ingest local manuals from `data/manuals/` via CLI:

```bash
python -m app.ingest
```

The resulting ChromaDB files are stored locally in `chroma_db/` (cosine collection `samarth_manuals_cosine`) and document metadata is synced to `data/samarth_ai.db`.

> **Upgrading from an older L2 collection (`samarth_manuals`):** ChromaDB cannot change the distance metric of an existing collection in place. This release defaults `COLLECTION_NAME` to `samarth_manuals_cosine` (`hnsw:space=cosine`); re-run `venv\Scripts\python.exe -m app.ingest` to populate it. If you prefer to reset instead of switching names, delete `chroma_db/` (or drop the collection) and re-run `python -m app.ingest`.

## Run the Application & Chatbot UI

```bash
uvicorn app.main:app --reload
```

- **Chatbot Web UI:** `http://127.0.0.1:8000`
- **Interactive API Docs:** `http://127.0.0.1:8000/docs`
- **Health Checks:** `http://127.0.0.1:8000/health/live` and `http://127.0.0.1:8000/health/ready`

## Key API Endpoints

- `POST /api/v1/chat/stream` — SSE token streaming chat with conversation memory & citations
- `POST /api/v1/chat` (and legacy `POST /chat`) — synchronous chat returning `answer`, `sources`, `conversation_id`, and `message_id`
- `GET /api/v1/conversations`, `POST /api/v1/conversations`, `GET/PATCH/DELETE /api/v1/conversations/{id}` — conversation history management
- `POST /api/v1/messages/{id}/feedback` — store thumbs up/down feedback and optional note
- `GET /api/v1/documents`, `POST /api/v1/documents/upload`, `POST /api/v1/documents/ingest`, `POST /api/v1/documents/{filename}/reingest`, `GET /api/v1/documents/{filename}/file`, `DELETE /api/v1/documents/{filename}` — manual management and PDF serving
- `GET /api/v1/jobs/{job_id}` — background ingestion job progress

## Run Application Tests and Allure Results

Install the test dependencies once:

```powershell
venv\Scripts\python.exe -m pip install -r requirements-test.txt
```

Run the automated application tests and create clean Allure result files:

```powershell
venv\Scripts\python.exe -m pytest -v --alluredir=allure-results --clean-alluredir
```

If the Allure command-line tool is installed, render the HTML report with:

```powershell
.\scripts\allure.ps1 generate allure-results -Clean -Output allure-report
.\scripts\allure.ps1 open allure-report
```

### Example API Request

```bash
curl -X POST http://127.0.0.1:8000/api/v1/chat ^
  -H "Content-Type: application/json" ^
  -d "{\"question\": \"How do I import students?\"}"
```

## Configuration

Defaults are defined in `app/core/config.py` (and overridable via `.env`):

- `LLM_MODEL`: `qwen2.5:3b`
- `EMBEDDING_MODEL`: `nomic-embed-text`
- `CHUNK_SIZE` / `CHUNK_OVERLAP`: `1000` / `200`
- `EMBEDDING_BATCH_SIZE`: `16`
- `TOP_K` / `FETCH_K` / `MMR_LAMBDA`: `4` / `12` / `0.65`
- `MIN_RELEVANCE_SCORE`: `0.20`
- `MEMORY_WINDOW_TURNS` / `MAX_HISTORY_CHARS`: `6` / `3000`
