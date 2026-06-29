"""Coordinates the pipeline for one notes job and persists progress as it goes.

Runs in-process via FastAPI BackgroundTasks for the local build. The clean
swap-point later: replace this call site with a queued worker (RQ/Celery).
"""
from __future__ import annotations

from app.database import SessionLocal
from app.models import Concept, NotesJob
from app.providers.storage import get_storage
from app.services.generation import generate_block, segment
from app.services.ingestion import extract_text


def run_job(job_id: str) -> None:
    db = SessionLocal()
    try:
        job = db.get(NotesJob, job_id)
        if job is None:
            return
        job.status = "running"
        db.commit()

        path = get_storage().path_for(job.storage_key)
        text = extract_text(path)

        concepts = segment(text)
        if not concepts:
            job.status = "failed"
            job.error = "No concepts could be identified in the document."
            db.commit()
            return

        total = len(concepts)
        for i, c in enumerate(concepts):
            block = generate_block(c)
            db.add(
                Concept(
                    job_id=job.id,
                    title=c["title"],
                    order_index=i,
                    block=block,
                )
            )
            job.progress = int((i + 1) / total * 100)
            job.status = "partial" if i + 1 < total else "done"
            db.commit()
    except Exception as exc:  # noqa: BLE001 - surface any failure to the client
        db.rollback()
        job = db.get(NotesJob, job_id)
        if job is not None:
            job.status = "failed"
            job.error = str(exc)
            db.commit()
    finally:
        db.close()
