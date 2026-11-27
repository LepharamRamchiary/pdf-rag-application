import logging
import os
from fastapi import FastAPI
from dotenv import load_dotenv
import inngest
import inngest.fast_api
from inngest.experimental import ai
import uuid
import datetime

load_dotenv()

inngest_client = inngest.Inngest(
    app_id="pdf-rag-application",
    logging=logging.getLogger("uvicorn"),
    is_production=False,
    serializer=inngest.PydanticSerializer()
)

app = FastAPI()

app.get("/")
def get_notes():
    return {"message": "Hello, World!"}
    
inngest.fast_api.serve(app, inngest_client, [])