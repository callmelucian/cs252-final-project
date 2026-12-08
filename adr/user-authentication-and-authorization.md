# ADR: MVP Password Authentication (AuthN) and Workspace Authorization (AuthZ)

## Status

Accepted

## Context

Previously, the platform had no backend authentication (`backend/main.py`) and only a client-side `mockAuthService` in the frontend (`frontend/src/services/auth.ts`) that accepted any password of 4+ characters. Every endpoint (`videos`, `corpora`, `jobs`, `media`, `metadata`, `search`, `notebooks`) was open to anyone who could reach port 8000, and all lectures/notebooks lived in a single unisolated global namespace. Meanwhile, the UI uses `<video src>` and `<img src>` tags pointing to `/api/v1/media/...` and `EventSource` SSE streams pointing to `/api/v1/jobs/{id}/events`, neither of which can attach custom `Authorization: Bearer` headers.

### Computational Thinking Analysis

#### 1. Decomposition
We decompose authentication and access control into five orthogonal layers:
1. **Cryptographic Primitives (`app/core/security.py`)**: Salted `hashlib.scrypt` password hashing (zero external dependencies), SHA-256 session token digests, constant-time comparisons (`hmac.compare_digest`), and an in-memory sliding-window login rate limiter.
2. **Identity & Session Storage (`app/models/db_models.py`, `app/core/database.py`)**: `users` and `sessions` tables plus `owner_id` columns on `videos`, `corpora`, and `notebooks`, with non-destructive SQLite schema migration assigning legacy unowned content to the bootstrap admin.
3. **Request Identity Dependencies (`app/core/deps.py`)**: `get_current_user` (`401 UNAUTHENTICATED`), `require_admin` (`403 ADMIN_REQUIRED`), and `require_upload_permission` resolving the `HttpOnly` session cookie across every workspace endpoint.
4. **Centralized Access Predicates (`app/services/access_service.py`)**: Single source of truth for per-user ownership checks (`owner_id == user.id` or `admin`) and returning `404` for inaccessible private IDs so existence is never leaked.
5. **Frontend Auth State & UI (`services/auth.ts`, `LoginPage.tsx`, `SettingsModal.tsx`)**: Same-origin cookie handling (`withCredentials: true`), 401 session-expiry interception, Sign In / Create Account tabs, strict login gating (unauthenticated visitors see `<LoginPage />`), and an Admin User Management section.

#### 2. Pattern Recognition
- **Same-Origin `HttpOnly` Session Cookie + Server-Side Store**: Because browsers send cookies automatically on `<video>`, `<img>`, and `EventSource` requests without exposing tokens to JS (`XSS` mitigation), and all API traffic is proxied under `/api` (Vite in dev, nginx in Docker), server-backed cookie sessions avoid signed-URL token plumbing and support immediate logout/user-disable revocation.
- **Non-Leaking 404 Pattern**: Attempting to view, stream, search, or edit another user's private video, corpus, job, or notebook returns `404` instead of `403`, preventing resource ID enumeration; unauthenticated calls return `401`.

#### 3. Abstraction
All authorization logic is isolated behind `access_service.py` and `deps.py` dependencies rather than duplicated SQL filters across routers. Both ingestion background tasks and internal service calls remain decoupled from user HTTP sessions.

#### 4. Algorithm / Systematic Decision Design
- **Password Verification**: Constant-time `scrypt(N=16384, r=8, p=1, dklen=32)` with random 16-byte salt; unknown usernames execute a dummy scrypt verification (`verify_dummy_password`) to neutralize timing side-channels.
- **Bootstrap Admin Seeding**: On first startup when `users` is empty, an admin account is created from `ADMIN_USERNAME` (default `admin`) and `ADMIN_PASSWORD`, or a random 16-character URL-safe password logged once at `WARNING` level if `ADMIN_PASSWORD` is omitted; all pre-auth records (`owner_id IS NULL`) are assigned to this admin.

## Decision

Adopt password-only authentication using stdlib `hashlib.scrypt`, SQLite-persisted SHA-256 session tokens delivered via `HttpOnly; SameSite=Lax; Path=/api` cookies (`lecture_nav_session`), strict login gating (`401` when logged out), private per-user workspaces (`user` / `admin`), optional self-registration (`ALLOW_REGISTRATION=1`), and an Admin user management panel inside `SettingsModal`.

## Consequences

### Positive
- Zero new Python dependencies (`hashlib.scrypt`, `hmac`, `secrets` are in Python 3.12 stdlib).
- Native protection for `<video>`, `<img>` keyframe thumbnails (`Cache-Control: private`), SSE job streams, and REST/search endpoints without frontend URL token rewriting.
- Instant session revocation on logout, password change, or admin disable/reset.
- Smooth upgrade path for existing SQLite databases: pre-existing lectures are assigned to the bootstrap admin while new user uploads stay isolated to each user.

### Negative / Trade-offs
- Auth endpoints execute synchronous `scrypt` in FastAPI's worker threadpool (plain `def` handlers) rather than `async def` to avoid blocking the event loop.
- No email delivery / forgot-password flow in MVP (password resets are handled via Change Password or by an administrator).
- An in-memory rate limiter assumes a single uvicorn worker process (consistent with the current SQLite / single-worker architecture).
