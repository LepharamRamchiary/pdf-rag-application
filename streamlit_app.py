import asyncio
import json
import os
from pathlib import Path
import time
import uuid

import streamlit as st
import inngest
from dotenv import load_dotenv
import requests

load_dotenv()

st.set_page_config(page_title="RAG Ingest PDF", page_icon="📄", layout="centered")
user_id = st.session_state.setdefault("rag_user_id", str(uuid.uuid4()))


@st.cache_resource
def get_inngest_client() -> inngest.Inngest:
    return inngest.Inngest(app_id="rag_app", is_production=False)


# Save an uploaded PDF file to the local filesystem
def save_uploaded_pdf(file) -> Path:
    uploads_dir = Path("uploads")
    uploads_dir.mkdir(parents=True, exist_ok=True)
    file_path = uploads_dir / file.name
    file_bytes = file.getbuffer()
    file_path.write_bytes(file_bytes)
    return file_path


# Send an event to Inngest to trigger the PDF ingestion process
async def send_rag_ingest_event(pdf_path: Path) -> None:
    client = get_inngest_client()
    await client.send(
        inngest.Event(
            name="rag/inngest_pdf",
            data={
                "pdf_path": str(pdf_path.resolve()),
                "source_id": pdf_path.name,
                "user_id": user_id,
            },
        )
    )


# Streamlit form for uploading and ingesting a PDF file
st.title("Upload a PDF to Ingest")
uploaded = st.file_uploader("Choose a PDF", type=["pdf"], accept_multiple_files=False)

if uploaded is not None:
    with st.spinner("Uploading and triggering ingestion..."):
        path = save_uploaded_pdf(uploaded)
        # Kick off the event and block until the send completes
        asyncio.run(send_rag_ingest_event(path))
        # Small pause for user feedback continuity
        time.sleep(0.3)
    st.success(f"Triggered ingestion for: {path.name}")
    st.caption("You can upload another PDF if you like.")

st.divider()
st.title("Ask a question about your PDFs")


# Send an event to Inngest to trigger the RAG query process
async def send_rag_query_event(question: str, top_k: int) -> str:
    client = get_inngest_client()
    event_ids = await client.send(
        inngest.Event(
            name="rag/query_pdf_ai",
            data={
                "question": question,
                "top_k": top_k,
                "user_id": user_id,
            },
        )
    )

    if not event_ids:
        raise RuntimeError("Inngest did not return an event ID for the question.")
    return event_ids[0]


# Get the base URL for the Inngest API
def _inngest_api_base() -> str:
    # Local dev server default; configurable via env
    return os.getenv("INNGEST_API_BASE", "http://127.0.0.1:8288/v1")


# Fetch the list of runs for a given Inngest event ID
def fetch_runs(event_id: str) -> list[dict]:
    url = f"{_inngest_api_base()}/events/{event_id}/runs"
    resp = requests.get(url, timeout=(5, 15))
    resp.raise_for_status()
    data = resp.json()
    runs = data.get("data") if isinstance(data, dict) else None
    if not isinstance(runs, list):
        raise RuntimeError("Unexpected response from the Inngest runs API.")
    return runs


# Read and validate the output of a completed Inngest run
def _read_run_output(output: object) -> dict:
    while True:
        if isinstance(output, str):
            try:
                output = json.loads(output)
            except json.JSONDecodeError as exc:
                raise RuntimeError("Inngest returned an unreadable run output.") from exc

        if not isinstance(output, dict):
            raise RuntimeError("Inngest completed the run without a structured answer.")

        if "answer" in output:
            answer = output["answer"]
            if not isinstance(answer, str) or not answer.strip():
                raise RuntimeError("The completed run contained an empty answer.")
            return output

        nested_output = next(
            (output[key] for key in ("output", "result", "data") if key in output),
            None,
        )
        if nested_output is None:
            keys = ", ".join(sorted(output.keys())) or "none"
            raise RuntimeError(
                f"The completed run output has no answer field (available keys: {keys})."
            )
        output = nested_output


# Wait for the output of a completed Inngest run, polling until it is available or a timeout occurs
def wait_for_run_output(event_id: str, timeout_s: float = 120.0, poll_interval_s: float = 0.5) -> dict:
    start = time.time()
    last_status = None
    completed_without_output = False
    while True:
        runs = fetch_runs(event_id)
        if runs:
            run = runs[0]
            status = str(run.get("status") or "")
            normalized_status = status.lower()
            last_status = status or last_status
            if normalized_status in ("completed", "succeeded", "success", "finished"):
                output = run.get("output")
                if output is None and isinstance(run.get("data"), dict):
                    output = run["data"]
                if output is not None:
                    return _read_run_output(output)
                completed_without_output = True
            if normalized_status in ("failed", "cancelled"):
                details = run.get("error") or run.get("failure") or "See the Inngest run details."
                raise RuntimeError(f"Function run {status}: {details}")
        if time.time() - start > timeout_s:
            if completed_without_output:
                raise RuntimeError(
                    "Inngest marked the run complete but did not return its output. "
                    "Check the run details in the Inngest UI."
                )
            raise TimeoutError(f"Timed out waiting for run output (last status: {last_status})")
        time.sleep(poll_interval_s)


# Streamlit form for asking questions about ingested PDFs
with st.form("rag_query_form"):
    question = st.text_input("Your question")
    top_k = st.number_input("How many chunks to retrieve", min_value=1, max_value=20, value=5, step=1)
    submitted = st.form_submit_button("Ask")

    if submitted and question.strip():
        try:
            with st.spinner("Sending event and generating answer..."):
                event_id = asyncio.run(send_rag_query_event(question.strip(), int(top_k)))
                output = wait_for_run_output(event_id)
        except (requests.RequestException, RuntimeError, TimeoutError) as exc:
            st.error(f"Could not retrieve the answer: {exc}")
        else:
            st.subheader("Answer")
            st.write(output["answer"])
            sources = output.get("sources", [])
            if sources:
                st.caption("Sources")
                for source in sources:
                    st.write(f"- {source}")
