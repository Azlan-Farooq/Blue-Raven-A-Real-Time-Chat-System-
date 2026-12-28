# BlueRaven — Pasha / Phase 2 (Days 6–10)

**Status: integration candidate, not v2.0 release.** Python independently implements the proposed Volume 02 contract. The ZIP contains only Pasha-owned files; no Go code. Read `docs/DEPLOYMENT.md` before running. The supplied Docker Compose is for local fixtures only.

## Quick start (Windows PowerShell, Docker Desktop Linux containers)

From `python-services`:

```powershell
docker compose config
docker compose up -d --build
docker compose ps
docker compose run --rm api python -m scripts.seed_demo
Invoke-RestMethod http://localhost:5000/health
Invoke-RestMethod http://localhost:5000/ready
$h = @{ Authorization = 'Bearer alice' }
Invoke-RestMethod 'http://localhost:5000/api/messages/42' -Headers $h
Invoke-RestMethod 'http://localhost:5000/api/search?roomId=42&q=Hello' -Headers $h
```

Swagger: `http://localhost:5000/docs`. Fake credentials: `alice` (room 42), `bob` (43), `room-admin` (42), `system-admin` (global permissions only), `inactive` (denied). These strings are not production tokens. Fake authorization state is process-local; mutating a user in one fake process cannot simulate cross-process revocation. The contract/integration tests use a shared fake instance within each test.

For opt-in demonstration, set preferences for `room-admin` **before** running the seed script. Seed creates unique canonical events per UTC day, idempotent within the day. Replies use `history_may_lag: true`. Offline pointers reference existing history; they are not message copies.

## Working boundaries

- API: FastAPI synchronous endpoints (threadpool), SQLAlchemy Core / PostgreSQL; no Go DB access.
- Consumer: independently polls Go leases and commits before ACK. No Redis dependency for ingestion.
- Worker: Celery + Redis with durable PostgreSQL fanout/job state, lease fencing and bounded retries.
- Database migrations: dedicated migrator; runtime has no DDL privileges and cannot approve webhooks.
- Real private Go transport: TLS/service credential, original bearer identity, typed responses. Requires approved Phase 1.2 interfaces.
- Test suite: `python -m pytest -q` (integration tests need explicit isolated DB/Redis URLs).

## Documents

`docs/API.md`, `docs/ARCHITECTURE.md`, `docs/INTEGRATION.md`, `docs/SECURITY.md`, `docs/DEPLOYMENT.md`, `docs/VERIFICATION.md`, `docs/DAILY-GIT.md`. Public and proposed private OpenAPI plus JSON schemas are in the sibling `contracts/v1` directory. Do not copy over an existing contract version without review.
