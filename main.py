import logging
import os
import time
import uuid

from fastapi import FastAPI
from dotenv import load_dotenv
from google import genai
from google.genai.errors import ServerError
import inngest
import inngest.fast_api
from data_loader import load_and_chunk_pdf, embed_texts
from vector_db import QdrantStorage
from custom_types import RAGChunkAndSrc, RAGUpsertResult, RAGSearchResult


load_dotenv()

inngest_client = inngest.Inngest(
    app_id="rag_app",
    logger=logging.getLogger("uvicorn"),
    is_production=False,
    serializer=inngest.PydanticSerializer()
)

@inngest_client.create_function(
    fn_id="RAG: Inngest PDF",
    trigger=inngest.TriggerEvent(event="rag/inngest_pdf"),
)

# rag_inngest_pdf is an async function that handles the ingestion of a PDF file into a RAG system. It defines two inner functions: _load and _upsert. The _load function loads and chunks the PDF file, while the _upsert function embeds the text chunks and upserts them into a vector database. The main function orchestrates these steps and returns the result of the ingestion process.
async def rag_inngest_pdf(ctx: inngest.Context):
    def _load(ctx: inngest.Context) -> RAGChunkAndSrc:
        pdf_path = ctx.event.data["pdf_path"]
        source_id = ctx.event.data.get("source_id", pdf_path)
        chunks = load_and_chunk_pdf(pdf_path)
        return RAGChunkAndSrc(chunk=chunks, source_id=source_id)

    def _upsert(chunks_and_src: RAGChunkAndSrc) -> RAGUpsertResult:
        chunks = chunks_and_src.chunk
        source_id = chunks_and_src.source_id
        vecs = embed_texts(chunks)
        ids = [str(uuid.uuid5(uuid.NAMESPACE_URL, f"{source_id}:{i}")) for i in range(len(chunks))]
        payloads = [{"source": source_id, "text": chunks[i]} for i in range(len(chunks))]
        QdrantStorage().upset(ids, vecs, payloads)
        return RAGUpsertResult(ingested=len(chunks))

    chunks_and_src = await ctx.step.run("load-and-chunk", lambda: _load(ctx), output_type=RAGChunkAndSrc)
    ingested = await ctx.step.run("embed-and-upsert", lambda: _upsert(chunks_and_src), output_type=RAGUpsertResult)
    return ingested.model_dump()

@inngest_client.create_function(
    fn_id="RAG: Query PDF",
    trigger=inngest.TriggerEvent(event="rag/query_pdf_ai"),
)

# rag_query_pdf_ai is an async function that handles querying a RAG system using a question. It defines an inner function _search that searches for relevant contexts in a vector database based on the question. The main function orchestrates the search and uses the Gemini AI model to generate an answer based on the retrieved contexts. It returns the answer along with the sources and number of contexts used.
async def rag_query_pdf_ai(ctx: inngest.Context):
    def _search(question: str, top_k: int = 5) -> RAGSearchResult:
        query_vec = embed_texts([question])[0]
        store = QdrantStorage()
        found = store.search(query_vec, top_k)
        return RAGSearchResult(contexts=found["contexts"], sources=found["sources"])

    question = ctx.event.data["question"]
    top_k = ctx.event.data.get("top_k", 5)

    found = await ctx.step.run("embed-and-search", lambda: _search(question, top_k), output_type=RAGSearchResult)

    context_block = "\n\n".join(f"- {c}" for c in found.contexts)
    user_context = (
        "Use the following context to answer the question.\n\n"
        f"Context:\n{context_block}\n\n"
        f"Question: {question}\n"
        "Answer concisely using the context above."
    )

    api_key = (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("Set GOOGLE_API_KEY (or GEMINI_API_KEY) to use Gemini.")

    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip()

    client = genai.Client(api_key=api_key)

    def _generate_answer() -> str:
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=model,
                    contents=user_context,
                    config={
                        "system_instruction": "You answer questions using only the provided context.",
                        "max_output_tokens": 1024,
                        "temperature": 0.2,
                    },
                )
            except ServerError as exc:
                if exc.code != 503 or attempt == 2:
                    raise
                time.sleep(2 ** attempt)
                continue

            answer = (response.text or "").strip()
            if not answer:
                raise RuntimeError("Gemini returned no text in its answer.")
            return answer

        raise RuntimeError("Gemini remained unavailable after 3 attempts.")

    ans = await ctx.step.run("llm-answer", _generate_answer, output_type=str)

    return {"answer": ans, "sources": found.sources, "num_contexts": len(found.contexts)}

app = FastAPI()

inngest.fast_api.serve(app, inngest_client, [rag_inngest_pdf, rag_query_pdf_ai])