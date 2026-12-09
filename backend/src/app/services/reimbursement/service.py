"""住宿费校验、草稿创建与报销记录查询。"""

from app.repositories.reimbursement import (
    DraftConflictError,
    DraftNotFoundError,
    ReimbursementStore,
    reimbursement_store,
)
from app.services.reimbursement.policy import check_lodging_expense
from datetime import date
from app.services.errors import ConflictError, InvalidInputError, NotFoundError

import asyncio
import logging

from app.services.reimbursement.policy_reference import find_lodging_policy_reference

logger = logging.getLogger(__name__)

class ReimbursementService:
    def __init__(self, store: ReimbursementStore):
        self.store = store

    async def create_draft(
        self,
        user_id: str,
        thread_id: str,
        city: str,
        nightly_amount_fen: list[int],
        stay_details: dict[str, str] | None = None,
    ) -> dict:
        """校验住宿费并保存报销草稿"""
        draft, status = await self._prepare_draft(city, nightly_amount_fen, stay_details)
        task_id = await self.store.create_draft(user_id, thread_id, draft, status=status)
        return {"task_id": task_id, "draft": draft}

    async def _prepare_draft(
        self, city: str, nightly_amount_fen: list[int], stay_details: dict[str, str] | None
    ) -> tuple[dict, str]:
        policy_check = check_lodging_expense(city, nightly_amount_fen)

        draft = {
            "city": city,
            "nightly_amount_fen": list(nightly_amount_fen),
            "nights": len(nightly_amount_fen),
            "amount_fen": policy_check["total_amount_fen"],
            "policy_check": policy_check,
        }

        # 如果提供了住宿日期和事由，则进一步校验日期并更新草稿
        if stay_details is not None:
            try:
                check_in = date.fromisoformat(stay_details["check_in_date"])
                check_out = date.fromisoformat(stay_details["check_out_date"])
            except ValueError as exc:
                raise ValueError("请提供有效的入住和退房日期，格式为 YYYY-MM-DD。") from exc

            nights = (check_out - check_in).days
            if nights <= 0 or nights != len(nightly_amount_fen):
                raise ValueError("请核对入住、退房日期与每晚费用明细，晚数需要一致。")

            draft.update(
                check_in_date=check_in.isoformat(),
                check_out_date=check_out.isoformat(),
                reason=stay_details["reason"],
            )

        status = "collecting_info"

        if stay_details is not None and draft["reason"].strip():
            # 规则给出金额上限，知识库提供可展示的原文。两项均通过才能等待用户确认。
            try:
                reference = await asyncio.to_thread(
                    find_lodging_policy_reference,
                    policy_check["rule_id"],
                    policy_check["daily_limit_fen"],
                )
            except Exception:
                logger.warning("读取住宿费制度出处失败",exc_info=True)
                reference = None
            draft["policy_reference"] = reference
            if reference is not None and policy_check["within_limit"]:
                status = "awaiting_confirmation"
            else:
                status = "needs_review"

        return draft, status

    async def revise_draft(self, user_id: str, task_id: str, expected_revision: int,
                           city: str, nightly_amount_fen: list[int], stay_details: dict[str, str]) -> dict:
        current = await self.get_by_task_id(user_id, task_id)
        if current["draft_revision"] != expected_revision or current["status"] not in (
            "collecting_info", "needs_review", "awaiting_confirmation"
        ):
            raise ConflictError("草稿版本或状态已变化，请重新读取。")
        try:
            draft, status = await self._prepare_draft(city, nightly_amount_fen, stay_details)
        except ValueError as exc:
            raise InvalidInputError(str(exc)) from exc
        if not await self.store.update_draft(user_id, task_id, draft, expected_revision, status=status):
            raise ConflictError("草稿版本或状态已变化，请重新读取。")
        return await self.get_by_task_id(user_id, task_id)

    async def cancel_draft(self, user_id: str, task_id: str, expected_revision: int) -> dict:
        changed = await self.store.cancel_draft(user_id, task_id, expected_revision)
        task = await self.get_by_task_id(user_id, task_id)
        if not changed and not (
            task["status"] == "cancelled" and task["draft_revision"] == expected_revision + 1
        ):
            raise ConflictError("草稿版本或状态已变化，请重新读取。")
        return task

    async def get_claim(self, user_id: str, claim_id: int) -> dict:
        claim = await self.store.get_claim(user_id, claim_id)
        if claim is None:
            raise NotFoundError("未找到这张报销单。")
        return claim

    async def list_recent(self, user_id: str) -> list[dict]:
        return await self.store.list_by_user(user_id)

    async def get_by_task_id(self, user_id: str, task_id: str) -> dict:
        result = await self.store.get_draft(user_id, task_id)
        if result is None:
            raise NotFoundError(f"未找到用户 {user_id} 的报销草稿 {task_id}")
        return result

    async def confirm_draft(
        self,
        user_id: str,
        task_id: str,
        expected_revision: int,
        idempotency_key: str,
    ) -> dict:
        try:
            reimbursement_id = await self.store.confirm_draft(
                user_id=user_id,
                task_id=task_id,
                expected_revision=expected_revision,
                idempotency_key=idempotency_key,
            )
        except DraftNotFoundError as exc:
            raise NotFoundError(str(exc)) from exc
        except DraftConflictError as exc:
            raise ConflictError(str(exc)) from exc

        return {
            "task_id": task_id,
            "status": "submitted",
            "reimbursement_id": reimbursement_id,
        }

reimbursement_service = ReimbursementService(reimbursement_store)
