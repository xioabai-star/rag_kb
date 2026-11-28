import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from app.bootstrap import get_auth_service, get_chat_service, get_session_service
from app.main import app
from app.repositories.session import SessionStore
from app.repositories.user import UserStore
from app.services.auth import AuthService
from app.services.chat import ChatService
from app.services.sessions import SessionService


class ConversationAgent:
    def __init__(self):
        self.messages = {}

    async def stream_events(self, thread_id, message, user_id):
        self.messages.setdefault(thread_id, []).extend(
            [
                {"role": "user", "content": message},
                {"role": "assistant", "content": "测试回答"},
            ]
        )
        yield {"event": "status", "data": {"type": "status", "status": "chitchat"}}
        yield {"event": "message", "data": {"type": "message", "content": "测试回答"}}
        yield {
            "event": "done",
            "data": {
                "type": "done",
                "content": "测试回答",
                "status": "chitchat",
                "references": [],
            },
        }

    async def get_messages(self, thread_id):
        return {"messages": self.messages.get(thread_id, [])}

    async def clear_messages(self, thread_id):
        self.messages.pop(thread_id, None)


class ApiContractsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = TemporaryDirectory()
        path = Path(self.directory.name) / "api.db"
        self.users = UserStore(path)
        self.sessions = SessionStore(path)
        await self.users.init()
        await self.sessions.init()
        self.agent = ConversationAgent()
        self.auth = AuthService(self.users)
        self.session_service = SessionService(self.sessions, self.agent)
        self.chat = ChatService(self.session_service, self.agent)
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_session_service] = lambda: self.session_service
        app.dependency_overrides[get_chat_service] = lambda: self.chat
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        await self.sessions.close()
        await self.users.close()
        self.directory.cleanup()

    async def login(self, username="alice"):
        registered = await self.client.post(
            "/api/v1/auth/register",
            json={"username": username, "password": "test-password"},
        )
        self.assertEqual(registered.status_code, 200)
        response = await self.client.post(
            "/api/v1/auth/login",
            data={"username": username, "password": "test-password"},
        )
        self.assertEqual(response.status_code, 200)
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def events(self, response):
        frames = []
        for frame in response.text.strip().split("\n\n"):
            fields = dict(line.split(": ", 1) for line in frame.splitlines())
            frames.append(
                {"event": fields["event"], "data": json.loads(fields["data"])}
            )
        return frames

    async def test_registration_login_and_identity(self):
        headers = await self.login()
        response = await self.client.get("/api/v1/auth/me", headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "alice")
        self.assertEqual(response.json()["role"], "employee")
        duplicate = await self.client.post(
            "/api/v1/auth/register", json={"username": "alice", "password": "another"}
        )
        self.assertEqual(duplicate.status_code, 400)
        wrong_password = await self.client.post(
            "/api/v1/auth/login", data={"username": "alice", "password": "wrong"}
        )
        self.assertEqual(wrong_password.status_code, 401)
        self.assertEqual(wrong_password.headers["www-authenticate"], "Bearer")
        self.assertEqual((await self.client.get("/api/v1/auth/me")).status_code, 401)
        invalid = await self.client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer invalid"}
        )
        self.assertEqual(invalid.status_code, 401)

    async def test_chat_stream_history_continuation_and_delete(self):
        headers = await self.login()
        response = await self.client.post(
            "/api/v1/chat/stream", headers=headers, json={"message": "你好"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            response.headers["content-type"].startswith("text/event-stream")
        )
        self.assertEqual(response.headers["x-accel-buffering"], "no")
        events = self.events(response)
        self.assertEqual(
            [event["event"] for event in events],
            ["session", "status", "message", "done"],
        )
        thread_id = events[0]["data"]["thread_id"]
        self.assertEqual(events[-1]["data"]["content"], "测试回答")
        continuation = await self.client.post(
            "/api/v1/chat/stream",
            headers=headers,
            json={"message": "谢谢", "thread_id": thread_id},
        )
        self.assertEqual(self.events(continuation)[0]["data"]["thread_id"], thread_id)
        history = await self.client.get(
            f"/api/v1/sessions/{thread_id}/messages", headers=headers
        )
        self.assertEqual(len(history.json()["messages"]), 4)
        sessions = await self.client.get("/api/v1/sessions", headers=headers)
        self.assertEqual(sessions.json()["sessions"][0]["thread_id"], thread_id)
        deleted = await self.client.delete(
            f"/api/v1/sessions/{thread_id}", headers=headers
        )
        self.assertEqual(deleted.json(), {"ok": True})
        self.assertEqual(
            (
                await self.client.get(
                    f"/api/v1/sessions/{thread_id}/messages", headers=headers
                )
            ).status_code,
            404,
        )
        self.assertEqual(await self.agent.get_messages(thread_id), {"messages": []})

    async def test_foreign_sessions_are_isolated(self):
        owner = await self.login("owner")
        outsider = await self.login("outsider")
        response = await self.client.post(
            "/api/v1/chat/stream", headers=owner, json={"message": "你好"}
        )
        thread_id = self.events(response)[0]["data"]["thread_id"]
        denied = await self.client.post(
            "/api/v1/chat/stream",
            headers=outsider,
            json={"message": "继续", "thread_id": thread_id},
        )
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(
            (
                await self.client.get(
                    f"/api/v1/sessions/{thread_id}/messages", headers=outsider
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (
                await self.client.delete(
                    f"/api/v1/sessions/{thread_id}", headers=outsider
                )
            ).status_code,
            403,
        )
        self.assertEqual(
            (await self.client.get("/api/v1/sessions", headers=outsider)).json(),
            {"sessions": []},
        )

    async def test_empty_message_is_rejected_before_creating_session(self):
        headers = await self.login()
        response = await self.client.post(
            "/api/v1/chat/stream", headers=headers, json={"message": "  "}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            (await self.client.get("/api/v1/sessions", headers=headers)).json(),
            {"sessions": []},
        )
