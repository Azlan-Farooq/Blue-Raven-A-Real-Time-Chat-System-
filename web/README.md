# Phase 3 — Blue Raven frontend and integration

Original midnight-blue, electric-blue desktop/mobile interface inspired by the submitted cloud reference. HTML5, CSS3 and vanilla JavaScript; no build tools, external fonts or frontend CDN dependencies.

## Instant classroom preview (no backend needed)

From the repository root:

```powershell
python -m http.server 3000 --bind 127.0.0.1 --directory web
```

Open http://127.0.0.1:3000 and click **Open demo workspace**. Demo data is clearly labeled and lives in memory; it resets after sign-out or refresh. Demo mode never sends backend requests. The separately delivered standalone HTML preview can also be opened directly in a browser. Do not use the static Python server for real login or sensitive information.

## Real local integration

1. Run the existing Go core on port 8080, following the root README and PostgreSQL setup. Use the Go version specified in the existing go.mod.
2. Run the Python API on port 5000, following python-services/docs/DEPLOYMENT.md. For actual Go JWT authorization and projected history, Phase 1.2 private Go endpoints and event outbox must first be implemented and approved by the Go owner. Configure the real Python adapter as documented; the default fake adapter only recognizes fixed fixture tokens and will reject Go JWTs.
3. In another PowerShell terminal, from the repository root:

```powershell
py -m venv .frontend-venv
.\.frontend-venv\Scripts\Activate.ps1
python -m pip install -r web/requirements.txt
python web/gateway.py
```

4. Open http://127.0.0.1:3000 and register/login. The gateway serves the static UI and proxies only public API routes to their respective services, including the Go WebSocket. Never expose this development gateway publicly; the production ingress must use HTTPS, trusted origins, secret management and explicit route rules.

Override local backend origins if necessary:
```powershell
python web/gateway.py --go http://127.0.0.1:8080 --python http://127.0.0.1:5000 --port 3000
```

### API mapping
| Screen | Go API | Python API |
|---|---|---|
| Sign-in / registration | POST /api/login, /api/register | — |
| Rooms and member management | GET/POST /api/rooms, PUT/DELETE /api/rooms/{id}, POST/DELETE members | — |
| Chat | /ws?room_id=...&token=... | GET /api/messages/{roomId} |
| Search and export | — | GET /api/search, /api/messages/{roomId}/export |
| Administration | — | GET /api/admin/stats, /api/admin/users, PATCH /api/admin/users/{id} |
| Preferences and notifications | — | GET/PUT /api/notifications/preferences, GET /api/notifications, POST /api/notifications/{id}/read |

### Decisions and limitations
- Bearer credentials are kept in memory, not localStorage, to follow the newer Python handoff security contract. Refresh requires sign-in. The existing Go WebSocket contract requires a query-string token; gateway access logging is disabled. Browser requests are same-origin.
- Existing Go/Python files and database schema are unchanged. The Go core in the supplied archive lacks the private authorization, admin, outbox and projection endpoints required by the Python HTTP adapter. Do not claim the combined backend works until the team completes the Phase 1.2 release gate.
- The Go API exposes room member counts, but no room-member listing, sender names, or presence API. Real UI shows known self name and other sender IDs; presence is explicitly unavailable, never guessed. Demo has labeled sample names and online/offline indicators.
- Go's numeric IDs must remain JavaScript-safe until the team agrees a string ID contract. UI discards unsafe message/room IDs. The backend remains the authority for authorization.
- Reconnect uses exponential backoff and fetches recent history, merging canonical message IDs; message history can lag because the Python projection is asynchronous. On history authorization failure, displayed cached history is cleared. No optimistic messages are displayed in real mode: messages appear after server echo.
- Admin tab is discoverable, but actual permission is enforced by backend HTTP 403. Active accounts and distinct senders are not online users.
- Demo mode is an isolated visual/interaction fixture, not evidence of backend integration.
- SVG symbols are original, inline line icons. The cloud art is the user's supplied reference.

### Manual release test checklist (after backend handoff)
1. Register two users, sign in, create a room, add second user's numeric ID.
2. Open a second browser profile and connect to the room. Send messages both directions; check persistence and latency against the milestone target with a stopwatch or DevTools.
3. Load older history, search, export, reconnect; verify deduplication and room switching.
4. Rename/delete rooms with administrator account; verify non-admin denial and membership removal.
5. Test notification preferences, unread pointers, mark-read; verify actual delivery using mock SMTP and worker logs.
6. Sign in as approved system admin, check analytics and user activation controls; verify regular user receives 403.
7. Test registration errors, expired JWT, backend outage, 429, reconnect; test Chrome, Edge and Firefox at desktop and phone widths.
8. After team review and actual release-gate pass, commit on feature/frontend, open PR, merge, and tag v3.0-complete. No Git tag or remote push has been created in this deliverable.
