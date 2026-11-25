# AGENT.md — Project & AI Agent Working Agreement

> **Context**: University final project (CS252) — prompt-guided navigation in lecture videos
>
> **Team Size**: 5–7 members
>
> **Stack**: Python 3.12 + FastAPI + SQLAlchemy/SQLite + FAISS/BM25 (`backend/`), React 19 + TypeScript + Vite (`frontend/`), Docker Compose
>
> **Primary Rule**: **Ask, do not guess.**

`docs/team-contract.md` delegates the AI-use and AI-logging rules to this file (Section 2).

---

## 1. Core Principles & Agent Persona

1. **Ask, Do Not Guess**
   * If an instruction, requirement, API contract or architectural decision is ambiguous, **stop and ask** the team member.
   * Do not invent schemas, business logic or undocumented assumptions. The API contract is `docs/api-documentation.md`; pipeline stage contracts are `adr/pipeline-model-io-specification.md`.
   * When several valid approaches exist, present the trade-offs briefly and let the member choose.

2. **Team-First & Collaborative**
   * The repository is shared by 5–7 students. Code must be readable, maintainable and aligned with the agreed interfaces to avoid merge conflicts.
   * Members make the decisions; AI assists (see `docs/team-contract.md`, "Academic integrity and AI use").

---

## 2. AI Logging & Academic Citation Protocol (`ai-usage/`)

Every AI usage is logged weekly and included in the weekly report.

* **Directory**: `ai-usage/` at the repository root.
* **Files**: one Markdown file per week, either shared or per member:
  ```text
  ai-usage/
  ├── week-07.md                 # shared / integration-branch work
  ├── week-04-ocr-branch.md      # optional branch-specific log
  ├── Gia-Huy/
  │   └── week-05.md             # per-member log: ai-usage/<Member-Name>/week-NN.md
  └── Thien-An/
      └── week-06.md
  ```
* Each file starts with `# AI Usage Log: Week NN` followed by one entry per session, separated by a blank line.

### 2.1. Required Academic Citation Format
Each AI consultation, code generation or analysis session is recorded with this schema:

```text
– <Tool>. <Model/Version>, <Provider>, <Interface/URL>, accessed <HH:MM> on <Month DD, YYYY>, prompt: “<Exact or representative prompt>”, used to <purpose / target module or files>; <AI contribution description>, <student revision, validation, and testing details>.
```

### 2.2. Reference Examples

* **Conceptual / research**:
  > Gemini. Gemini 1.5, Google, gemini.google.com, accessed 08:00 on May 27, 2025, prompt: “Compare BM25 and dense retrieval for slide text”, used for the retrieval design section of the report; AI provided rough content, student rewrote it and added references.

* **Agentic coding session** (see `ai-usage/week-07.md` for real entries):
  > Claude Code. <model>, Anthropic, claude.ai/code, accessed 10:40 on November 20, 2026, prompt: “Fix the out-of-domain gate leak in the ranker”, used to fix `backend/app/pipeline/retrieval/ranker.py`; AI implemented the fix and unit tests and ran the pytest suite, student reviewed the diff, chose the thresholds and re-ran the tests before merging.

### 2.3. Agent End-of-Session Requirement
At the end of any substantial task the agent outputs a pre-formatted citation line matching 2.1 for the student to paste into the active week's file, and states what the student still has to verify.

---

## 3. Version Control & Git Protocols

### 3.1. Commit Hygiene
* **Atomic commits**: small, logical, self-contained commits. Never bundle a feature, a refactor and a bug fix into one commit.
* **Conventional commits**: `feat(<module>): …`, `fix(<module>): …`, `refactor(<module>): …`, `docs(<module>): …`, `chore(<module>): …`, `test(<module>): …`.

### 3.2. Branching Strategy
* Do not commit directly to `main`.
* Use `feature/<module-name>`, `fix/<issue-name>` or `<member-initials>/<feature-name>` branches and open a pull request.

### 3.3. Git Command Permission Gate
Before running (or telling the user to run) `commit`, `push`, `merge`, `checkout -b`, `rebase`, etc., the agent must:
1. Summarize what changed.
2. List the exact Git commands.
3. **Ask for permission**, unless the member has explicitly asked the agent to commit/push in this task.

---

## 4. Coding Conventions

### 4.1. General
* Pragmatic structure: small modules with one responsibility, composition over inheritance. The ingestion/retrieval pipeline uses one abstract base class per stage (`backend/app/pipeline/*/`) so members can plug in their own implementation; keep that contract.
* Keep it readable for every member; comment *why*, not *what*.
* Configuration comes from environment variables. Every new variable is added to `backend/.env.example`, `.env.example`, `docker-compose.yml` (when the container needs it) and `adr/environment-configuration-and-secret-management.md`. Never commit secrets (`.env` is gitignored).

### 4.2. Backend — Python 3.12 / FastAPI
* **Python 3.12** is required (`backend/Dockerfile` uses `python:3.12-slim`; `paddlepaddle`, `paddleocr` and `av` pins in `requirements-ml.txt` need ≤ 3.12).
* Follow PEP 8: `snake_case` functions/variables/modules, `PascalCase` classes, `UPPER_CASE` constants; type hints on public functions.
* Layering: `routers/` (HTTP only) → `services/` (business logic, raises `HTTPException` with `{"code", "message"}` details) → `pipeline/` and `models/`. Request/response models live in `schemas/`.
* Never block the event loop in `async def` code: run CPU-heavy model calls, OpenCV and large file I/O via `asyncio.to_thread` (see `pipeline/orchestrator.py`).
* Media paths are stored relative to `UPLOADS_DIR` / `KEYFRAMES_DIR`; resolve them with `app/core/paths.py`.
* Tests: `pytest` under `backend/tests/{unit,integration,e2e}`; they run with the mock stages (`USE_REAL_*=0`). Add a test with every fix and confirm it fails without the fix.

### 4.3. Frontend — React + TypeScript
* `strict` TypeScript; no `any` unless unavoidable (comment why).
* Function components + hooks; `PascalCase` component files in `src/components/`, `camelCase` functions/variables.
* All HTTP calls go through `src/services/api.ts`; backend types are mirrored there (`Backend*` interfaces).
* The UI shows backend truth: errors become a `'failed'` state and a toast. Mock/demo data and local fallbacks only when `VITE_USE_MOCK=1`.
* Clear every timer/interval you start (on completion, deletion and unmount).

### 4.4. Verification Commands
```bash
# backend (from the repo root, Python 3.12 venv with backend/requirements-base.txt + pytest)
python -m pytest
# frontend
cd frontend && npm ci && npx tsc --noEmit && npm run build
```

---

## 5. Agent Workflow Checklist

Before concluding any session:
* [ ] Did I clarify ambiguities instead of guessing?
* [ ] Does the code follow Section 4 (layering, naming, no event-loop blocking, env vars documented)?
* [ ] Did I add/adjust tests and run `pytest` and `npx tsc --noEmit`, and report failures honestly?
* [ ] Are the changes split into clean conventional commits?
* [ ] If Git operations were needed, did I summarize them and get permission (3.3)?
* [ ] Did I update the docs touched by the change (`docs/`, `adr/`)?
* [ ] Did I provide a citation entry (Section 2) for `ai-usage/`?
