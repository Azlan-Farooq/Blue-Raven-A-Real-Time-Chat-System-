# Python API v1 — Nouman handoff

Base URL local `http://localhost:5000`; shared deployments use a single HTTPS origin routed by the team ingress. All protected requests use `Authorization: Bearer <Go-issued session credential>`; no actor IDs or roles accepted from frontend. Do not put credentials in URL, localStorage, logs or screenshots. Go owns browser session/CSRF migration; this release supports bearer REST only. Keep bearer in memory for controlled clients.

| Method | Path | Inputs | Output / authorization |
|---|---|---|---|
| GET | `/health` | none | liveness, not dependency check |
| GET | `/ready` | none | 200 when DB/schema, Redis and private Go readiness succeed; 503 otherwise |
| GET | `/api/messages/{roomId}` | `limit=50` (1–100), cursor, from, to | page; live room.history.read |
| GET | `/api/search` | `roomId`, `q` 1–200 chars, history filters | page; live room.search |
| GET | `/api/messages/{roomId}/export` | format=json/csv, from, to | attachment 5,000 rows/5 MiB; room.export |
| GET | `/api/admin/stats` | from,to | aggregate volume, login events, current active registered users, job status counts |
| GET | `/api/admin/rooms/{roomId}/stats` | from,to | global admin only; room volume, distinct senders |
| GET | `/api/admin/users` | limit, cursor | safe user fields, active_count, next_cursor; system.users.read |
| PATCH | `/api/admin/users/{id}` | body `{ "active": false }`, required Idempotency-Key (16–128 URL-safe chars) | Go-owned update; system.users.update |
| GET | `/api/notifications/preferences` | none | self-only booleans default false |
| PUT | `/api/notifications/preferences` | both booleans, no unknown fields | self update; 409 if enabling unapproved webhook |
| GET | `/api/notifications` | limit=50 (max 100), cursor | own eligible pointers; no chat body |
| POST | `/api/notifications/{id}/read` | UUID pointer ID | `{ "read": true }`, idempotent; owner and eligibility |

Go IDs positive signed int64. JS clients must avoid precision loss above Number.MAX_SAFE_INTEGER; coordinate ID string serialization before any such IDs are used. Timestamps RFC 3339 with timezone, returned UTC. Date interval `[from,to)`. Search/export/stats default last 90 days; max 90 days. History may be open-ended. Use `2026-12-28T00:00:00Z` rather than date-only. Search uses PostgreSQL `simple` websearch_to_tsquery (keywords, quoted phrases, OR, negation alongside indexable positive terms); punctuation-only and negative-only rejected. Not substring/fuzzy search. Cursor is signed, expires after 15 minutes, binds user/room/action/filter and captures resolved default bounds. Cursor does not freeze a multi-request snapshot; deduplicate message IDs and refresh on reconnect.

Example request and response (illustrative IDs):

```http
GET /api/messages/42?limit=2 HTTP/1.1
Authorization: Bearer alice
```

```json
{"items":[{"id":701,"room_id":42,"sender_id":1,"content":"Hello","timestamp":"2026-12-26T10:00:00Z"}],"next_cursor":null,"projection_as_of":"2026-12-26T10:00:02Z","history_may_lag":true}
```

`projection_as_of` = greatest observed source event timestamp (or snapshot's latest message timestamp). It is not a proof of contiguous coverage or a measured lag watermark. `null` before projection. Next page: send same query filters, add cursor. For pointers, revoked candidates may produce an empty page with non-null cursor; continue until null. Do not expose notification information from raw event details.

```json
{"email_enabled":true,"webhook_enabled":false}
```

Stats count projected canonical messages, ignore removed-room projections, label distinct senders as activity (NOT online presence), count successful logins only since event instrumentation. `notification_states`, `fanout_failed`, `quarantined_events` are current operational counts, not date-window metrics; never show to non-system-admin. Weekly bins start Monday UTC. Missing weeks/days omitted. Current registered active count comes from Go (explicit independent admin permission).

## Errors

```json
{"error":{"code":"room_unavailable","message":"Room or resource is unavailable","request_id":"example-uuid"}}
```

401 invalid/expired credential, 403 global permission denied, 404 missing/private room or pointer, 409 changed authorization/conflict, 422 malformed input/cursor/window/oversized export, 429 throttled (`Retry-After` seconds), 503 dependency outage, 500 sanitized unexpected failure. `X-Request-ID`, `Cache-Control: no-store` always on app responses. Go admin mutations are idempotent with the same key for retries; changing payload requires new key. Reusing a key with another target or payload is conflict. No browser code may call `/internal/*`.

OpenAPI generated in `../../contracts/v1/public-openapi.json` and live Swagger. The normalized error response schema is also declared in OpenAPI. Swagger supports the bearer authorization control.
