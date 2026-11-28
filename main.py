import logging
import os
from fastapi import FastAPI
from dotenv import load_dotenv
import inngest
import inngest.fast_api
from inngest.experimental import ai
import uuid
import datetime

# dot env
load_dotenv()

inngest_client = inngest.Inngest(
    app_id="pdf-rag-application",
    logger=logging.getLogger("uvicorn"),
    is_production=False,
    serializer=inngest.PydanticSerializer()
)

@inngest_client.create_function(
    fn_id="RAG: Inngest PDF",
     trigger=inngest.TriggerEvent(
        event="rag/inngest_pdf"
    ),
)

async def rag_inngest_pdf(ctx: inngest.Context):
    return {"hello": "Hello from Inngest!"}

app = FastAPI()

inngest.fast_api.serve(app, inngest_client, [rag_inngest_pdf])