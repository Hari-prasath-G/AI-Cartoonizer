"""REST endpoints for MVP1 (Illustrated Notes)."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import NotesJob
from app.providers.storage import get_storage
from app.services.orchestrator import run_job

router = APIRouter(prefix="/api/notes", tags=["notes"])

ALLOWED = {".pdf", ".docx", ".txt", ".md"}
MAX_BYTES = 10 * 1024 * 1024  # 10 MB


@router.post("/upload")
async def upload(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    name = file.filename or "upload"
    suffix = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
    if suffix not in ALLOWED:
        raise HTTPException(400, f"Unsupported file type '{suffix}'. Allowed: {sorted(ALLOWED)}")

    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(400, "File too large (max 10 MB).")
    if not data:
        raise HTTPException(400, "Empty file.")

    key = get_storage().save(data, filename=name)
    job = NotesJob(filename=name, storage_key=key, status="queued", progress=0)
    db.add(job)
    db.commit()
    db.refresh(job)

    # Run the pipeline in the background (local stand-in for a job queue).
    background.add_task(run_job, job.id)
    return {"job_id": job.id, "status": job.status}


@router.get("/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(NotesJob, job_id)
    if job is None:
        raise HTTPException(404, "Job not found.")
    return {
        "job_id": job.id,
        "filename": job.filename,
        "status": job.status,
        "progress": job.progress,
        "error": job.error,
        "concepts": [
            {"id": c.id, "title": c.title, "order_index": c.order_index, "block": c.block}
            for c in job.concepts
        ],
    }
