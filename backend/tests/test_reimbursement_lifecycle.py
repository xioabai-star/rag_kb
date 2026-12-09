import asyncio
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.repositories.reimbursement import ReimbursementStore
from app.repositories.session import SessionStore
from app.routers import reimbursement
from app.routers.errors import register_error_handlers
from app.routers.security import get_current_user
from app.services.reimbursement.service import ReimbursementService
from app.services.sessions import SessionService


class ReimbursementLifecycleTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "business.db"
        self.store = ReimbursementStore(self.db)
        await self.store.init()
        async def close_current_store():
            await self.store.close()
        self.addAsyncCleanup(close_current_store)
        self.service = ReimbursementService(self.store)
        self.user = "owner"
        app = FastAPI()
        app.include_router(reimbursement.router)
        register_error_handlers(app)
        app.dependency_overrides[get_current_user] = lambda: {"sub": self.user}
        self.enterContext(patch.object(reimbursement, "reimbursement_service", self.service))
        self.reference = self.enterContext(patch(
            "app.services.reimbursement.service.find_lodging_policy_reference",
            return_value={"index": 1, "filename": "差旅报销细则.pdf"},
        ))
        self.http = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.http.aclose)
        self.details = {"check_in_date": "2026-11-27", "check_out_date": "2026-11-29", "reason": "调试设备"}
        created = await self.service.create_draft(self.user, "conversation", "上海", [49000, 49000], self.details)
        self.task_id = created["task_id"]
        self.url = f"/reimbursement/drafts/{self.task_id}"

    async def edit(self, revision, amounts, **changes):
        return await self.http.put(self.url, json={
            "expected_revision": revision, "city": "上海", "nightly_amount_fen": amounts,
            **self.details, **changes,
        })

    async def confirm(self, revision, key=None):
        return await self.http.post(self.url + "/confirm", json={
            "expected_revision": revision, "idempotency_key": key or str(uuid4()),
        })

    async def test_edit_rechecks_rules_and_reopen_recovers_receipt(self):
        self.assertEqual((await self.edit(1, [48000])).status_code, 400)
        self.assertEqual((await self.edit(1, [51000, 49000])).json()["status"], "needs_review")
        self.assertEqual((await self.confirm(2)).status_code, 409)
        self.reference.return_value = None
        self.assertEqual((await self.edit(2, [48000, 48000])).json()["status"], "needs_review")
        self.reference.return_value = {"index": 1, "filename": "差旅报销细则.pdf"}
        task = (await self.edit(3, [48000, 48000])).json()
        self.assertEqual((task["draft"]["amount_fen"], task["draft_revision"], task["status"]),
                         (96000, 4, "awaiting_confirmation"))
        self.assertEqual((await self.confirm(1)).status_code, 409)
        key = str(uuid4())
        receipt = (await self.confirm(4, key)).json()
        await self.store.close()
        self.store = ReimbursementStore(self.db)
        await self.store.init()
        self.service.store = self.store
        self.assertEqual((await self.confirm(4, key)).json(), receipt)
        claim_url = f"/reimbursement/claims/{receipt['reimbursement_id']}"
        claim = (await self.http.get(claim_url)).json()
        self.assertEqual((claim["amount"], claim["approval_status"]), (960, "审批中"))
        self.assertEqual(claim["submitted_at"], (await self.http.get(self.url)).json()["submitted_at"])
        self.assertEqual((await self.edit(4, [100, 100])).status_code, 409)
        self.user = "other"
        for path in (self.url, claim_url):
            self.assertEqual((await self.http.get(path)).status_code, 404)

    async def test_cancel_blocks_submissions_and_preserves_ownership(self):
        async def cancel(revision):
            return await self.http.post(self.url + "/cancel", json={"expected_revision": revision})
        self.user = "other"
        self.assertEqual((await cancel(1)).status_code, 404)
        self.assertEqual((await self.edit(1, [49000, 49000])).status_code, 404)
        self.user = "owner"
        self.assertEqual((await cancel(2)).status_code, 409)
        first = (await cancel(1)).json()
        self.assertEqual((first["status"], first["draft_revision"]), ("cancelled", 2))
        self.assertEqual((await cancel(1)).json(), first)
        self.assertEqual((await self.confirm(2)).status_code, 409)
        self.assertEqual((await self.edit(2, [48000, 48000])).status_code, 409)

    async def test_confirm_cancel_race_has_one_terminal_state(self):
        submit, cancel = await asyncio.gather(self.confirm(1), self.http.post(
            self.url + "/cancel", json={"expected_revision": 1}))
        self.assertEqual(sorted([submit.status_code, cancel.status_code]), [200, 409])
        task = (await self.http.get(self.url)).json()
        count = 1 if task["status"] == "submitted" else 0
        for table in ("reimbursements", "reimbursement_submissions"):
            self.assertEqual(await self.store.conn.execute_fetchall(f"SELECT count(*) FROM {table}"), [(count,)])

    async def test_history_recovers_missing_task_link(self):
        sessions = SessionStore(self.db)
        await sessions.init()
        self.addAsyncCleanup(sessions.close)
        await sessions.create("conversation", "owner", "报销")
        agent = AsyncMock()
        agent.get_messages.return_value = {"messages": []}
        history = SessionService(sessions, agent, self.store)
        recovered = await history.get_messages("conversation", "owner")
        self.assertEqual([m["reimbursement_task_id"] for m in recovered["messages"]], [self.task_id])
        again = await history.get_messages("conversation", "owner")
        self.assertEqual(len(again["messages"]), 1)

    async def assert_single_submission(self):
        for table in ("reimbursements", "reimbursement_submissions"):
            self.assertEqual(await self.store.conn.execute_fetchall(f"SELECT count(*) FROM {table}"), [(1,)])

    async def reopen(self):
        await self.store.close()
        self.store = ReimbursementStore(self.db)
        await self.store.init()
        self.service.store = self.store

    async def test_missing_policy_evidence_blocks_confirmation(self):
        self.reference.return_value = None
        task = (await self.edit(1, [49000, 49000])).json()
        self.assertEqual(task["status"], "needs_review")
        self.assertEqual((await self.confirm(task["draft_revision"])).status_code, 409)

    async def test_confirm_writes_formal_claim(self):
        receipt = (await self.confirm(1)).json()
        claim = (await self.http.get(f"/reimbursement/claims/{receipt['reimbursement_id']}")).json()
        self.assertEqual((claim["amount"], claim["approval_status"]), (980, "审批中"))
        await self.assert_single_submission()

    async def test_expired_revision(self):
        self.assertEqual((await self.edit(1, [48000, 48000])).status_code, 200)
        self.assertEqual((await self.confirm(1)).status_code, 409)
        self.assertEqual(await self.store.list_by_user(self.user), [])

    async def test_foreign_confirmation(self):
        self.user = "another"
        self.assertEqual((await self.confirm(1)).status_code, 404)
        self.assertEqual((await self.http.get(self.url)).status_code, 404)

    async def test_sequential_retry(self):
        key = str(uuid4())
        first = await self.confirm(1, key)
        self.assertEqual(first.status_code, 200)
        self.assertEqual((await self.confirm(1, key)).json(), first.json())
        await self.assert_single_submission()

    async def test_concurrent_confirmations(self):
        key = str(uuid4())
        peer = ReimbursementStore(self.db)
        await peer.init()
        self.addAsyncCleanup(peer.close)
        first, second = await asyncio.gather(self.confirm(1, key),
            peer.confirm_draft(self.user, self.task_id, 1, key))
        self.assertEqual(first.json()["reimbursement_id"], second)
        await self.assert_single_submission()

    async def test_key_bound_to_request(self):
        key = str(uuid4())
        self.assertEqual((await self.confirm(1, key)).status_code, 200)
        self.assertEqual((await self.confirm(2, key)).status_code, 409)
        await self.assert_single_submission()

    async def test_lost_receipt_after_commit(self):
        key = str(uuid4())
        await self.store.confirm_draft(self.user, self.task_id, 1, key)
        await self.reopen()
        retry = (await self.confirm(1, key)).json()
        task = (await self.http.get(self.url)).json()
        self.assertEqual((task["status"], task["reimbursement_id"]), ("submitted", retry["reimbursement_id"]))
        await self.assert_single_submission()

    async def test_pending_after_reopen(self):
        await self.reopen()
        self.assertEqual((await self.http.get(self.url)).json()["status"], "awaiting_confirmation")
        self.assertEqual((await self.confirm(1)).status_code, 200)

    async def test_cancel_then_confirm(self):
        self.assertEqual((await self.http.post(self.url + "/cancel", json={"expected_revision": 1})).status_code, 200)
        self.assertEqual((await self.confirm(2)).status_code, 409)
        self.assertEqual(await self.store.list_by_user(self.user), [])
