# Phase 1.2 dependency receipt — proposed, not verified

Azlan provides private `/internal/v1` operations described in `../../contracts/v1/internal-api.json`. Pasha provides client, fake, contract tests. Confirm exact header `X-Service-Token` (distinct from forwarded user Authorization), response shape, scopes, status codes, TLS and credential rotation. Additional explicit proposed `GET /internal/v1/ready` is needed for non-mutating dependency readiness. `active_count` on user listing, verified_address on eligibility, bounded `next_cursor` for recipient/snapshot pages, and snapshot digest algorithm require agreement. No Go files were modified.

| Operation | Requirement |
|---|---|
| authorize | current session and explicit action; room deny 404, global deny 403; subject_id, role, authz_version, valid_until UTC, reason_code |
| admin users/list/update | safe fields only; Go checks global admin again, idempotency, immutable audit, target, last admin, revoke sessions |
| recipients | page <=100, stable opaque cursor, no unbounded fanout per call; sender excluded in Python |
| eligibility | event/room/recipient IDs, check active membership, event audience and verified address; no text |
| lease/ack | bounded batch, expiry, replay unacked subset; event ID stable; ack after commit |
| snapshot | maintenance-only sorted by increasing message ID, epoch/count/checksum stable on every page; max 100 |
| ready | service-authenticated health of private control plane, no effects or details |

Use `GO_ADAPTER=http`, `GO_INTERNAL_BASE_URL=https://private-go-origin`, `GO_SERVICE_TOKEN` scoped and provisioned. `GO_CA_FILE` optional path to private CA. Never expose internal endpoints to ingress. No shared JWT signing secrets. Current Python supports controlled bearer token requests only; cookie authentication and CSRF must be explicitly designed with Go/Nouman before browser production deployment.

## Bootstrap and cutover

1. Team verifies backup and Phase 1.2 outbox/authorization. Stop consumer/worker/Beat and API exposure; pause core writes. Establish snapshot epoch with Go; drain/mark pre-epoch outbox as historical. Never use sequence order as commit order.
2. Initialize empty Python DB/migrations. On maintenance network `python -m app.events.bootstrap --confirm-maintenance`. Snapshot manifest hash SHA-256 of concatenated UTF-8 NDJSON rows (each row keys sorted lexically, compact separators, ensure_ascii=false, LF, Pydantic MessageData serialization incl. RFC3339 UTC timestamps and stable encoding; agree golden vectors). Rows sorted by unique ascending message ID. No notifications on import. Entire import transaction rolls back on count/digest/epoch mismatch. It is deliberately maintenance-only, not online CDC.
3. Verify counts/canonical sample, record epoch, start consumer then worker, resume core writes, enable API at ingress after negative tests. Monitor outbox backlog, retention, disk and projection freshness. Snapshot source must exclude deleted rooms. Keep tombstones forever or until formally proven replay cannot resurrect IDs.
4. Failure: disable Python exposure; Go remains canonical. Restore/rebuild Python-only projection from verified snapshot and replay. Never modify core rows. Preserve prefs and audit via backup/reconciliation before rebuilding.

## Nouman reconnect protocol

Fetch newest history, attach WebSocket (Go's agreed protocol), reconcile overlapping canonical IDs. On reconnect fetch latest pages, deduplicate by canonical ID, do not use a stale paging cursor as a live event checkpoint. For a private room revoke, clear displayed cached room data on 404/401. On 409 refresh state; 503 retry with backoff; 429 honor Retry-After. Render chat body as text, not HTML. Do not treat offline pointers as message copies. Display distinct_senders as activeness rather than online presence. Use same origin routing; keep Go `/api/login`, `/api/register`, `/api/rooms/*`, `/ws` unchanged.

## Release gate (must be completed outside this ZIP)

Exercise Go login → room/member → WS send → event lease → Python history/search → admin metrics → worker mock alert; deactivation and removal must deny both REST and sockets; verify two rooms and all roles. Run live restart/replay, migration/backup/restore, role checks, audit and 20-client workload: proposed p95 Go chat latency <=500ms and projection freshness <=5s under agreed load. Record sample and resource use. Neither this candidate nor a synthetic success establishes the gate. Review PRs; tag only the integrated merged commit.
