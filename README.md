# Samarth eGov AI

A retrieval-augmented generation (RAG) API for answering questions from Samarth eGov manuals. It extracts text from PDF manuals, splits it into chunks, creates embeddings with Ollama, stores them in ChromaDB, and uses the most relevant chunks as context for responses.

## Stack

- FastAPI for the HTTP API
- Ollama with `qwen2.5:3b` for chat and `nomic-embed-text` for embeddings
- ChromaDB for persistent vector search
- PyMuPDF for PDF text extraction
- LangChain text splitters for chunking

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
venv\\Scripts\\activate
pip install fastapi "uvicorn[standard]" ollama chromadb pymupdf langchain-text-splitters
```

Add one or more PDF manuals to `data/manuals/`. The contents of this directory are intentionally local and are not committed.

## Ingest manuals

Run the ingestion script to extract, chunk, embed, and index the first PDF found in `data/manuals/`:

```bash
python -m app.ingest
```

The resulting ChromaDB files are stored locally in `chroma_db/`.

## Run the API

```bash
uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000` and interactive documentation is at `http://127.0.0.1:8000/docs`.

### Ask a question

```bash
curl -X POST http://127.0.0.1:8000/chat ^
  -H "Content-Type: application/json" ^
  -d "{\"question\": \"How do I import students?\"}"
```

Example response:

```json
{
  "answer": "..."
}
```

## Configuration

Defaults are defined in `app/core/config.py`:

- chat model: `qwen2.5:3b`
- embedding model: `nomic-embed-text`
- chunk size: `1000`
- chunk overlap: `200`
- retrieved chunks: `3`

Adjust these values to match your model availability and retrieval needs.
