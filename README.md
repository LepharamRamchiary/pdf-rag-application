# PDF RAG Application

A local Retrieval-Augmented Generation (RAG) application that reads PDF documents, creates searchable vector embeddings, stores them in Qdrant, and answers questions with Google's Gemini models.

The project combines **FastAPI**, **Inngest**, **LlamaIndex**, **Qdrant**, **Google Gen AI**, and **Streamlit**:

- **FastAPI** exposes the Inngest application endpoint.
- **Inngest** runs PDF ingestion and question-answering as durable workflows.
- **LlamaIndex** reads PDFs and splits text into overlapping chunks.
- **Gemini Embedding** converts text and questions into 3072-dimensional vectors.
- **Qdrant** stores vectors and performs cosine-similarity search.
- **Gemini** generates answers using only the retrieved PDF context.
- **Streamlit** provides a simple upload and question interface.

## Features

- Upload and ingest PDF files
- Extract PDF text with LlamaIndex
- Split text into overlapping chunks
- Generate `gemini-embedding-001` embeddings
- Store vectors and source text in a local Qdrant collection
- Search relevant PDF chunks with cosine similarity
- Generate contextual answers with Gemini
- Retry Inngest workflow steps and track runs in the development UI
- Re-ingest documents using deterministic chunk IDs

## Architecture

```mermaid
flowchart TD
    PDF[PDF upload] --> Save[Save in uploads folder]
    Save --> Chunk[Extract text and split into chunks]
    Chunk --> Embed[Create Gemini embeddings]
    Embed --> Qdrant[(Local Qdrant collection)]
    Question[User question] --> QEmbed[Embed question]
    QEmbed --> Search[Cosine search]
    Qdrant --> Search
    Search --> Context[Relevant text chunks]
    Context --> Gemini[Gemini answer generation]
```

## Project Structure

```text
PDF RAG Appliaction/
├── main.py                       # FastAPI app and Inngest workflows
├── streamlit_app.py              # PDF upload and question-answer interface
├── data_loader.py                # PDF loading, chunking, and embeddings
├── vector_db.py                  # Qdrant collection and search operations
├── custom_types.py               # Pydantic workflow models
├── pyproject.toml                # Dependencies and project metadata
├── uv.lock                       # Locked Python dependencies
├── uploads/                      # PDFs uploaded through Streamlit
├── qdrant_storage/               # Persisted local Qdrant data
└── src/pdf_rag_appliaction/
    └── __init__.py               # Python package entry point
```

## Technology Stack

| Technology | Purpose |
| --- | --- |
| Python 3.12 | Application runtime |
| FastAPI | HTTP application |
| Uvicorn | ASGI server |
| Streamlit | Browser interface |
| Inngest | Durable workflow orchestration and retries |
| LlamaIndex | PDF loading and text splitting |
| Google Gen AI SDK | Gemini embeddings and answer generation |
| Qdrant | Vector storage and semantic search |
| Pydantic | Typed workflow results |
| uv | Virtual environment and dependency management |

## Prerequisites

- Windows with PowerShell
- Python 3.12
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Node.js and npm](https://nodejs.org/) for the Inngest CLI
- A Google AI Studio API key

## Installation

Clone the project and open the project directory:

```powershell
git clone https://github.com/LepharamRamchiary/pdf-rag-application.git
cd pdf-rag-application
```

Install the locked dependencies:

```powershell
uv sync
```

Create a `.env` file in the project root:

```dotenv
GEMINI_API_KEY=your_google_api_key
GEMINI_MODEL=gemini-3.5-flash
INNGEST_API_BASE=http://127.0.0.1:8288/v1
```

`GEMINI_API_KEY` is required. `GEMINI_MODEL` is optional and defaults to `gemini-3.5-flash`. `INNGEST_API_BASE` is used by Streamlit and has the local Inngest API URL shown above as its default.

Never commit `.env` or publish an API key.

## Start Qdrant

Run Qdrant in Docker:

```powershell
docker run --name pdf-rag-qdrant `
  -p 6333:6333 `
  -p 6334:6334 `
  -v "${PWD}\qdrant_storage:/qdrant/storage" `
  qdrant/qdrant
```

Useful Qdrant addresses:

- REST API: `http://localhost:6333`
- Dashboard: `http://localhost:6333/dashboard`

Start the container again later:

```powershell
docker start pdf-rag-qdrant
```

## Run the Application

Open three terminals in the project directory.

### Terminal 1: FastAPI and Inngest endpoint

```powershell
uv run uvicorn main:app --reload
```

- FastAPI: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Inngest endpoint: `http://localhost:8000/api/inngest`

### Terminal 2: Inngest development server

```powershell
npx inngest-cli@latest dev -u http://localhost:8000/api/inngest
```

Open the Inngest UI: `http://localhost:8288`

### Terminal 3: Streamlit interface

```powershell
uv run streamlit run streamlit_app.py
```

Open the Streamlit app: `http://localhost:8501`

## Using the Streamlit Interface

1. Upload a PDF using **Choose a PDF**.
2. Wait until Streamlit confirms that ingestion was triggered.
3. Enter a question in the question box.
4. Select how many text chunks the search should retrieve.
5. Select **Ask**.

The Streamlit app saves uploads to `uploads/` and sends Inngest events to:

- `rag/inngest_pdf` for PDF ingestion
- `rag/query_pdf_ai` for question answering

You can also monitor both workflow runs in the Inngest development UI.

## Inngest Workflow Details

### PDF ingestion

Event: `rag/inngest_pdf`

```json
{
  "name": "rag/inngest_pdf",
  "data": {
    "pdf_path": "D:\\Projects\\PDF RAG Appliaction\\uploads\\example.pdf",
    "source_id": "example.pdf"
  }
}
```

The ingestion function performs two durable steps:

1. `load-and-chunk` reads the PDF and creates overlapping text chunks.
2. `embed-and-upsert` creates embeddings and writes them to the `docs` Qdrant collection.

Chunk point IDs are generated from `source_id` and chunk index. Uploading and ingesting the same filename again therefore replaces existing chunks instead of duplicating them.

### Question answering

Event: `rag/query_pdf_ai`

```json
{
  "name": "rag/query_pdf_ai",
  "data": {
    "question": "What are the main skills listed in this document?",
    "top_k": 5
  }
}
```

The query function performs:

1. `embed-and-search` to embed the question and retrieve matching chunks.
2. `llm-answer` to generate a concise answer from the retrieved context.

The result contains the answer, matching source names, and the number of contexts used.

## Configuration

| Setting | File or environment variable | Default |
| --- | --- | --- |
| Gemini API key | `.env` → `GEMINI_API_KEY` | Required |
| Gemini answer model | `.env` → `GEMINI_MODEL` | `gemini-3.5-flash` |
| Embedding model | `data_loader.py` → `EMBED_MODEL` | `gemini-embedding-001` |
| Embedding dimension | `data_loader.py` / `vector_db.py` | `3072` |
| Chunk size | `data_loader.py` → `SentenceSplitter` | `1000` characters |
| Chunk overlap | `data_loader.py` → `SentenceSplitter` | `200` characters |
| Qdrant URL | `vector_db.py` | `http://localhost:6333` |
| Qdrant collection | `vector_db.py` | `docs` |
| Default search count | `main.py` / Streamlit | `5` |
| Inngest API for Streamlit | `.env` → `INNGEST_API_BASE` | `http://127.0.0.1:8288/v1` |

## Development Commands

Activate the virtual environment:

```powershell
uv run python --version
```

Run FastAPI:

```powershell
uv run uvicorn main:app --reload
```

Run Streamlit:

```powershell
uv run streamlit run streamlit_app.py
```

Add a dependency:

```powershell
uv add package-name
```

Remove a dependency:

```powershell
uv remove package-name
```

## Current Limitations

- PDF text extraction works best for text-based PDFs.
- Scanned PDFs require OCR before text extraction.
- PDF files and Qdrant storage are local to the machine running the project.
- The Streamlit interface depends on a running Inngest development server.
- The answer is limited to text retrieved from the ingested PDF chunks.

## Troubleshooting

### Gemini authentication error

Make sure `.env` contains a valid key:

```dotenv
GEMINI_API_KEY=your_google_api_key
```

Restart FastAPI and Streamlit after changing `.env`.

### Qdrant connection error

Check that Docker is running:

```powershell
docker ps
```

Start Qdrant:

```powershell
docker start pdf-rag-qdrant
```

### Inngest cannot find the application

Confirm that all required services are running:

- FastAPI at `http://localhost:8000`
- Inngest endpoint at `http://localhost:8000/api/inngest`
- Inngest UI at `http://localhost:8288`
- Streamlit at `http://localhost:8501`

### Streamlit ingestion or query does not finish

1. Open `http://localhost:8288`.
2. Confirm that the event and function appear in the run history.
3. Check the failed run for the exact step error.
4. Confirm that Qdrant is running and `GEMINI_API_KEY` is valid.

### PDF is not found

Use an absolute Windows path when sending an ingestion event manually:

```text
D:\Projects\PDF RAG Appliaction\uploads\example.pdf
```