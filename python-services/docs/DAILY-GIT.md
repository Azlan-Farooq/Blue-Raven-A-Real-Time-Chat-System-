# Sequential Git implementation: Pasha Days 6–10

These commands are for the user's existing repository, not this standalone package. Before starting, extract ZIP outside repo. Open repository root in PowerShell. Verify `git status --short` is empty; stop if not. Never discard another person's work. Record baseline and review collisions with any existing Python/contract files rather than blindly replacing them.

```powershell
git status --short
git switch main
git pull --ff-only origin main
git rev-parse HEAD
git branch --list feature/backend-python
# Choose exactly one:
git switch -c feature/backend-python  # if new
git switch feature/backend-python     # if existing; integrate updated main by review
```

Copy the final source directories from the archive into the repo after checking collisions. Read `BlueRaven-Phase2-Source-Guide.md` for all file contents, ordered by day. Daily staging templates are under ZIP `guide/stages`. Set `$Bundle` to extracted `BlueRaven-Phase2` directory. `git add` only explicit Pasha files. Stage main progressively for standalone Day 6 health route, Day 7 history, Day 8 admin, Day 9 notifications. Full tests and integration files staged last. Keep guide folder outside Git source repo.

## Day 6 — foundation

```powershell
Copy-Item "$Bundle\guide\stages\main-day6.py" python-services\app\main.py
# Stage scaffold + base SQL, dependencies, local environment, contract tests.
git add python-services/app/__init__.py python-services/app/main.py python-services/app/config.py python-services/app/dependencies.py python-services/app/core python-services/app/security python-services/app/db python-services/migrations python-services/alembic.ini python-services/scripts/init_db.sql python-services/pyproject.toml python-services/requirements.in python-services/requirements.txt python-services/requirements-dev.in python-services/requirements-dev.txt python-services/.env.example python-services/.gitignore python-services/tests/conftest.py python-services/tests/contract contracts/v1/authorization.schema.json
Copy-Item "$Bundle\guide\stages\python-ci-day6.yml" .github\workflows\python-ci.yml
git add .github/workflows/python-ci.yml
git diff --cached --stat
git commit -m 'Day 6: isolate Python database and enforce Go policy contracts'
```

Checks: contract tests, health, migration, role isolation. Full local Docker files are staged Day 10; they may already be present untracked for independent development. Stage CI foundation now, full CI Day 10. Day 6 main imports no feature routers.

## Day 7 — history/search/export

```powershell
Copy-Item "$Bundle\guide\stages\main-day7.py" python-services\app\main.py
git add python-services/app/main.py python-services/app/history
git diff --cached --stat
git commit -m 'Day 7: secure room history, scoped search and bounded export'
```

Confirm two rooms, identical timestamps, changed cursor/query, date filters, CSV-safe transformation. Automated cross-module fixture tests are staged Day 9/10.

## Day 8 — analytics/admin

```powershell
Copy-Item "$Bundle\guide\stages\main-day8.py" python-services\app\main.py
git add python-services/app/main.py python-services/app/analytics python-services/app/admin
git diff --cached --stat
git commit -m 'Day 8: event analytics and delegated system administration'
```

Confirm room-admin denied system stats and account updates; Go admin authority remains canonical. Rate limit code was initialized Day 6, now used by all endpoints.

## Day 9 — event consumption/notifications

```powershell
Copy-Item "$Bundle\python-services\app\main.py" python-services\app\main.py
git add python-services/app/main.py python-services/app/events python-services/app/notifications python-services/app/worker.py python-services/scripts/seed_demo.py python-services/scripts/retry_job.py python-services/tests/unit python-services/tests/security python-services/tests/integration contracts/v1/event.schema.json contracts/v1/internal-api.json
git diff --cached --stat
git commit -m 'Day 9: transactional event projection and durable notification dispatch'
```

Confirm lost ACK, idempotent replay, tombstones, opt-out, no sender notifications, worker restart, retry exhaustion, fresh eligibility; synthetic no external sending.

## Day 10 — verification and handoff

```powershell
Copy-Item "$Bundle\.github\workflows\python-ci.yml" .github\workflows\python-ci.yml
git add python-services/Dockerfile python-services/.dockerignore python-services/compose.yaml python-services/README.md python-services/docs contracts/v1/public-openapi.json .github/workflows/python-ci.yml
git diff --cached --stat
git diff --cached --name-only
git commit -m 'Day 10: document and verify Python integration candidate'
git status --short
git log --oneline -5
```

Inspect staged paths each day. If a directory overlaps teammate code, stage only the supplied individual files after resolving collisions. No `git add .`, force push, reset, or self-merge. Once user runs tests and review authorizes publishing, optionally push branch and open PR manually. This assistant has not done so. Only after staging integration gates pass, team PR merge and approved release tag: `git tag -a v2.0-backend-python <verified-merged-sha> -m 'Integrated Python backend'` and push tag explicitly. Do not tag mock-only candidate.
