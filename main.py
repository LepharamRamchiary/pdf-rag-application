import asyncio
import logging
import os
import uuid
from datetime import timedelta

from fastapi import FastAPI
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import ServerError, ClientError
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
    serializer=inngest.PydanticSerializer(),
)

# ---------- Gemini setup (done once, not on every request) ----------
API_KEY = API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip()
gemini_client = genai.Client(api_key=API_KEY) if API_KEY else None


# ---------- Function 1: ingest PDF ----------
@inngest_client.create_function(
    fn_id="RAG: Inngest PDF",
    trigger=inngest.TriggerEvent(event="rag/inngest_pdf"),
    throttle=inngest.Throttle(
        limit=1,
        period=timedelta(minutes=20),
        burst=2,
        key="event.data.user_id",
    ),
    rate_limit=inngest.RateLimit(
        limit=200,
        period=timedelta(hours=4),
        key="event.data.user_id",
    ),
)

# Ingest PDF function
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
        QdrantStorage().upset(ids, vecs, payloads)  # keep the name your vector_db.py uses
        return RAGUpsertResult(ingested=len(chunks))

    chunks_and_src = await ctx.step.run(
        "load-and-chunk", lambda: _load(ctx), output_type=RAGChunkAndSrc
    )
    ingested = await ctx.step.run(
        "embed-and-upsert", lambda: _upsert(chunks_and_src), output_type=RAGUpsertResult
    )
    return ingested.model_dump()


# ---------- Function 2: query PDF ----------
@inngest_client.create_function(
    fn_id="RAG: Query PDF",
    trigger=inngest.TriggerEvent(event="rag/query_pdf_ai"),
    throttle=inngest.Throttle(
        limit=1,
        period=timedelta(minutes=20),
        burst=2,
        key="event.data.user_id",
    ),
    rate_limit=inngest.RateLimit(
        limit=20,
        period=timedelta(minutes=10),
        key="event.data.user_id",
    ),
)

# Query PDF function
async def rag_query_pdf_ai(ctx: inngest.Context):
    def _search(question: str, top_k: int = 5) -> RAGSearchResult:
        query_vec = embed_texts([question])[0]
        store = QdrantStorage()
        found = store.search(query_vec, top_k)
        return RAGSearchResult(contexts=found["contexts"], sources=found["sources"])

    question = ctx.event.data["question"]
    top_k = ctx.event.data.get("top_k", 5)

    found = await ctx.step.run(
        "embed-and-search", lambda: _search(question, top_k), output_type=RAGSearchResult
    )

    context_block = "\n\n".join(f"- {c}" for c in found.contexts)
    user_context = (
        "Use the following context to answer the question.\n\n"
        f"Context:\n{context_block}\n\n"
        f"Question: {question}\n"
        "Answer concisely using the context above."
    )

    if gemini_client is None:
        raise RuntimeError("Set GEMINI_API_KEY (or GEMINI_API_KEY) to use Gemini.")

    async def _generate_answer() -> str:
        max_attempts = 5
        for attempt in range(max_attempts):
            try:
                response = await gemini_client.aio.models.generate_content(
                    model=MODEL,
                    contents=user_context,
                    config=types.GenerateContentConfig(
                        system_instruction="You answer questions using only the provided context.",
                        max_output_tokens=2048,  # extra room because thinking tokens count
                        temperature=0.2,
                    ),
                )
            except (ServerError, ClientError) as exc:
                # retry only on overload (503) or rate limit (429)
                if exc.code not in (429, 503) or attempt == max_attempts - 1:
                    raise
                await asyncio.sleep(2 ** attempt)  # 1, 2, 4, 8 seconds
                continue

            answer = (response.text or "").strip()
            if not answer:
                finish = (
                    response.candidates[0].finish_reason
                    if response.candidates
                    else "no candidates"
                )
                raise RuntimeError(f"Gemini returned no text (finish_reason={finish})")
            return answer

        raise RuntimeError("Gemini remained unavailable after retries.")

    ans = await ctx.step.run("llm-answer", _generate_answer, output_type=str)

    return {
        "answer": ans,
        "sources": found.sources,
        "num_contexts": len(found.contexts),
    }


app = FastAPI()

inngest.fast_api.serve(app, inngest_client, [rag_inngest_pdf, rag_query_pdf_ai])