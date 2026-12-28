"""Real end-to-end release check. Run only against a disposable integrated stack."""
import argparse
import asyncio
import subprocess
from uuid import uuid4
from urllib.parse import urlencode

from aiohttp import ClientSession, ClientTimeout, WSMsgType


async def run(base, compose):
    suffix = uuid4().hex[:10]
    password = uuid4().hex
    async with ClientSession(timeout=ClientTimeout(total=12)) as client:
        async def request(method, path, token=None, status=200, body=None, headers=None, raw=False):
            h = dict(headers or {})
            if token:
                h["Authorization"] = f"Bearer {token}"
            async with client.request(method, base + path, json=body, headers=h) as response:
                assert response.status == status, (method, path, response.status, status)
                return await response.read() if raw else await response.json()

        async def register(name):
            body = {"username": name, "email": name + "@example.invalid", "password": password}
            u = (await request("POST", "/api/register", body=body, status=201))["user"]
            return u["id"], body

        async def login(body):
            return (await request("POST", "/api/login", body=body))["token"]

        async def until(check, label, timeout=45):
            end = asyncio.get_running_loop().time() + timeout
            while asyncio.get_running_loop().time() < end:
                if await check():
                    print("PASS", label)
                    return
                await asyncio.sleep(1)
            raise AssertionError(label + " timed out")

        admin_id, admin_body = await register("qaadmin" + suffix)
        member_id, member_body = await register("qamember" + suffix)
        outsider_id, outsider_body = await register("qaother" + suffix)
        assert len({admin_id, member_id, outsider_id}) == 3
        # One privileged bootstrap operation, only for the test admin in this disposable DB.
        # The integer comes from a successful registration, not user input.
        subprocess.run(compose + ["exec", "-T", "go-db", "psql", "-v", "ON_ERROR_STOP=1",
                                  "-U", "chat_user", "-d", "chat_system", "-c",
                                  f"UPDATE users SET system_admin=true WHERE id={int(admin_id)}"],
                       check=True, capture_output=True)
        admin, member, other = await login(admin_body), await login(member_body), await login(outsider_body)
        room = (await request("POST", "/api/rooms", admin, 201,
                              {"name": "Integration " + suffix, "description": "Disposable smoke"}))["room"]["id"]
        await request("GET", f"/api/messages/{room}", other, 404)
        await request("GET", "/api/admin/users", member, 403)
        await request("GET", "/internal/v1/ready", status=404, raw=True)
        await request("POST", f"/api/rooms/{room}/members", admin, 201, {"user_id": member_id})
        print("PASS real registration/login, private API isolation and role denial")

        async def socket(token):
            return await client.ws_connect(base + "/ws?" + urlencode({"room_id": room, "token": token}),
                                           origin=base, heartbeat=10)
        marker = "integration-" + suffix
        async with await socket(admin) as a, await socket(member) as b:
            await a.send_json({"content": marker})
            for ws in (a, b):
                received = await ws.receive(timeout=12)
                assert received.type == WSMsgType.TEXT
                assert received.json()["content"] == marker
                message_id = received.json()["id"]
            print("PASS two clients receive persisted Go message")

            async def projected():
                data = await request("GET", f"/api/messages/{room}", member)
                return any(m["id"] == message_id and m["content"] == marker for m in data["items"])

            await until(projected, "durable projection into Python history")
            result = await request("GET", f"/api/search?roomId={room}&q={marker}", member)
            assert any(x["id"] == message_id for x in result["items"])
            csv = await request("GET", f"/api/messages/{room}/export?format=csv", member, raw=True)
            assert marker.encode() in csv
            await request("GET", f"/api/messages/{room}/export", other, 404)
            stats = await request("GET", "/api/admin/stats", admin)
            assert stats["message_count"] >= 1
            assert stats["active_registered_users"] >= 3
            print("PASS search, export, admin statistics")

            async def notification():
                page = await request("GET", "/api/notifications", member)
                return next((p for p in page["items"] if p["message_id"] == message_id), None)
            await until(notification, "Celery-generated offline pointer")
            item = await notification()
            await request("POST", f"/api/notifications/{item['id']}/read", member)
            assert (await notification())["read"]

            await request("DELETE", f"/api/rooms/{room}/members/{member_id}", admin)
            await request("GET", f"/api/messages/{room}", member, 404)
            assert not await notification()
            closed = await b.receive(timeout=15)
            assert closed.type in (WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.CLOSING, WSMsgType.ERROR)
            print("PASS membership removal revokes socket, history and pointer")

        key = uuid4().hex
        path = f"/api/admin/users/{member_id}"
        await request("PATCH", path, admin, body={"active": False}, headers={"Idempotency-Key": key})
        await request("PATCH", path, admin, body={"active": False}, headers={"Idempotency-Key": key})
        await request("PATCH", path, admin, status=409, body={"active": True}, headers={"Idempotency-Key": key})
        await request("GET", "/api/rooms", member, status=401, raw=True)
        await request("POST", "/api/login", body=member_body, status=401)
        await request("PATCH", path, admin, body={"active": True}, headers={"Idempotency-Key": uuid4().hex})
        await request("GET", "/api/rooms", member, status=401, raw=True)
        fresh = await login(member_body)
        await request("GET", "/api/rooms", fresh)
        print("PASS idempotency, deactivation and permanent old-token revocation")
        await request("DELETE", f"/api/rooms/{room}", admin)
        await request("GET", f"/api/messages/{room}", admin, 404)
        print("PASS room deletion denial")
        print("REAL END-TO-END SMOKE PASSED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:3000")
    parser.add_argument("--project", default="blueraven-integrated")
    parser.add_argument("--env-file", default=".env.integration")
    parser.add_argument("--confirm-disposable", action="store_true", required=True)
    args = parser.parse_args()
    asyncio.run(run(args.base.rstrip("/"), ["docker", "compose", "--env-file", args.env_file,
                                          "-p", args.project, "-f", "compose.integration.yaml"]))
