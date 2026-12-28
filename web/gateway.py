"""Loopback-only development gateway. The two backend phases remain unchanged."""
import argparse
import asyncio
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import ClientSession, ClientTimeout, WSMsgType, web

ROOT = Path(__file__).resolve().parent
PUBLIC_FILES = {"": "index.html", "index.html": "index.html", "styles.css": "styles.css",
                "app.js": "app.js", "assets/blue-cloud.webp": "assets/blue-cloud.webp"}

def origin(value):
    u = urlsplit(value)
    if u.scheme not in {"http", "https"} or not u.hostname or u.username or u.password or u.path not in {"", "/"} or u.query or u.fragment:
        raise argparse.ArgumentTypeError("Use an HTTP(S) origin without a path or credentials")
    return value.rstrip("/")

async def on_start(app):
    app["client"] = ClientSession(timeout=ClientTimeout(total=30))

async def on_stop(app):
    await app["client"].close()

def allowed(request):
    # Stop cross-origin browser requests; no CORS exposure or credential logging.
    supplied = request.headers.get("Origin")
    return supplied is None or supplied == f"{request.scheme}://{request.host}"

async def static(request):
    path = request.match_info.get("path", "")
    if path not in PUBLIC_FILES:
        raise web.HTTPNotFound()
    response = web.FileResponse(ROOT / PUBLIC_FILES[path])
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' ws: wss:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

def backend(request):
    path = request.path
    python = (path == "/api/search" or path.startswith(("/api/messages/", "/api/admin/"))
              or path == "/api/notifications" or path.startswith("/api/notifications/"))
    go = path in {"/api/register", "/api/login", "/api/profile", "/api/rooms"} or path.startswith("/api/rooms/")
    if not python and not go:
        raise web.HTTPNotFound()
    return request.app["python"] if python else request.app["go"]

async def proxy(request):
    if not allowed(request):
        raise web.HTTPForbidden()
    upstream = backend(request) + request.rel_url.path_qs
    headers = {k: request.headers[k] for k in ("Authorization", "Content-Type", "Idempotency-Key") if k in request.headers}
    try:
        async with request.app["client"].request(request.method, upstream, headers=headers, data=await request.read(), allow_redirects=False) as r:
            output = {k: r.headers[k] for k in ("Content-Type", "Content-Disposition", "Retry-After", "X-Request-ID") if k in r.headers}
            output["Cache-Control"] = "no-store"
            return web.Response(status=r.status, body=await r.read(), headers=output)
    except Exception:
        # Avoid leaking URL/token or upstream diagnostics.
        return web.json_response({"error": {"message": "Backend service unavailable."}}, status=503)

async def websocket(request):
    if not allowed(request):
        raise web.HTTPForbidden()
    # Host/Origin match the Go upstream; gateway has already validated browser origin.
    target = request.app["go"] + request.rel_url.path_qs
    try:
        upstream = await request.app["client"].ws_connect(target, origin=request.app["go"], max_msg_size=65536)
    except Exception:
        raise web.HTTPServiceUnavailable()
    downstream = web.WebSocketResponse(max_msg_size=65536)
    try:
        await downstream.prepare(request)
        async def forward(source, destination):
            async for msg in source:
                if msg.type == WSMsgType.TEXT:
                    await destination.send_str(msg.data)
                elif msg.type == WSMsgType.BINARY:
                    await destination.send_bytes(msg.data)
                else:
                    break
        tasks = [asyncio.create_task(forward(downstream, upstream)), asyncio.create_task(forward(upstream, downstream))]
        _, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        await upstream.close()
        await downstream.close()
    return downstream

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--bind", choices=("127.0.0.1", "0.0.0.0"), default="127.0.0.1")
    parser.add_argument("--go", type=origin, default="http://127.0.0.1:8080")
    parser.add_argument("--python", type=origin, default="http://127.0.0.1:5000")
    args = parser.parse_args()
    app = web.Application(client_max_size=32768)
    app["go"], app["python"] = args.go, args.python
    app.on_startup.append(on_start)
    app.on_cleanup.append(on_stop)
    app.router.add_get("/ws", websocket)
    app.router.add_route("*", "/api/{path:.*}", proxy)
    app.router.add_get("/{path:.*}", static)
    web.run_app(app, host=args.bind, port=args.port, access_log=None)

if __name__ == "__main__":
    main()
