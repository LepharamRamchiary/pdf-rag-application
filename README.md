# PDF RAG Application

An experimental Retrieval-Augmented Generation (RAG) application that reads PDF documents, splits them into searchable text chunks, creates vector embeddings with Google's Gemini Embedding model, and stores those vectors in Qdrant.

The project is built as a Python application with FastAPI and Inngest. FastAPI exposes the application endpoints, while Inngest manages the PDF ingestion workflow as a series of retryable steps.

## What This Project Does

1. Accepts a local PDF file path.
2. Loads the PDF and extracts its text.
3. Splits the text into overlapping chunks.
4. Converts every chunk into a vector embedding.
5. Stores the chunks and embeddings in a local Qdrant collection.
6. Searches Qdrant using the embedding of a user's question.
7. Returns the most relevant text chunks and their PDF sources.

The application implements PDF ingestion, semantic vector search, and a Gemini-powered question-answer workflow.

## Features

- PDF text extraction with LlamaIndex
- Sentence-aware chunking with configurable overlap
- 3072-dimensional embeddings from `gemini-embedding-001`
- Local vector storage with Qdrant
- Cosine-similarity search
- Durable, step-based ingestion with Inngest
- Gemini-generated answers grounded in retrieved PDF chunks
- FastAPI application setup
- Deterministic point IDs so re-ingesting a PDF updates existing vectors

## How It Works

```mermaid
flowchart LR
    PDF[PDF document] --> Load[Load and extract text]
    Load --> Split[Split into overlapping chunks]
    Split --> Embed[Generate Gemini embeddings]
    Embed --> Store[Upsert vectors into Qdrant]
    Question[User question] --> QuestionEmbed[Generate question embedding]
    QuestionEmbed --> Search[Cosine search in Qdrant]
    Store --> Search
    Search --> Context[Relevant text chunks and sources]
    Context --> Answer[Generate answer with Gemini]
```

The ingestion workflow has two durable steps:

- `load-and-chunk`: loads the PDF and creates text chunks.
- `embed-and-upsert`: embeds the chunks and stores them in Qdrant.

## Technology Stack

| Technology | Purpose |
| --- | --- |
| Python 3.12+ | Application runtime |
| FastAPI | HTTP application |
| Uvicorn | ASGI development server |
| Google Gen AI SDK | Gemini text embeddings |
| LlamaIndex | PDF loading and text splitting |
| Qdrant | Local vector database |
| Inngest | Workflow orchestration and retries |
| Pydantic | Structured workflow data |
| uv | Dependency and environment management |

## Project Structure

```text
PDF RAG Appliaction/
├── main.py             # FastAPI app and Inngest workflows
├── data_loader.py      # PDF loading, chunking, and embedding
├── vector_db.py        # Qdrant collection and search operations
├── custom_types.py     # Pydantic models for workflow results
├── pyproject.toml      # Python dependencies and project metadata
├── uv.lock             # Reproducible dependency lock file
├── qdrant_storage/     # Local Qdrant data, when persisted locally
└── src/
    └── pdf_rag_appliaction/
        └── __init__.py # Installed package entry point
```

## Requirements

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- A Google AI API key with access to Gemini embedding models

## Installation

Clone the repository and enter the project directory:

```powershell
git clone https://github.com/LepharamRamchiary/pdf-rag-application.git
cd pdf-rag-application
```

Create a virtual environment and install the locked dependencies:

```powershell
uv sync
```

Create a `.env` file in the project root:

```dotenv
GOOGLE_API_KEY=your_google_api_key
```

Never commit `.env` or share your API key. If a key is exposed, revoke it and create a replacement.

## Run Qdrant

Start Qdrant locally with Docker:

```powershell
docker run --name pdf-rag-qdrant `
  -p 6333:6333 `
  -p 6334:6334 `
  -v "${PWD}\qdrant_storage:/qdrant/storage" `
  qdrant/qdrant
```

Useful addresses:

- Qdrant REST API: `http://localhost:6333`
- Qdrant dashboard: `http://localhost:6333/dashboard`

If the container already exists:

```powershell
docker start pdf-rag-qdrant
```

## Run the Application

Activate the project environment if needed:

```powershell
.venv\Scripts\Activate.ps1
```

Start the FastAPI server:

```powershell
uv run uvicorn main:app --reload
```

The API is available at:

- Base URL: `http://localhost:8000`
- Swagger documentation: `http://localhost:8000/docs`
- Inngest endpoint: `http://localhost:8000/api/inngest`

In a second terminal, start the Inngest development server:

```powershell
npx inngest-cli@latest dev -u http://localhost:8000/api/inngest
```

Open the Inngest development UI at `http://localhost:8288`.

## Ingest a PDF

From the Inngest development UI:

1. Open the **Events** page.
2. Send an event with the name `rag/inngest_pdf`.
3. Use the absolute path to the PDF in `pdf_path`.
4. Optionally provide a readable `source_id`.

Example event:

```json
{
  "name": "rag/inngest_pdf",
  "data": {
    "pdf_path": "D:\\Projects\\my-document.pdf",
    "source_id": "my-document.pdf"
  }
}
```

The workflow creates or updates a Qdrant collection named `docs`. Re-ingesting a PDF uses deterministic point IDs based on `source_id` and chunk number.

## Search Stored Content

Search is implemented in `QdrantStorage.search()` and embedded in the `_search` step of `rag_query_pdf_ai`:

```python
from data_loader import embed_texts
from vector_db import QdrantStorage

query_vector = embed_texts(["What does this document explain?"])[0]
results = QdrantStorage().search(query_vector, top_k=5)

print(results["contexts"])
print(results["sources"])
```

`contexts` contains the matching text chunks. `sources` contains the PDF names or source IDs associated with those chunks.

## Ask a Question

From the Inngest development UI, send an event named `rag/query_pdf_ai` with a question. `top_k` is optional and defaults to `5`.

```json
{
  "name": "rag/query_pdf_ai",
  "data": {
    "question": "What does this document explain?",
    "top_k": 5
  }
}
```

The function embeds the question, retrieves matching chunks from Qdrant, and asks Gemini to answer using that context.

## Configuration

| Setting | Location | Default |
| --- | --- | --- |
| Google API key | `.env` as `GOOGLE_API_KEY` | Required |
| Embedding model | `data_loader.py` | `gemini-embedding-001` |
| Answer model | `.env` as `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| Embedding dimension | `data_loader.py` / `vector_db.py` | `3072` |
| Chunk size | `data_loader.py` | `1000` characters |
| Chunk overlap | `data_loader.py` | `200` characters |
| Qdrant URL | `vector_db.py` | `http://localhost:6333` |
| Qdrant collection | `vector_db.py` | `docs` |
| Search result count | `main.py` | `5` |

Changing the embedding dimension must be applied consistently in `EMBED_DIM` and `QdrantStorage`.

## Development

Run the FastAPI server with auto-reload:

```powershell
uv run uvicorn main:app --reload
```

Add or update dependencies through uv:

```powershell
uv add package-name
uv remove package-name
```

## Current Limitations

- The application is configured around PDF files located on the local filesystem.
- It does not yet expose a complete web chat interface.
- PDF images and scanned pages may require OCR before text extraction.
- Qdrant must be running before PDF ingestion or search begins.

## Troubleshooting

### Google API or authentication error

Confirm that `GOOGLE_API_KEY` exists in `.env` and belongs to a project with access to Gemini embedding models.

### Qdrant connection error

Check whether the container is running:

```powershell
docker ps
```

Start or recreate the container if necessary.

### Inngest cannot find the app

Confirm both services are running:

- FastAPI: `http://localhost:8000`
- Inngest endpoint: `http://localhost:8000/api/inngest`
- Inngest UI: `http://localhost:8288`

### PDF is not being found

Use an absolute Windows path in the Inngest event. For example:

```text
D:\Projects\PDF RAG Appliaction\document.pdf
```