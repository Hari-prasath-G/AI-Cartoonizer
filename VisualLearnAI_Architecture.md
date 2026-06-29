# VisualLearn AI — System Architecture & Product Design

> **Author role:** Acting Startup CTO
> **Status:** Design proposal (pre-implementation). No application code in this document.
> **Date:** 2026-06-23

> **🎯 Locked launch decisions:**
> - **Build order:** MVP 1 (Illustrated Notes) first; MVP 2 (AI Visual Teacher) in Phase 2.
> - **Primary launch audience:** Engineering / college students (OS, DBMS, Networks, OOP).
> - **Rationale:** Notes-first grounds generation in the user's own document → minimal hallucination risk and no curriculum KB required at launch. Engineering concepts map directly onto the hybrid visual engine's strengths. The curated curriculum knowledge base (needed for JEE/NEET/UPSC and the Visual Teacher) is deferred to Phase 2, shrinking time-to-beta.

---

## 0. The One Decision That Defines This Product

Before architecture, the single most important engineering call:

**Educational visuals are NOT one problem. They are two problems with opposite solutions.**

| Visual type | Wrong approach | Right approach |
|---|---|---|
| Flowcharts, concept maps, timelines, sequence/state diagrams, ER diagrams, process diagrams | Diffusion image models (DALL·E / SDXL / Imagen) — they garble text, invent wrong arrows, can't be edited, aren't accessible | **LLM generates structured diagram code (Mermaid / Graphviz / SVG), rendered deterministically** |
| Infographics, "fact cards", revision summaries | Free-form image gen | **Templated HTML/SVG → rendered to image/PDF** (brand-consistent, cheap, pixel-perfect text) |
| Cartoons, real-life analogy scenes ("traffic signal controlling cars") | — | **Diffusion image model** (this is the only place it belongs) |

**Why this matters (CTO rationale):**
- Diffusion models produce *plausible-looking but factually wrong* diagrams — catastrophic for JEE/NEET/UPSC where correctness is the entire value proposition.
- Mermaid/SVG output is **~100–500× cheaper** than image generation, **editable**, **searchable**, **accessible (screen readers)**, **infinitely scalable resolution**, and **deterministically reproducible**.
- Diffusion is reserved for the ~15% of cases that are genuinely illustrative/emotional (analogies, mascots, scene art).

This decision flows into the AI Orchestration layer (§6) and the cost model (§14) — it is the difference between a viable unit economics story and a money-losing one.

---

## 1. Complete System Architecture (High Level)

```
                                  ┌───────────────────────────────────────┐
                                  │              CLIENTS                    │
                                  │  Web (Next.js)   •   PWA / Mobile web    │
                                  └───────────────────┬─────────────────────┘
                                                      │ HTTPS / WSS
                                            ┌─────────▼──────────┐
                                            │   CDN + WAF         │  (CloudFront + AWS WAF)
                                            └─────────┬──────────┘
                                            ┌─────────▼──────────┐
                                            │   API Gateway /     │
                                            │   Load Balancer     │  (ALB)
                                            └─────────┬──────────┘
                  ┌──────────────────────────────────┼───────────────────────────────────┐
                  │                                   │                                   │
          ┌───────▼────────┐               ┌──────────▼─────────┐              ┌──────────▼─────────┐
          │  Auth Service   │               │   Core API          │              │  Realtime/WS Gateway│
          │ (FastAPI)       │               │   (FastAPI)         │              │  (progress streams) │
          │ JWT / OAuth     │               │  REST + SSE         │              └──────────┬─────────┘
          └───────┬─────────┘               └──────────┬──────────┘                         │
                  │                                     │                                    │
                  │            ┌────────────────────────┼────────────────────────┐          │
                  │            │                         │                        │          │
          ┌───────▼─────┐ ┌────▼─────────┐    ┌──────────▼────────┐    ┌──────────▼──────┐   │
          │ PostgreSQL  │ │ Redis        │    │  Object Storage    │    │ Message Queue    │◄──┘
          │ + pgvector  │ │ cache+session│    │  (S3)              │    │ (SQS / Redis)    │
          └─────────────┘ └──────────────┘    └───────────────────┘    └────────┬─────────┘
                                                                                 │ jobs
                                                              ┌──────────────────▼───────────────────┐
                                                              │        ASYNC WORKER FLEET (Celery)      │
                                                              │  ingest • segment • orchestrate •        │
                                                              │  generate • render • assemble PDF        │
                                                              └──────────────────┬───────────────────┘
                                                                                 │
                  ┌──────────────────────────────────────────────────────────────┼───────────────┐
                  │                          AI ORCHESTRATION LAYER                │               │
        ┌─────────▼─────────┐  ┌──────────────▼───────────┐  ┌─────────────────────▼──┐  ┌─────────▼────────┐
        │ LLM Providers      │  │ Visual Router + Renderers │  │ Image Gen (diffusion)  │  │ Embeddings + RAG  │
        │ Claude Opus/Sonnet/│  │ Mermaid / Graphviz / SVG  │  │ Bedrock SDXL / Imagen  │  │ pgvector store    │
        │ Haiku (Bedrock/API)│  │ → headless render to PNG  │  │ (analogies only)       │  │                   │
        └────────────────────┘  └───────────────────────────┘  └────────────────────────┘  └───────────────────┘
```

**Architectural principles**
1. **Async-first.** Content generation takes 20s–3min. Nothing heavy runs in the request thread. All generation is a job; the UI streams progress.
2. **Deterministic where possible.** Diagrams/PDFs are reproducible from stored structured JSON, not re-prompted.
3. **Provider-abstracted AI.** A thin `LLMProvider` / `ImageProvider` interface so we can swap models per-task and per-cost without touching business logic.
4. **Cache aggressively.** Identical concept + audience + style → reuse generated assets (huge cost lever).
5. **Stateless API, stateful storage.** Horizontal scale on API and workers.

---

## 2. Frontend Architecture

**Stack:** Next.js 14+ (App Router) · React · TypeScript · Tailwind CSS · TanStack Query · Zustand (light client state) · shadcn/ui components.

```
Next.js App
├── (marketing)         public landing, pricing
├── (auth)              login / signup / oauth callback
├── (app)               authenticated shell
│   ├── upload          → Illustrated Notes generator (MVP 1)
│   ├── notes/[id]      → interactive notes viewer
│   ├── teacher         → "Teach me X" (MVP 2)
│   ├── course/[id]     → curriculum + lessons + progress
│   ├── library         → saved notes & courses
│   └── settings        → profile, exam track, billing
└── api/ (route handlers used only as a thin BFF proxy / SSE relay)
```

**Key choices**
- **Server Components** for data-heavy read views (notes viewer, course pages) → fast first paint, less JS shipped.
- **Streaming generation UI:** Server-Sent Events (SSE) from backend → progressive reveal of each concept block as it finishes (don't make the user wait for the whole document).
- **Diagram rendering on client:** Mermaid/SVG strings render in-browser (interactive, zoomable, copyable) AND server-side for PDF.
- **Rendering pipeline for content blocks:** a typed `ContentBlock` renderer registry (explanation | illustration | diagram | analogy | memory_aid | summary | quiz).
- **Offline/PWA:** cache viewed notes for revision on the go (high value for students).
- **Accessibility:** semantic HTML, alt text auto-generated for every visual (the LLM produces it as part of generation).

---

## 3. Backend Architecture

**Stack:** Python 3.12 · FastAPI · Pydantic v2 · SQLAlchemy 2.0 + Alembic · Celery (workers) · Redis · boto3.

**Service decomposition (modular monolith first, microservices later):**

```
backend/
├── api/                 FastAPI routers (thin controllers)
├── services/
│   ├── auth/            JWT, OAuth, sessions, RBAC
│   ├── ingestion/       PDF/DOCX/TXT extraction, OCR fallback
│   ├── segmentation/    topic & concept detection
│   ├── orchestration/   the AI pipeline coordinator
│   ├── generation/      explanation, analogy, memory aid, quiz
│   ├── visuals/         visual router + renderers
│   ├── curriculum/      MVP2 syllabus → chapters → lessons
│   ├── progress/        tracking, recommendations
│   ├── export/          PDF assembly
│   └── billing/         plans, usage metering
├── core/                config, security, LLM/Image provider clients
├── workers/             Celery tasks
└── db/                  models, migrations, repositories
```

**Why modular monolith (not microservices) for MVP:**
As CTO I am explicit here — a 3–6 person team shipping an MVP should **not** start with microservices. One deployable, clean module boundaries, shared DB. Extract services (ingestion, generation) into their own deployments *only* when scaling pressure or team size demands it. The module boundaries above are designed so extraction is mechanical later.

**Request vs. job split**
- Synchronous (fast): auth, CRUD, fetching results, streaming progress.
- Asynchronous (Celery): ingestion, segmentation, every AI generation step, image gen, PDF assembly. Each is an idempotent, retryable task with status persisted.

---

## 4. Database Schema (PostgreSQL + pgvector)

```sql
-- ===== Identity & Access =====
users (
  id              uuid pk,
  email           citext unique not null,
  password_hash   text,                  -- null if OAuth-only
  full_name       text,
  role            text default 'student', -- student|teacher|admin|institution
  exam_track      text,                   -- jee|neet|upsc|engineering|school|null
  created_at      timestamptz,
  last_login_at   timestamptz
)

oauth_accounts (
  id              uuid pk,
  user_id         uuid fk->users,
  provider        text,                   -- google|github|microsoft
  provider_uid    text,
  unique(provider, provider_uid)
)

-- ===== MVP 1: Illustrated Notes from uploads =====
documents (
  id              uuid pk,
  user_id         uuid fk->users,
  filename        text,
  mime_type       text,
  s3_key          text,
  status          text,                   -- uploaded|extracting|ready|failed
  page_count      int,
  created_at      timestamptz
)

notes_jobs (                              -- one generation run over a document
  id              uuid pk,
  document_id     uuid fk->documents,
  user_id         uuid fk->users,
  status          text,                   -- queued|running|partial|done|failed
  progress        int,                    -- 0..100
  options         jsonb,                  -- audience, depth, style, language
  error           text,
  created_at      timestamptz,
  completed_at    timestamptz
)

topics (
  id              uuid pk,
  notes_job_id    uuid fk->notes_jobs,
  title           text,
  order_index     int
)

concepts (
  id                  uuid pk,
  topic_id            uuid fk->topics,
  title               text,
  source_text         text,               -- original extracted passage
  needs_visual        bool,
  recommended_visual  text,               -- diagram|flowchart|cartoon|infographic|timeline|concept_map|none
  order_index         int
)

concept_outputs (                         -- the 7-part generated block per concept
  id                  uuid pk,
  concept_id          uuid fk->concepts,
  simplified          text,
  analogy             text,
  memory_aid          text,
  revision_summary    text,
  visual_kind         text,
  visual_spec         jsonb,              -- mermaid/svg source OR image-gen prompt+params
  visual_asset_id     uuid fk->assets,    -- rendered result
  alt_text            text,
  created_at          timestamptz
)

quiz_questions (
  id              uuid pk,
  concept_id      uuid fk->concepts,
  qtype           text,                   -- mcq|short|conceptual
  question        text,
  options         jsonb,                  -- for mcq
  answer          text,
  explanation     text,
  difficulty      text                    -- easy|medium|hard
)

-- ===== MVP 2: AI Visual Teacher (generated curriculum) =====
courses (
  id              uuid pk,
  user_id         uuid fk->users,         -- owner (generated per request)
  subject         text,                   -- "Operating Systems"
  prompt          text,                   -- raw "Teach me ..."
  exam_track      text,
  status          text,
  created_at      timestamptz
)

chapters (
  id          uuid pk, course_id uuid fk->courses,
  title       text, order_index int, summary text
)

lessons (
  id          uuid pk, chapter_id uuid fk->chapters,
  title       text, order_index int,
  status      text,                       -- pending|generated
  content     jsonb                       -- explanation, diagrams, analogy, summary refs
)

lesson_quizzes ( id uuid pk, lesson_id uuid fk->lessons, questions jsonb )

-- ===== Progress & Recommendations =====
progress (
  id              uuid pk,
  user_id         uuid fk->users,
  lesson_id       uuid fk->lessons,
  status          text,                   -- not_started|in_progress|completed
  quiz_score      numeric,
  time_spent_sec  int,
  last_seen_at    timestamptz,
  unique(user_id, lesson_id)
)

-- ===== Shared assets =====
assets (
  id          uuid pk,
  kind        text,                       -- png|svg|pdf
  s3_key      text,
  width int, height int, bytes bigint,
  meta        jsonb,
  created_at  timestamptz
)

-- ===== RAG store =====
knowledge_chunks (
  id          uuid pk,
  source_type text,                       -- user_document|curriculum_kb
  source_id   uuid,                       -- document_id or course_id
  user_id     uuid,                       -- scoping for uploaded docs
  content     text,
  embedding   vector(1536),               -- pgvector
  metadata    jsonb
)
-- index: ivfflat (embedding vector_cosine_ops)

-- ===== Generation cache (cost lever) =====
generation_cache (
  cache_key   text pk,                    -- hash(concept_text + audience + style + version)
  payload     jsonb,                      -- reusable concept_output / visual_spec
  asset_id    uuid,
  hits        int default 0,
  created_at  timestamptz
)

-- ===== Billing / usage =====
subscriptions ( id uuid pk, user_id uuid, plan text, status text, renews_at timestamptz )
usage_events ( id uuid pk, user_id uuid, kind text, units int, cost_cents int, created_at timestamptz )
```

---

## 5. AI Orchestration Architecture

This is the heart of the product. Implemented as a **pipeline of typed stages**, each a Celery task, coordinated by an orchestrator that persists state after every stage (so failures resume, not restart).

```
                         ┌──────────────────────────────────────────────┐
  Upload / "Teach me X" → │              ORCHESTRATOR                      │
                         └───────────────┬──────────────────────────────┘
   ┌─────────────────────────────────────┼───────────────────────────────────────────┐
   ▼                  ▼                   ▼                  ▼                ▼          ▼
[1 Extract]      [2 Segment]        [3 Visual Router]   [4 Generate]    [5 Render]  [6 Assemble]
 PDF/DOCX/TXT    topics+concepts    per concept decide  parallel fan-   mermaid/svg  web view +
 +OCR fallback   (LLM, cheap model) visual type +       out generation  →PNG; image   PDF
                                    whether needed       (per concept)   gen for art
```

**Stage detail**

| Stage | Model tier | What it does |
|---|---|---|
| 1. Extract | none (libs) | `pdfplumber`/`PyMuPDF` for text; `python-docx`; OCR (`Tesseract`/Textract) fallback for scanned PDFs |
| 2. Segment | **Haiku** (cheap, fast) | Split into topics → concepts; output structured JSON. RAG-index chunks. |
| 3. Visual Router | **Haiku** | For each concept decide: `needs_visual?` and `which kind?` (the "intelligent teacher decides" requirement) |
| 4. Generate | **Sonnet** (balanced) | Produce the 7-part block: simplified explanation, analogy, memory aid, summary, quiz, alt text, and the *visual spec* (Mermaid/SVG code or image prompt) |
| 5. Render | none / image model | Mermaid/Graphviz/SVG → PNG via headless renderer; diffusion only for cartoon/analogy art |
| 6. Assemble | none | Compose interactive web view + queue PDF export |

**Model routing strategy (model-agnostic via provider interface):**
- **Classification/segmentation/routing → Claude Haiku 4.5** (cheapest, fast, high volume).
- **Content generation → Claude Sonnet 4.6** (quality/cost balance for the bulk work).
- **Curriculum design / hard reasoning (MVP2 syllabus planning, tough concepts) → Claude Opus 4.8** (sparingly).
- All behind an `LLMProvider` interface; on AWS, served via **Amazon Bedrock** to keep data in-VPC and simplify billing. Direct Anthropic API as fallback.

**Reliability patterns**
- **Structured outputs everywhere** (tool/JSON schema) — never parse free text.
- **Per-stage retries** with exponential backoff; **idempotency keys** per concept.
- **Partial delivery:** concept blocks stream to the UI as each completes (`status=partial`).
- **Guardrails:** a lightweight factuality check pass on exam-track content; "preserve correctness" is enforced by asking the generator to cite the source passage and flag uncertainty.

---

## 6. RAG Architecture (Yes — needed, but scoped)

RAG is needed for **two distinct reasons**:

1. **MVP 1 (uploaded notes):** Ground generation in the *user's actual document* so explanations don't drift from their syllabus. Chunk the uploaded doc → embed → retrieve relevant context per concept during generation. This keeps "preserve correctness" honest.

2. **MVP 2 (AI Visual Teacher):** "Teach me Operating Systems" has no source doc — hallucination risk is real, especially for exam tracks. Maintain a **curated curriculum knowledge base** (NCERT/standard textbooks/syllabi for JEE/NEET/UPSC) → embed → retrieve to ground lessons.

**Design:**
- **Vector store: pgvector inside the existing Postgres** for MVP. Do *not* add a separate vector DB (Pinecone/Weaviate) until scale demands — fewer moving parts, transactional consistency, lower cost. Re-evaluate at ~10M+ chunks.
- Embeddings via Bedrock/Titan or `text-embedding-3` class model, `vector(1536)`.
- Chunking: semantic/paragraph-aware, ~500 tokens, 15% overlap.
- Retrieval: cosine top-k + metadata filter (scope to user's document or exam track). Optional re-rank for curriculum KB.

**What we DON'T need RAG for:** memory aids, analogies, quiz phrasing — those are pure generation.

---

## 7. Image Generation Workflow

```
concept_output.visual_spec
        │
        ├── kind ∈ {flowchart, concept_map, timeline, sequence, ER, state, process}
        │        └─► LLM emitted Mermaid/Graphviz code
        │                 └─► validate syntax → headless render (mermaid-cli / Kroki) → SVG + PNG → S3
        │
        ├── kind = infographic / fact_card / revision_card
        │        └─► LLM emits structured data → fill branded HTML/SVG template → render to PNG → S3
        │
        └── kind ∈ {cartoon, analogy_scene, illustration}
                 └─► LLM emits diffusion prompt (+ style preset, safe-for-edu negative prompts)
                          └─► Bedrock SDXL / Imagen / DALL·E → moderation check → S3
```

**Why hybrid (restating the §0 decision concretely):**
- 80–85% of educational visuals are *structural* → deterministic code render. Cheap, correct, editable, accessible.
- 15–20% are *illustrative* → diffusion.
- Every image gets **content moderation** (no inappropriate output for a student product) and **auto alt-text**.
- All assets are cached and content-addressed (hash of spec) → identical concept reused across users for free.

---

## 8. PDF Generation Workflow

- **Async job** (`export` service). Never block a request.
- Render the same `ContentBlock` structures server-side into print-optimized HTML, then **HTML→PDF via Playwright/Chromium** (best fidelity for SVG diagrams + math via KaTeX) or WeasyPrint for simpler layouts.
- Diagrams embedded as **vector SVG** (crisp at any zoom/print).
- Branded cover, table of contents, per-concept layout matching the web view, quiz section, answer key at the end.
- Output → S3 → signed URL; cache by `(notes_job_id, template_version)`.

---

## 9. Authentication System

- **JWT access tokens** (short-lived, 15 min) + **refresh tokens** (httpOnly secure cookie, rotating, revocable in DB).
- **OAuth 2.0 / OIDC**: Google (primary for students), Microsoft (institutions), GitHub (engineering students).
- Password auth with Argon2id hashing; email verification; password reset via signed token.
- **RBAC:** `student | teacher | institution_admin | admin`.
- Optional later: SSO (SAML) for institutions, MFA for admins.
- Rate limiting on auth endpoints; account lockout/backoff on brute force.

---

## 10. User Management

- Profile: name, email, **exam_track** (drives default tone/difficulty/analogy domain), language preference.
- Library: saved notes, generated courses, downloads.
- **Institution/teacher hierarchy (secondary users):** an `institution` can own seats; teachers create class groups; students join via invite code. (Phase 2.)
- Usage dashboard (docs processed, courses generated) tied to plan limits.
- GDPR/DPDP: data export + delete account (cascade delete documents, assets, RAG chunks).

---

## 11. Progress Tracking

- Per-lesson `progress` rows (status, quiz score, time spent).
- **Mastery model:** rolling score per concept/topic from quiz performance → drives the "Recommended next steps" (Step 6 of MVP2 workflow).
- **Spaced-repetition revision queue:** concepts with weak scores resurface for revision (directly serves the "revision speed" vision goal).
- Streaks & completion %, lightweight gamification for engagement.
- Analytics events → product metrics (retention, completion, quiz lift).

---

## 12. Scalability Plan

**Phase 1 (0–10k users): single region, modular monolith.**
- 2× API containers behind ALB, 2–4 Celery workers, 1 Postgres (Multi-AZ), 1 Redis, S3, CloudFront.
- Autoscale workers on queue depth (the real bottleneck is AI throughput, not web traffic).

**Phase 2 (10k–100k): scale the bottlenecks.**
- Separate worker queues by stage (`ingest`, `generate`, `render`, `pdf`) with independent autoscaling.
- Postgres read replicas; PgBouncer connection pooling.
- Redis for hot caches; move generation cache hits to the front of the pipeline.
- Extract `ingestion` and `image-render` into their own services if they dominate.

**Phase 3 (100k+):**
- Multi-region read; vector store evaluation (dedicated DB if pgvector strained).
- LLM cost controls: batch/cheaper tiers, distillation of routing model, heavy caching.
- Per-tenant rate limits & fair queuing so one institution can't starve others.

**Bottleneck reality check (CTO note):** This product's scaling constraint is **LLM/image cost & latency and provider rate limits**, not CPU. Architect around *queue depth, caching, and model routing*, not web server count.

---

## 13. Cost Estimation

**Per-unit AI cost (illustrative, Bedrock/Anthropic + image gen; rounded):**

| Unit | Composition | Est. cost |
|---|---|---|
| Illustrated Notes — 10-page doc | extract (free) + segment (Haiku) + route + ~15 concepts generated (Sonnet) + ~3 diffusion images + diagrams (free render) | **~$0.10–0.25** |
| One generated lesson (MVP2) | RAG retrieve + Sonnet generation + 1–2 diagrams + 1 image | **~$0.03–0.08** |
| Full course (~30 lessons) | | **~$1.50–3.00** |
| Diagram (Mermaid/SVG) | LLM code + free render | **~$0.001–0.005** |
| Diffusion image | SDXL/Imagen | **~$0.01–0.04** each |

**Why so cheap:** the §0 hybrid decision. If we naïvely image-genned every visual, a single notes doc would cost **$1–3+** instead of cents.

**Monthly infra at ~10k MAU (order-of-magnitude):**
- Compute (API + workers, ECS Fargate): ~$400–800
- Postgres (Multi-AZ, pgvector): ~$200–400
- Redis: ~$100
- S3 + CloudFront: ~$100–300
- **AI variable cost: dominant line** — model on usage (e.g., 10k users × 5 docs/mo × $0.15 ≈ **$7,500/mo**). This is the number that determines pricing.

**Cost levers:** generation cache (dedupe identical concepts across users), model routing (Haiku for volume), diagram-as-code, batch processing, free-tier usage caps.

**Pricing implication:** Freemium (e.g., 3 docs/mo free) + Student plan (~₹199–399/mo) + Institution seats. Gross margin healthy *because* of the hybrid visual strategy.

---

## 14. Security Considerations

- **Transport & storage:** TLS everywhere; S3 SSE encryption; Postgres encryption at rest; secrets in AWS Secrets Manager (never in env files committed).
- **AuthZ:** every query scoped by `user_id`; row-level ownership checks; signed, expiring S3 URLs (no public buckets).
- **Uploads:** file-type validation, size limits, malware scan, sandboxed extraction, strip macros from DOCX.
- **Prompt-injection defense:** uploaded documents are *untrusted input* — never let extracted text alter system instructions; keep RAG context in a clearly delimited, non-authoritative role.
- **Content moderation:** all generated images screened; output appropriate for minors (school students are users).
- **PII / compliance:** India DPDP Act + GDPR alignment; data export & delete; data residency (host in `ap-south-1` Mumbai for Indian student base).
- **Abuse/cost protection:** per-user rate limits + usage caps so a malicious user can't run up the AI bill.
- **Observability/audit:** structured logs, audit trail on auth & billing, anomaly alerts on spend.

---

## 15. Cloud Deployment Strategy

**Provider: AWS (`ap-south-1` Mumbai primary).** Docker-based.

```
Dev → CI (lint, test, build images) → push to ECR → deploy to ECS Fargate (staging) → promote to prod
```

- **Containers:** ECS Fargate (simplest path to autoscaling without managing k8s; revisit EKS at scale).
- **Data:** RDS PostgreSQL (Multi-AZ) + pgvector; ElastiCache Redis; S3; CloudFront + WAF.
- **Async:** SQS (or Redis) + Celery workers as a separate Fargate service, autoscaling on queue depth.
- **AI:** Amazon Bedrock (Claude + image models) keeps inference in-VPC; Anthropic API as fallback provider.
- **IaC:** Terraform. **CI/CD:** GitHub Actions. **Secrets:** Secrets Manager. **Observability:** CloudWatch + OpenTelemetry → (Grafana/Datadog).
- **Environments:** dev / staging / prod, separate accounts ideally.
- Frontend (Next.js) on **Vercel** (fastest DX) *or* same ECS/CloudFront — Vercel recommended for MVP speed.

---

# DELIVERABLES

## D1. Product Architecture
Covered in §1. Two product surfaces (Illustrated Notes, AI Visual Teacher) sharing one orchestration + visual-generation engine. The reusable core is the **concept → 7-part block (explain/illustrate/analogy/memory/summary/quiz/alt-text)** generator.

## D2. High-Level Design (HLD)
Async, event-driven pipeline; modular monolith API; worker fleet for generation; hybrid visual engine (code-rendered diagrams + templated infographics + diffusion art); pgvector RAG; streaming UI. See §1, §3, §5.

## D3. Low-Level Design (LLD)
- **Orchestrator** = state machine persisted in `notes_jobs`/`courses`; each stage a Celery task keyed by idempotency id.
- **Provider interfaces:** `LLMProvider.complete(schema)`, `ImageProvider.generate(prompt, params)`, `Renderer.render(spec)→asset`.
- **ContentBlock** typed union rendered identically on web (React) and PDF (server HTML).
- **Visual Router** returns `{needs_visual: bool, kind: enum}`; generator emits `visual_spec` consumed by the matching renderer.
- Retry/backoff, partial-result streaming via SSE, generation cache lookup before any model call.

## D4. Database Schema
Full schema in §4 (PostgreSQL + pgvector).

## D5. API Design (representative REST)

```
# Auth
POST   /auth/signup
POST   /auth/login
POST   /auth/oauth/{provider}
POST   /auth/refresh
POST   /auth/logout

# MVP1 — Illustrated Notes
POST   /documents                 (multipart upload → returns document_id)
POST   /notes/jobs                {document_id, options} → notes_job_id
GET    /notes/jobs/{id}           status + progress
GET    /notes/jobs/{id}/stream    SSE: concept blocks as they complete
GET    /notes/jobs/{id}/result    full structured result
POST   /notes/jobs/{id}/export    → pdf job
GET    /exports/{id}              signed PDF url

# MVP2 — AI Visual Teacher
POST   /courses                   {prompt:"Teach me OS", exam_track}
GET    /courses/{id}              chapters + lessons
GET    /lessons/{id}              generated lesson content
POST   /lessons/{id}/quiz/submit  {answers} → score
GET    /me/progress               progress + recommendations

# User
GET    /me      PATCH /me      GET /library
DELETE /me      (data deletion)
```
Conventions: JSON, cursor pagination, idempotency keys on POST generation, problem+json errors, versioned `/v1`.

## D6. Folder Structure
See §2 (frontend) and §3 (backend). Monorepo with `apps/web`, `apps/api`, `packages/shared-types`.

## D7. MVP Roadmap
> Sequenced for the locked decisions: **Illustrated Notes first, engineering/college audience.** MVP2 + curriculum KB deferred to Phase 2.

**Phase 1 — Illustrated Notes beta (~14 weeks):**
- **M0 (Weeks 1–2):** Foundations — auth (Google OAuth + email), upload, S3, DB, CI/CD, LLM/Image provider interfaces.
- **M1 (Weeks 3–6):** Notes core — extract → segment → Visual Router → generate 7-part block → streaming web view. Diagrams via Mermaid only (no diffusion yet). Tuned for engineering concepts (OS/DBMS/Networks/OOP).
- **M2 (Weeks 7–9):** Visual engine — diagram/concept-map/timeline rendering + diffusion analogy art + content moderation + PDF export.
- **M3 (Weeks 10–12):** RAG grounding over the **uploaded document** (correctness for the user's own notes) + generation cache + library/saving.
- **M4 (Weeks 13–14):** Polish, usage limits/freemium, observability → **beta launch to engineering students.**

**Phase 2 — AI Visual Teacher (post-beta):**
- Curated **curriculum knowledge base** (start with engineering subjects, then expand to JEE/NEET/UPSC), curriculum generation, lessons, progress tracking, recommendations, factuality guardrails.

## D8. User Journey Diagrams

```
STUDENT — Illustrated Notes:
 Sign up → set exam track → upload PDF → watch concepts stream in
        → study interactive view → take quiz → download PDF → save to library

STUDENT — AI Visual Teacher:
 "Teach me DBMS" → see chapters → open lesson (explain+diagram+analogy)
        → quiz → progress updates → recommended next lesson → revision queue
```

## D9. Wireframes (low-fidelity)

```
UPLOAD                          NOTES VIEWER                    TEACHER
┌─────────────────────┐         ┌──────────────────────┐       ┌────────────────────┐
│  Drop PDF/DOCX/TXT  │         │ ◀ Topic nav │ Concept │       │  "Teach me ____"   │
│   [ ⬆ choose file ] │         │ • Semaphore │ ┌──────┐│       │  [exam track ▼]    │
│  Audience: [JEE ▼]  │         │ • Deadlock  │ │Simpl.││       │  ┌──────────────┐  │
│  Style:    [Diagram]│         │ • Norm...   │ │Diagram││      │  │Ch1 ▸ lessons │  │
│   [ Generate → ]    │         │             │ │Analogy││      │  │Ch2 ▸ lessons │  │
└─────────────────────┘         │ progress ███│ │Quiz   ││      │  └──────────────┘  │
                                └──────────────────────┘       │  progress: 40%     │
                                                                └────────────────────┘
```

## D10. AI Workflow Diagrams
See §5 (pipeline) and §7 (visual decision tree).

## D11. Cost Analysis
See §13 — per-unit AI cost, monthly infra at 10k MAU, cost levers, pricing implication.

## D12. Development Milestones
Aligned to D7 roadmap. Definition of done per milestone: tested, deployed to staging, demoable. Beta launch target end of M4 (~16 weeks) with a 3–5 engineer team.

---

## CTO Summary — The 5 Things That Make or Break This

1. **Hybrid visual engine** (diagrams-as-code, not image-gen) — correctness + 100× cost savings. This is your moat AND your unit economics.
2. **Async pipeline with streaming** — generation is slow; the UX must reveal progressively.
3. **Aggressive generation caching** — students study the same concepts; pay to generate "Semaphore" once.
4. **RAG grounding for exam tracks** — hallucination is unacceptable for JEE/NEET/UPSC; ground in curated KB.
5. **Modular monolith first** — resist microservices until scale forces it; ship the MVP in ~16 weeks.
