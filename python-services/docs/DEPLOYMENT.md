# Windows PowerShell setup and deployment

## Option A: Docker (recommended)

Install Docker Desktop with Linux containers, Git and VS Code. Use Python 3.12 if running host tooling. Extract ZIP **outside** existing repository first. Review files. Copy only `python-services/` into your branch (do not overwrite if already exists; compare), add `contracts/v1/` with teammate review plus `.github/workflows/python-ci.yml`. No Go sources supplied or edited.

```powershell
Set-Location C:\path\to\BlueRaven\python-services
docker compose config --quiet
docker compose up -d --build
docker compose ps
Invoke-RestMethod http://localhost:5000/ready
# Optional: turn on mock email for demo recipient before seeding
$ra = @{Authorization='Bearer room-admin'}
Invoke-RestMethod http://localhost:5000/api/notifications/preferences -Method Put -Headers $ra -ContentType 'application/json' -Body '{"email_enabled":true,"webhook_enabled":false}'
docker compose run --rm api python -m scripts.seed_demo
Start-Sleep -Seconds 10
Invoke-RestMethod http://localhost:5000/api/notifications -Headers $ra
Invoke-RestMethod http://localhost:5000/api/admin/stats -Headers @{Authorization='Bearer system-admin'}
docker compose logs --tail 30 worker beat consumer
```

Postgres 16, Redis 7, API loopback published at 5000, DB/Redis at 5433/6380 only local. Compose automatically runs migration before runtime. `docker compose down` preserves volumes; `docker compose down -v` **destroys** local database and broker state. Never use against real data. Local Compose deliberately does not run Go; hard-coding an unknown Go build target would risk breaking Azlan's repo. In shared topology Go stays at 8080 private and Python 5000 private, use reviewed ingress sample and configure real adapter. Root team Compose remains untouched. Production requires reviewed networking, secret provisioning, TLS and scoped credentials; do not deploy this local Compose unchanged.

## Option B: source + host venv (with Docker DB)

```powershell
docker compose up -d postgres redis
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env # only if no existing configuration
python -m alembic upgrade head
python -m scripts.seed_demo
python -m uvicorn app.main:app --host 127.0.0.1 --port 5000 --no-access-log
```

Use separate consoles with same `.env` and activated venv for consumer `python -m app.events.consumer`. Celery worker/Beat use Linux containers (Windows prefork not supported; don't promise production Windows workers). On local synthetic stack run via Docker instead. Dependency pins tested Python 3.12 Linux; Windows-only transitive dependencies resolve automatically, Windows host install not tested. Use Docker for reproducible platform. No `pip install -U` without reviewing lock and audit.

## Tests (disposable DB!)

```powershell
# Run only on an intentionally disposable instance. Tests erase Python projection/preferences rows.
docker compose down -v
docker compose up -d --wait postgres redis
docker compose run --rm migrate
$env:BR_TEST_DATABASE_URL = 'postgresql+psycopg://br_runtime:local-runtime@127.0.0.1:5433/br_python'
$env:BR_TEST_REDIS_URL = 'redis://127.0.0.1:6380/0'
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
python -m pip_audit -r requirements.txt --disable-pip --no-deps
```

Run no tests against shared or production DB. Remove environment variables after test. Unit/contract/security tests run without DB; integration skips if URLs absent. CI uses fresh disposable volumes and tests downgrade/upgrade.

## Operations

`/health` is liveness; `/ready` requires Go private readiness, DB migration and Redis. For shared deployment configure health checks and alert on projection/source lag, quarantine, failed jobs/fanout, disk/outbox backlog. Backup Python-owned prefs and delivery state; canonical messages remain Go-owned. Use `pg_dump` and documented restore practice with verified credentials. Keep migrations single runner, explicit transaction and separate role; never run `downgrade base` on real data. Use database network grants and Docker ingress/firewall. Approved webhook destination provisioning is trusted migrator/operator SQL, not public API: insert `webhook_config(destination_id,owner_id,url,secret_ref,active)` using bound parameters, require security review; configure `WEBHOOK_HOSTS` and `WEBHOOK_SECRETS` via injected secrets (not git). Worker mock fixture accepts only configured synthetic sink host; no external HTTP. Real delivery requires live eligibility + verified address, controlled egress and valid signing key.
