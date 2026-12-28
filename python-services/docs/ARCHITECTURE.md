# Architecture and traceability

The revised Volume 02 supersedes original shared database and optional cache decisions. Volume 01 defines core boundaries. Pasha's scope is a modular monolith, separate ingestion loop and independent Celery worker/Beat, not many tiny HTTP services.

```mermaid
flowchart LR
  Browser --> Ingress
  Ingress --> Go
  Ingress --> PythonAPI
  PythonAPI -->|live policy| Go
  Go --> CoreDB[(Core DB)]
  Consumer -->|lease/ack| Go
  Consumer --> PythonDB[(Python DB)]
  PythonAPI --> PythonDB
  PythonAPI -->|rate limits| Redis
  Beat --> Redis
  Redis --> Worker
  Worker --> PythonDB
  Worker -->|recipient/eligibility| Go
  Worker -->|generic alerts| SMTP
  Worker -->|signed metadata| Webhooks
```

| Source requirement | Implementation |
|---|---|
| Volume 02 pp. 2–4 / Day 6 | app/config, db/session, security contracts/adapters, core, migrations, tests/contract, CI |
| pp. 5–7 / Day 7 | history/router/service/repository/exporter, GIN and keyset index, signed cursor |
| p. 8 / Day 8 | analytics, admin, rate_limiter, user.login projection |
| pp. 9–10 / Day 9 | events/projector, consumer, notifications/dispatcher, worker, pointers, SMTP, webhook, push stub |
| pp. 11–13 / Day 10 | snapshot bootstrap, contract files, test suite, Docker/CI, documentation, release gates |

## Transaction boundaries

1. Go commits canonical write and outbox atomically (Azlan responsibility).
2. Python receives a lease. One local transaction per event: insert unique event inbox, validate identical replay digest, project canonical message (immutable ID), enqueue durable fanout. Room deletes use same per-room advisory lock as message and fanout processing, delete message and notification rows, insert tombstone. The local foreign keys link inbox/attempts only.
3. Commit then ACK only successfully processed event IDs. Unknown versions or contradictory event IDs are quarantined by sanitized ID and never ACKed. An expired ACK may replay. Quarantine must be reconciled by operator; no silent dropping.
4. Fanout stores recipient-page cursor and jobs together. A recipient selection failure retries with bounded delay; sender omitted. Pointer exists independently of external opt-ins. External jobs created only for opted-in channels, with fresh eligibility and preferences checked at delivery. Live room authorization governs reads; no stale account/membership projection is trusted.
5. Beat schedules bounded scans; Redis tasks contain only job UUIDs. Atomic job claim and unique lease token fence finalization. Retry after expiring 90-second lease; worker hard limit 30 seconds, bounded attempts (5) with backoff+jitter. Process crash after external send but before commit remains uncertain; SMTP duplicate possible. Webhook stable ID enables downstream deduplication. A `claimed_delivery_uncertain_until_finalized` audit row records starts; outcome row records final state. Deleted-room cleanup removes job attempts (retention decision pending team review).

## Data model

- `message_read`: canonical immutable message PK, room/time index, generated GIN vector.
- `room_tombstone`: deleted room identifiers, never reuse IDs.
- `event_inbox`: stable UUID + digest, no entire event body.
- `activity_event`: successful logins, unique source event.
- `notification_pref`: per user, default off.
- `fanout`: event PK, recipient cursor and durable state.
- `notification_job`: UUID PK, unique event/recipient/channel; pointer/read or external delivery.
- `notification_attempt`: sanitized outcome records.
- `webhook_config`: one approved destination per user, runtime SELECT-only.
- `quarantine`, `projection_state`: operational metadata. No core cross-database FKs or core credentials.

Decisions: raw bound SQLAlchemy Core instead of ORM entities for projection query-heavy service; migration owns schema; no duplicative ORM models. Separate consumer avoids Redis outage stalling history ingestion. Initial schema created in Day 6. Use no Pandas, no APScheduler, no caching of positive authorization. Future schema changes use additive Alembic revisions. Database and event retention/rebuild policies require team agreement before production.
