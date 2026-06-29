# VisualLearn AI — Local MVP1 (Illustrated Notes)

Minimal local build of MVP1: upload notes (PDF/DOCX/TXT) → AI generates, per concept,
a simplified explanation + Mermaid diagram + real-life analogy + memory aid + revision
summary + practice quiz. Rendered in an interactive web view.

Built local-first and **cloud-swappable**: LLM (Anthropic→Bedrock), storage (local→S3),
DB (SQLite→Postgres), and background work (in-process→queue) all sit behind interfaces,
so moving to AWS later is a config/implementation swap, not a rewrite.

See `VisualLearnAI_Architecture.md` for the full product & system design.

---

## Prerequisites
- Python 3.14 (via the `py` launcher) and Node 18+ / npm — both already present here.
- An **Anthropic API key**.

## 1. Configure your API key
Edit `backend/.env` and set:
```
ANTHROPIC_API_KEY=sk-ant-your-real-key-here
```
(That file already exists from `.env.example`; the key is currently blank.)

## 2. Run the backend (FastAPI)
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
- API: http://127.0.0.1:8000   ·   Interactive docs: http://127.0.0.1:8000/docs

## 3. Run the frontend (Next.js)  — in a second terminal
```powershell
cd frontend
npm run dev
```
- App: http://localhost:3000

Upload `backend/sample_notes.txt` (semaphore / deadlock / normalization) to see it work.

---

## Optional: validate the AI pipeline first (no web/DB)
Fastest way to sanity-check output quality after adding your key:
```powershell
cd backend
.\.venv\Scripts\python.exe spike.py            # uses sample_notes.txt
.\.venv\Scripts\python.exe spike.py mynotes.pdf
```
Prints the segmented concepts and each 7-part block + Mermaid to the console.

---

## What's deferred (clean add-ons; see architecture doc)
Auth · S3 · Postgres · job queue · diffusion image art · PDF export · RAG · caching.
When AWS access lands, continue from here by implementing the cloud providers behind
the existing interfaces — pipeline, prompts, UI, and data model all carry forward.

## Project layout
```
backend/
  app/
    config.py            settings (.env)
    providers/           llm.py (Anthropic), storage.py (local)  ← cloud swap-points
    services/            ingestion, generation (segment + 7-part block), orchestrator
    models.py database.py  SQLite via SQLAlchemy
    api/routes.py        upload + job status endpoints
    main.py              FastAPI app
  spike.py               pipeline validation script
  sample_notes.txt
frontend/
  app/
    page.tsx             upload + progress + results
    components/          ConceptCard.tsx, Mermaid.tsx
    lib/api.ts           backend client
```
