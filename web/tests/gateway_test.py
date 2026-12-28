"""Offline contract smoke test, using mock upstreams instead of team services."""
import asyncio
import sys
from pathlib import Path

from aiohttp import ClientSession, web, WSMsgType

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gateway

async def start(app):
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    return runner, f"http://127.0.0.1:{port}"

async def main():
    go = web.Application()
    python = web.Application()
    async def go_route(r):
        assert r.headers["Authorization"] == "Bearer test-token"
        return web.json_response({"rooms":[]})
    async def py_route(r):
        assert r.headers["Authorization"] == "Bearer test-token"
        assert r.query["q"] == "hello"
        return web.json_response({"items":[]})
    async def ws_route(r):
        assert r.query["room_id"] == "42"
        assert r.query["token"] == "test-token"
        ws = web.WebSocketResponse()
        await ws.prepare(r)
        async for msg in ws:
            if msg.type == WSMsgType.TEXT:
                await ws.send_str(msg.data)
        return ws
    go.router.add_get("/api/rooms", go_route)
    go.router.add_get("/ws", ws_route)
    python.router.add_get("/api/search", py_route)
    go_runner, go_url = await start(go)
    py_runner, py_url = await start(python)
    app = web.Application()
    app["go"] = go_url
    app["python"] = py_url
    app.on_startup.append(gateway.on_start)
    app.on_cleanup.append(gateway.on_stop)
    app.router.add_get("/ws",gateway.websocket)
    app.router.add_route("*","/api/{path:.*}",gateway.proxy)
    app.router.add_get("/{path:.*}",gateway.static)
    runner, url = await start(app)
    try:
        async with ClientSession() as client:
            headers = {"Authorization":"Bearer test-token"}
            for path, status in [("/",200),("/app.js",200),("/styles.css",200),("/assets/blue-cloud.webp",200),("/gateway.py",404),("/internal/v1/ready",404),("/api/rooms",200),("/api/search?q=hello",200)]:
                async with client.get(url+path, headers=headers) as r:
                    assert r.status == status, (path,r.status)
                    print("PASS", path, status)
            async with client.get(url+"/api/rooms",headers={**headers,"Origin":"https://other.invalid"}) as r:
                assert r.status == 403
                print("PASS cross-origin rejection")
            async with client.ws_connect(url+"/ws?room_id=42&token=test-token",origin=url) as ws:
                await ws.send_str('{"content":"hello"}')
                assert (await ws.receive(timeout=3)).data == '{"content":"hello"}'
                print("PASS WebSocket round trip via mock Go")
    finally:
        await runner.cleanup()
        await go_runner.cleanup()
        await py_runner.cleanup()

if __name__ == "__main__":
    asyncio.run(main())
