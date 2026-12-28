# Verification report — 28 December 2026

Candidate source tested locally, not the remote repository or integrated Go system.

| Check | Outcome | Environment / qualification |
|---|---|---|
| Dependency resolution | PASS | Fresh Python 3.12 venv installed pinned runtime/dev lock; `pip check` clean |
| Ruff lint + formatting | PASS | All Python source/test files |
| Pytest | **38 passed, 0 skipped** | Fresh isolated PostgreSQL 16.2 and Redis 6.2 test processes, pinned environment; one Starlette testclient/httpx deprecation warning |
| Alembic | PASS | Fresh upgrade → downgrade to base on disposable DB → upgrade; PostgreSQL 16.2 |
| Database privileges | PASS | Runtime schema CREATE denied, webhook/config and Alembic ledger writes denied, runtime cannot connect to dummy core DB; test PG used trust auth for isolated local process so password enforcement not tested |
| HTTP Go adapter | PASS with mock transport | Separate service+user credentials, valid decision, malformed response fail closed, 401/403/404/503 and redirect rejection |
| History API | PASS | Room isolation, equal timestamps, cursor integrity and subject/filter binding, scoped PostgreSQL search, export, date boundaries, reauthorization after read |
| Event handling | PASS | Duplicate replay, lost ACK, tombstone, quarantine, snapshot manifest success/mismatch atomic rollback |
| Notifications | PASS | Preferences, ownership, opt-out, current eligibility, read idempotency, retry exhaustion, lease expiry recovery, mock email outcome |
| Rate limit | PASS | Real Redis rate count and 429 |
| Worker + Beat smoke | PASS | Actual Celery 5.7 prefork worker (2 child processes) and Beat; synthetic DB jobs drained and `mock_sent` persisted through Redis; no external SMTP or HTTP |
| Dependency audit | PASS at scan time | `pip-audit -r requirements.txt --disable-pip --no-deps` reported no known vulnerabilities; not a guarantee or full security audit |
| Docker / GH Actions | Not run | Docker daemon and GitHub remote unavailable/not used here; Compose/CI supplied for user-side verification |
| Integration / performance | Not run | Phase 1.2 Go, real SMTP/webhooks, browser, 20-client targets and shared TLS/egress/secret scans require staging |

No remote repository modifications, PRs, merges, pushes or release tags. No claim of zero defects. Source adapters use proposed contracts; exact interoperability remains to be agreed. No actual live user credentials or production chat data were used.

Known engineering tradeoffs: projection_as_of is max observed event time, not completeness watermark; fixed-window rate limiting allows boundary bursts and needs ingress cap; notifications list uses one live eligibility call per bounded candidate, so high latency upstream can be slow; fanout and snapshot rely on stable Go cursors; fake mutation state is process-local; single destination per user; external delivery may duplicate on crash; no universal spreadsheet-safe CSV; no cross-request snapshot guarantee; full retention/reconciliation policy not selected; Python/Linux pins not verified on Windows host; Docker images use mutable major tags. A production release needs exact image digests, approved lock refresh, independent review and measured load/recovery/secret scanning.

Actual output excerpt from locked venv:

```
38 passed, 1 warning
All checks passed!
Celery worker + Beat smoke: PASS, mock delivery persisted and fanout drained
No known vulnerabilities found
```
