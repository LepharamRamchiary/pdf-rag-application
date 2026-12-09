# PDF RAG Application

Ask questions about your PDF documents using a local Retrieval-Augmented Generation (RAG) app.

The app extracts text from PDFs, splits it into chunks, stores Gemini embeddings in Qdrant, and sends relevant chunks to Gemini when answering a question. A Streamlit page provides the user interface, while Inngest runs the longer ingestion and answer workflows.

## What it does

- Upload a PDF in Streamlit.
- Extract and split its text into overlapping chunks.
- Generate vector embeddings with Google's `gemini-embedding-001`.
- Store the chunks and their source names in a local Qdrant collection.
- Search for relevant chunks when a user asks a question.
- Ask Gemini to answer using the retrieved text and show the source documents.
- Track workflow steps and errors in the Inngest development UI.

## How the parts fit together

```mermaid
flowchart TD
    PDF[PDF upload] --> Streamlit[Streamlit]
    Streamlit --> Inngest[Inngest event]
    Inngest --> Extract[Extract and chunk text]
    Extract --> Embed[Generate embeddings]
    Embed --> Qdrant[(Qdrant)]
    Question[Question in Streamlit] --> Inngest
    Inngest --> Search[Embed question and search]
    Qdrant --> Search
    Search --> Context[Relevant text chunks]
    Context --> Gemini[Generate answer with Gemini]
    Gemini --> Streamlit
```

## Project files

```text
PDF RAG Appliaction/
├── main.py                       # FastAPI app and Inngest workflows
├── streamlit_app.py              # PDF upload and question-answer UI
├── data_loader.py                # PDF extraction, chunking, and embeddings
├── vector_db.py                  # Qdrant setup, upserts, and search
├── custom_types.py               # Pydantic workflow data models
├── pyproject.toml                # Project metadata and dependencies
├── uv.lock                       # Locked dependency versions
├── uploads/                      # PDFs uploaded through Streamlit
├── qdrant_storage/               # Local Qdrant database files
└── src/pdf_rag_appliaction/
    └── __init__.py               # Python package entry point
```

`uploads/`, `qdrant_storage/`, `.env`, and the virtual environment are local files and should not be committed.

## Requirements

- Windows and PowerShell (commands below use PowerShell syntax)
- Python 3.12
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Node.js and npm](https://nodejs.org/) for the Inngest development CLI
- A Google AI Studio API key with access to the Gemini models used by the app

## Setup

Clone the repository and move into its directory:

```powershell
git clone https://github.com/LepharamRamchiary/pdf-rag-application.git
cd pdf-rag-application
```

Install the project's locked dependencies:

```powershell
uv sync
```

Create a `.env` file in the project root:

```dotenv
GEMINI_API_KEY=your_google_api_key
GEMINI_MODEL=gemini-3.5-flash
INNGEST_API_BASE=http://127.0.0.1:8288/v1
```

`GEMINI_API_KEY` is required. `GEMINI_MODEL` and `INNGEST_API_BASE` are optional; the values above are the defaults. Restart the app after changing `.env`.

Do not commit `.env` or share your API key. If a key is exposed, revoke it and create a replacement.

## Start the services

The application needs Qdrant, the FastAPI/Inngest endpoint, the Inngest development server, and Streamlit. Keep each service running in its own terminal.

### 1. Start Qdrant

Start a local Qdrant container and persist its data in `qdrant_storage/`:

```powershell
docker run --name pdf-rag-qdrant `
  -p 6333:6333 `
  -p 6334:6334 `
  -v "${PWD}\qdrant_storage:/qdrant/storage" `
  qdrant/qdrant
```

If you already created the container, start it instead:

```powershell
docker start pdf-rag-qdrant
```

Qdrant's REST API is at `http://localhost:6333`; its dashboard is at `http://localhost:6333/dashboard`.

### 2. Start FastAPI and register the Inngest functions

```powershell
uv run uvicorn main:app --reload
```

- FastAPI: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- Inngest endpoint: `http://localhost:8000/api/inngest`

### 3. Start the Inngest development server

```powershell
npx inngest-cli@latest dev -u http://localhost:8000/api/inngest
```

Open the Inngest development UI at `http://localhost:8288`. Keep this server running because Streamlit uses its local API to retrieve workflow results.

### 4. Start Streamlit

```powershell
uv run streamlit run streamlit_app.py
```

Open the app at `http://localhost:8501`.

## Use the app

1. In Streamlit, choose a PDF to upload.
2. The app saves the file under `uploads/` and triggers an ingestion event.
3. Open the Inngest UI and wait for the **RAG: Inngest PDF** run to complete. The upload confirmation only means the event was sent; ingestion runs asynchronously.
4. Enter a question in Streamlit, choose how many chunks to retrieve, and select **Ask**.
5. The app displays Gemini's answer and the source names returned by Qdrant.

Questions asked before ingestion finishes may not find that PDF's content.

## Workflow events

Streamlit sends these events automatically:

- `rag/inngest_pdf` to ingest a PDF.
- `rag/query_pdf_ai` to search documents and generate an answer.

You can also send events from the Inngest development UI. Include a `user_id` in every event: the Inngest throttle and rate-limit rules use `event.data.user_id` as their key.

### Ingest a PDF manually

Send an event named `rag/inngest_pdf` with the following data. Replace the path with the absolute path to your PDF:

```json
{
  "pdf_path": "D:\\Projects\\PDF RAG Appliaction\\uploads\\example.pdf",
  "source_id": "example.pdf",
  "user_id": "local-user"
}
```

`source_id` is optional in the workflow; if omitted, the PDF path is used as the source identifier.

The workflow has two steps:

1. `load-and-chunk` extracts PDF text and splits it into chunks.
2. `embed-and-upsert` generates embeddings and writes the chunks to Qdrant.

The Qdrant collection is named `docs`. Chunk IDs are deterministic based on the source ID and chunk index, so re-ingesting the same source updates its existing chunks.

### Ask a question manually

Send an event named `rag/query_pdf_ai`:

```json
{
  "question": "What are the main skills listed in this document?",
  "top_k": 5,
  "user_id": "local-user"
}
```

`top_k` is optional and defaults to `5`. The workflow embeds the question, searches Qdrant, and asks Gemini to answer using the retrieved context. Its output includes:

- `answer`: the generated answer
- `sources`: source identifiers for matching chunks
- `num_contexts`: number of chunks used for the answer

## Rate limits and retries

The current Inngest settings in `main.py` are keyed by `event.data.user_id`:

| Workflow | Throttle | Rate limit |
| --- | --- | --- |
| PDF ingestion | 1 per 20 minutes, burst 2 | 200 per 4 hours |
| Question answering | 1 per 20 minutes, burst 2 | 20 per 10 minutes |

Streamlit creates a random ID for its browser session and sends it with both event types. This is a session identifier, not an authenticated user account. Manually triggered events need to provide their own `user_id`; if you deploy this app for multiple real users, use an authenticated identity for rate-limit keys.

Gemini answer generation retries rate-limit (`429`) and server-overload (`503`) errors up to five attempts, with increasing delays. Other Gemini errors are surfaced without retrying.

## Configuration

| Setting | Location | Current default |
| --- | --- | --- |
| Gemini API key | `.env` → `GEMINI_API_KEY` | Required |
| Gemini answer model | `.env` → `GEMINI_MODEL` | `gemini-3.5-flash` |
| Embedding model | `data_loader.py` | `gemini-embedding-001` |
| Embedding dimensions | `data_loader.py` and `vector_db.py` | `3072` |
| Chunk size | `data_loader.py` | `1000` characters |
| Chunk overlap | `data_loader.py` | `200` characters |
| Qdrant URL | `vector_db.py` | `http://localhost:6333` |
| Qdrant collection | `vector_db.py` | `docs` |
| Default number of search results | `main.py` and Streamlit | `5` |
| Inngest development API URL | `.env` → `INNGEST_API_BASE` | `http://127.0.0.1:8288/v1` |

If you change the embedding dimension, update it in both `data_loader.py` and `vector_db.py` and use a Qdrant collection with the matching vector size.

## Development

Run either app with `uv run` from the project directory:

```powershell
uv run uvicorn main:app --reload
uv run streamlit run streamlit_app.py
```

Manage dependencies with uv:

```powershell
uv add package-name
uv remove package-name
```

## Troubleshooting

### Streamlit says it could not retrieve an answer

1. Check that FastAPI and the Inngest development server are running.
2. Open `http://localhost:8288` and inspect the query run and its failed step.
3. Confirm that the event includes a `user_id` and that the rate limit has not been reached.
4. Confirm Qdrant is running and that the PDF ingestion run completed.
5. Check that `.env` contains a valid `GEMINI_API_KEY`.

The Streamlit page waits up to 120 seconds for a query run. If it times out, check the Inngest UI: Gemini generation or another workflow step may still be running or may have failed.

### Gemini API or authentication error

Check the `GEMINI_API_KEY` in `.env`, confirm it is valid, and restart FastAPI and Streamlit after editing the file.

### Qdrant connection error

Check the container:

```powershell
docker ps
```

If it exists but is stopped, start it:

```powershell
docker start pdf-rag-qdrant
```

### Inngest cannot find the application

Make sure FastAPI is running at `http://localhost:8000` and start the Inngest development server with:

```powershell
npx inngest-cli@latest dev -u http://localhost:8000/api/inngest
```

### The answer does not use a newly uploaded PDF

PDF ingestion is asynchronous. Wait for the ingestion run to complete in the Inngest UI before asking a question about that document. Scanned PDFs may also need OCR; the current loader extracts existing PDF text and does not perform OCR.

## Limitations

- The app stores uploaded PDFs and Qdrant data on the local machine.
- The PDF loader extracts text; scanned pages may need OCR.
- The Streamlit query interface currently uses the local Inngest development API.
- Answers are based on the chunks retrieved from the ingested PDFs and may not cover information that was not extracted or retrieved.
