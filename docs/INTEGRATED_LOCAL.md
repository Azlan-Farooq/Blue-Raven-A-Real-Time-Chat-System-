# BlueRaven: three-phase local integration candidate

Base: remote main commit `94ce2e76e6633ce8eea76f3939ba4b5a8119165b` (PR #1 merged).
The 119 tracked files were retrieved with the GitHub connector and their Git blob hashes matched.
This integration branch is a release candidate. Verify the real-stack CI before merging to main.

## What changed

- Retains Nouman's vanilla HTML/CSS/JS UI and same-origin HTTP/WebSocket gateway.
- Adds a separate Go service listener (8081, not published by Compose) with all nine Phase 2 internal endpoints. Requires independent service token; JWT signing secret remains in Go.
- Adds PostgreSQL transactional outbox, audience, account/session versions, and admin audit/idempotency. Live membership and account state govern authorization. No historical email notifications are permitted from migration backfill.
- Go canonical message sends, membership/room deletion and login now produce durable events; Python persists and acknowledges committed events using its existing Consumer.
- Public Go requests and WebSockets check active state/session version, and WS checks the original membership on sends, before deliveries and every five seconds. A token from before migration or deactivation cannot become valid on reactivation; users must log in again.
- Preserves the Phase 2 HTTP adapter, migrations, worker and API. Sets GO_ADAPTER=http in the integrated stack. Keeps fake mode available for isolated tests.
- Adds local Docker Compose, Go/web images, CI and a real-stack smoke test. Only the web gateway is published to host loopback.
- Small frontend hardening: 401 signs out; history permission denial disconnects and clears the active room's cached messages/search; socket disconnect rechecks history.

## Windows PowerShell: start the integrated branch
With Docker Desktop running, fetch the branch (keep your working tree clean):
```powershell
git fetch origin
git switch --track origin/fix/phase-integration
```
If already on that branch, use `git pull --ff-only` instead.
Start the isolated stack with a single command from the repo root:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-integrated.ps1
```
The script generates independent local secrets only when the ignored environment file does not exist, uses separate named volumes, and never removes existing data. Open http://127.0.0.1:3000 and register a new user. If the port is occupied, use `-WebPort 3001` on first run, or edit only WEB_PORT in the existing environment file. Stop without deleting data:
```powershell
docker compose --env-file .env.integration -p blueraven-integrated -f compose.integration.yaml down
```
For diagnostic logs use:
```powershell
docker compose --env-file .env.integration -p blueraven-integrated -f compose.integration.yaml logs --tail 100 go api consumer worker beat web
```
Never share secrets or run the smoke test on existing data. To run the disposable real-stack smoke test manually:
```powershell
py -m venv .frontend-venv
.\.frontend-venv\Scripts\python.exe -m pip install -r web/requirements.txt
.\.frontend-venv\Scripts\python.exe integration/smoke.py --confirm-disposable
```
Add `--base http://127.0.0.1:3001` if using a different port. CI performs these checks on a disposable stack.
For your own local admin account, register first, then promote only its known username inside the new Go database:
```powershell
docker compose --env-file .env.integration -p blueraven-integrated -f compose.integration.yaml exec go-db psql -U chat_user -d chat_system
```
Inside psql (replace the example username; never run against production):
```sql
SELECT id, username, is_active, system_admin FROM users;
UPDATE users SET system_admin=true WHERE username='your_username';
\q
```
Sign out and sign in again. Email verification is a separate administrative/product workflow.
Do not merge until real-stack CI passes and the team reviews the changes.

## Existing data migration (separate, not part of quickstart)

Do not point integrated Compose at the previous fake/seeded Python projection: fixture IDs collide with real Go IDs. The new project intentionally starts empty.
To retain existing Go data: back up both databases and verify restore, stop core writes and all Python consumers/worker/API, apply migration 002 exactly once to the existing Go DB, initialize a NEW unseeded Python projection, then start the real consumer to replay historical messages without historical notification audience. Preserve historical Python preference/audit data separately after identity reconciliation. Never blindly run the migration against an active deployment.
Snapshot endpoint is disabled by default; enable only in coordinated maintenance, and do not mix snapshot bootstrapping and replay without an agreed cutover. The endpoint recomputes a full manifest per page and is unsuitable for large online snapshots.

## Verification actually done during preparation

- All 119 files of the remote main snapshot matched Git blob hashes.
- Node syntax check and existing frontend demo tests passed (room/member CRUD, history pagination, search, settings, pointer, analytics).
- Existing aiohttp gateway test passed all 10 reported checks, including mock HTTP/WS, static allowlist and cross-origin denial.
- Python app/web/smoke script byte-compilation passed.
- Sample Go response shapes validated with the actual Phase 2 Pydantic contract models; snapshot Unicode/timestamp canonical JSON golden vector passed on Python's side.
- Compose YAML parsed and passed static topology checks; git diff whitespace check passed.
- Go compiler, Docker daemon/CLI, PostgreSQL server and Python application dependencies are unavailable in the preparation environment. Go build, migration execution, actual Celery operation, live stack smoke, snapshot interop and full Python suite are NOT verified here. CI and smoke are provided for those checks. A failure on your machine means the release gate remains open, not that integration is complete.

## Deliberate limitations / decisions

- This is a local development topology, not public production deployment. TLS, distributed rate limits for core login/WS, secret storage, DB least privilege, backup/restore, monitoring and load verification require separate work. The core Go DB uses a local bootstrap role. Existing Go username/email validation, presence/member directory and single-instance in-memory WebSocket hub are not redesigned.
- Session checks have a finite network/DB race window: an already-authorized in-flight response cannot be recalled. Existing public room operations still use request-time checks; no distributed revocation guarantee.
- Go outbox retains acknowledged rows and audience for eligibility; no automated retention/pruning policy is introduced. Monitor storage and coordinate retention with pointer lifetimes. Invalid/unrecognized events are quarantined by existing Python logic, not silently acknowledged.
- Real SMTP/webhooks are not exercised; Compose uses mock SMTP; unverified emails are suppressed. External delivery is at-least-once, not exactly-once.
- Browser uses numeric IDs and in-memory credentials; query-string WS JWT retained from the original contract; gateway access logs disabled. Production should replace query credentials with short-lived WS tickets or another reviewed mechanism. UI reconnect is history reconciliation, not a durable client-side queue; echo loss can leave an uncertain send.
- Snapshot is maintenance-only and expensive, not online CDC. Base64 internal paging cursors are scoped by independent route auth/membership checks, not cryptographic snapshot bookmarks; no public exposure.
- Existing Go source changes were necessary to build the Phase 1.2 bridge and revoke sessions. They are reviewable in the integration pull request; main should remain unchanged until release checks pass.
