import logging
from uuid import uuid4
import json
import aiosqlite
import asyncio

import hashlib

from app import config
from app.infrastructure.database import connect_database

logger = logging.getLogger(__name__)

# 报销单业务表（独立于会话/用户表，模拟"企业业务系统数据"，供 Agent 工具查询）
_CREATE_SQL = """
    CREATE TABLE IF NOT EXISTS reimbursements (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id      TEXT NOT NULL,          -- 归属人（= users.user_id，与数据隔离同一思路）
        expense_type TEXT NOT NULL,          -- 费用类型：差旅 / 办公用品 / 业务招待 ...
        amount       REAL NOT NULL,          -- 报销金额（元）
        status       TEXT NOT NULL,          -- 状态机：审批中 / 财务审核中 / 已打款 / 被驳回
        submitted_at TEXT NOT NULL           -- 提交时间（yyyy-mm-dd HH:MM:SS）
    )
"""

# task_id 标识一张草稿，thread_id 将这张草稿关联回创建它的对话。
_CREATE_TASKS_SQL = """
    CREATE TABLE IF NOT EXISTS reimbursement_tasks (
        task_id          TEXT PRIMARY KEY NOT NULL,
        user_id          TEXT NOT NULL,
        thread_id        TEXT NOT NULL,
        status           TEXT NOT NULL DEFAULT 'collecting_info'
            CHECK (status IN (
                'collecting_info', 'needs_review', 'awaiting_confirmation',
                'submitted', 'cancelled', 'failed'
            )),

        draft_json       TEXT NOT NULL DEFAULT '{}',
        draft_revision   INTEGER NOT NULL DEFAULT 1 CHECK (draft_revision > 0),
        reimbursement_id INTEGER UNIQUE
    )
"""

# 每张草稿最多一份成功回执；同一用户的确认键可以用来查回这份回执。
_CREATE_SUBMISSIONS_SQL = """
    CREATE TABLE IF NOT EXISTS reimbursement_submissions(
        task_id          TEXT PRIMARY KEY NOT NULL,
        user_id          TEXT NOT NULL,
        idempotency_key  TEXT NOT NULL,
        draft_revision   INTEGER NOT NULL CHECK (draft_revision >= 1),
        draft_digest    TEXT NOT NULL,
        reimbursement_id INTEGER NOT NULL UNIQUE,
        UNIQUE (user_id, idempotency_key)
    )
"""

class DraftNotFoundError(LookupError):
    """当前用户找不到这张草稿"""

class DraftConflictError(ValueError):
    """确认请求与已保存的草稿或提交记录冲突"""


class ReimbursementStore:
    def __init__(self,db_path):
        self.db_path = db_path
        self.conn: aiosqlite.Connection | None = None
        self._write_lock = asyncio.Lock()

    async def init(self) -> None:
        self.conn = await connect_database(
            self.db_path,
            (_CREATE_SQL, _CREATE_TASKS_SQL, _CREATE_SUBMISSIONS_SQL),
        )
        logger.info("reimbursements 表就绪：%s", self.db_path)

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()

    async def create_draft(
            self,
            user_id: str,
            thread_id: str,
            draft: dict,
            *,
            status: str = 'collecting_info',
    ) -> str:
        """保存报销草稿并返回任务ID"""
        task_id = uuid4().hex
        draft_json = json.dumps(draft, ensure_ascii= False)
        async with self._write_lock:
            try:
                await self.conn.execute(
                    """
                    INSERT INTO reimbursement_tasks(
                        task_id,
                        user_id,
                        thread_id,
                        draft_json,
                        status
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (task_id, user_id, thread_id, draft_json, status),
                )
                await self.conn.commit()
            except(Exception, asyncio.CancelledError):
                await self.conn.rollback()
                raise
        return task_id


    async def get_draft(self,user_id: str, task_id: str) -> dict | None:
        """读取指定用户的报销草稿"""
        async with self._write_lock:
            return await self._read_draft(user_id, task_id)

    async def _read_draft(self, user_id: str, task_id: str) -> dict | None:
        async with self.conn.execute(
            """
            SELECT t.thread_id, t.status, t.draft_json, t.draft_revision,
                   t.reimbursement_id, r.status, r.submitted_at
            FROM reimbursement_tasks AS t
            LEFT JOIN reimbursements AS r
                ON r.id = t.reimbursement_id AND r.user_id = t.user_id
            WHERE t.task_id = ? AND t.user_id = ?
            """,
                (task_id, user_id)
        ) as cursor:
            row = await cursor.fetchone()

            if row is None:
                return None

            thread_id, status, draft_json, draft_revision, reimbursement_id, approval_status, submitted_at = row
            return {
                "task_id":task_id,
                "thread_id":thread_id,
                "status":status,
                "draft":json.loads(draft_json),
                "draft_revision":draft_revision,
                "reimbursement_id":reimbursement_id,
                **({"approval_status": approval_status, "submitted_at": submitted_at} if approval_status else {}),
            }

    async def get_submission_by_key(
        self,
        user_id: str,
        idempotency_key: str,
    ) -> dict | None:
        """按用户和幂等键查找已成功的提交。"""
        async with self.conn.execute(
            """
            SELECT task_id, draft_revision, draft_digest, reimbursement_id
            FROM reimbursement_submissions
            WHERE user_id = ? AND idempotency_key = ?
            """,
            (user_id, idempotency_key),
        ) as cursor:
            row = await cursor.fetchone()

        if row is None:
            return None

        task_id, draft_revision, draft_digest, reimbursement_id = row
        return {
            "task_id": task_id,
            "draft_revision": draft_revision,
            "draft_digest": draft_digest,
            "reimbursement_id": reimbursement_id,
        }

    async def confirm_draft(
        self,
        user_id: str,
        task_id: str,
        expected_revision: int,
        idempotency_key: str,
    ) -> int:
        """确认指定版本的草稿，返回正式报销单号。"""
        async with self._write_lock:
            try:
                # 在查回执前取得 SQLite 写锁，使其他连接的确认请求也按顺序判断。
                await self.conn.execute("BEGIN IMMEDIATE")

                # 上次提交可能已经成功，只是客户端没有收到响应。同一任务和版本返回原单号。
                previous = await self.get_submission_by_key(user_id, idempotency_key)
                if previous is not None:
                    if (
                        previous["task_id"] != task_id
                        or previous["draft_revision"] != expected_revision
                    ):
                        raise DraftConflictError("这个确认键已用于其他草稿或版本。")

                    await self.conn.commit()
                    return previous["reimbursement_id"]

                task = await self._read_draft(user_id, task_id)
                if task is None:
                    raise DraftNotFoundError("未找到这张报销草稿。")
                if task["draft_revision"] != expected_revision:
                    raise DraftConflictError("草稿已更新，请重新核对后确认。")

                if task["status"] == "submitted":
                    reimbursement_id = task["reimbursement_id"]
                elif task["status"] == "awaiting_confirmation":
                    draft = task["draft"]
                    content = json.dumps(
                        draft, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                    )
                    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()

                    reimbursement_id = await self._write_confirmed_draft(
                        user_id=user_id,
                        task_id=task_id,
                        expected_revision=expected_revision,
                        idempotency_key=idempotency_key,
                        amount_fen=draft["amount_fen"],
                        draft_digest=digest,
                    )
                else:
                    raise DraftConflictError("这张草稿当前不能提交，请先核对草稿状态。")

                await self.conn.commit()
                return reimbursement_id

            except (Exception, asyncio.CancelledError):
                await self.conn.rollback()
                raise



    async def _write_confirmed_draft(
        self,
        user_id: str,
        task_id: str,
        expected_revision: int,
        idempotency_key: str,
        amount_fen: int,
        draft_digest: str,
    ) -> int:
        """三次写入共用 confirm_draft 的事务，由调用方统一提交或回滚。"""
        # 草稿按整数分计算，正式单据的 amount 列沿用元。
        async with self.conn.execute(
            """
            INSERT INTO reimbursements (
                user_id, expense_type, amount, status, submitted_at
            )
            VALUES (?, '差旅', ?, '审批中', datetime('now', 'localtime'))
            """,
            (user_id, amount_fen / 100),
        ) as cursor:
            reimbursement_id = cursor.lastrowid

        async with self.conn.execute(
            """
            UPDATE reimbursement_tasks
            SET status = 'submitted', reimbursement_id = ?
            WHERE task_id = ? AND user_id = ? AND draft_revision = ?
              AND status = 'awaiting_confirmation'
              AND reimbursement_id IS NULL
            """,
            (reimbursement_id, task_id, user_id, expected_revision),
        ) as cursor:
            if cursor.rowcount != 1:
                raise DraftConflictError("草稿版本或状态已变化，请重新查看草稿。")

        await self.conn.execute(
            """
            INSERT INTO reimbursement_submissions (
                task_id, user_id, idempotency_key,
                draft_revision, draft_digest, reimbursement_id
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                task_id, user_id, idempotency_key,
                expected_revision, draft_digest, reimbursement_id,
            ),
        )

        return reimbursement_id

    async def update_draft(
            self,
            user_id: str,
            task_id: str,
            draft: dict,
            expected_revision: int,
            *,
            status: str = "collecting_info",
    ) -> bool:
        """按用户和预期版本更新报销草稿"""
        return await self._change_open_draft(
            user_id, task_id, expected_revision, status, json.dumps(draft, ensure_ascii=False)
        )

    async def cancel_draft(self, user_id: str, task_id: str, expected_revision: int) -> bool:
        return await self._change_open_draft(user_id, task_id, expected_revision, "cancelled", None)

    async def _change_open_draft(
        self, user_id: str, task_id: str, expected_revision: int, status: str, draft_json: str | None
    ) -> bool:
        async with self._write_lock:
            try:
                async with self.conn.execute(
                    """
                    UPDATE reimbursement_tasks
                    SET draft_json = COALESCE(?, draft_json), status = ?, draft_revision = draft_revision + 1
                    WHERE task_id = ? AND user_id = ? AND draft_revision = ?
                      AND status IN ('collecting_info', 'needs_review', 'awaiting_confirmation')
                      AND reimbursement_id IS NULL
                    """,
                    (draft_json, status, task_id, user_id, expected_revision)
                ) as cursor:
                    updated = cursor.rowcount == 1

                    await self.conn.commit()
            except(Exception, asyncio.CancelledError):
                    await self.conn.rollback()
                    raise
        return updated

    async def list_thread_tasks(self, user_id: str, thread_id: str) -> list[str]:
        async with self._write_lock:
            rows = await self.conn.execute_fetchall(
                "SELECT task_id FROM reimbursement_tasks WHERE user_id = ? AND thread_id = ? ORDER BY rowid",
                (user_id, thread_id),
            )
        return [row[0] for row in rows]

    async def get_claim(self, user_id: str, claim_id: int) -> dict | None:
        async with self._write_lock:
            rows = await self.conn.execute_fetchall(
                """SELECT expense_type, amount, status, submitted_at FROM reimbursements
                   WHERE id = ? AND user_id = ?""", (claim_id, user_id)
            )
        if not rows:
            return None
        expense_type, amount, status, submitted_at = rows[0]
        return {"reimbursement_id": claim_id, "expense_type": expense_type, "amount": amount,
                "approval_status": status, "submitted_at": submitted_at}

    async def list_by_user(self, user_id: str, limit: int = 5) -> list[dict]:
        """查某某用户最近的报销单（工具节点用；倒序取最近的limit条。"""
        async with self._write_lock:
            rows = await self.conn.execute_fetchall(
                "SELECT id, expense_type, amount, status, submitted_at"
                " FROM reimbursements WHERE user_id = ?"
                " ORDER BY submitted_at DESC LIMIT ?",
                (user_id, limit),
            )
        # 翻译：元组 → 带名字的字典
        result = []
        for row in rows:
            result.append({
                "id": row[0],
                "expense_type": row[1],
                "amount": row[2],
                "status": row[3],
                "submitted_at": row[4],
            })
        return result

reimbursement_store = ReimbursementStore(config.CHAT_DB_PATH)

__all__ = ["reimbursement_store"]
