"""住宿费校验、草稿创建与报销记录查询。"""

from app.repositories.reimbursement import ReimbursementStore, reimbursement_store
from app.services.reimbursement.policy import check_lodging_expense


class ReimbursementService:
    def __init__(self, store: ReimbursementStore):
        self.store = store

    async def create_draft(
        self,
        user_id: str,
        thread_id: str,
        city: str,
        nightly_amount_fen: list[int],
    ) -> dict:
        """校验住宿费并保存报销草稿"""
        policy_check = check_lodging_expense(city, nightly_amount_fen)

        draft = {
            "city": city,
            "nightly_amount_fen": list(nightly_amount_fen),
            "nights": len(nightly_amount_fen),
            "amount_fen": policy_check["total_amount_fen"],
            "policy_check": policy_check,
        }

        task_id = await self.store.create_draft(user_id, thread_id, draft)

        return {
            "task_id": task_id,
            "draft": draft,
        }

    async def list_recent(self, user_id: str) -> list[dict]:
        return await self.store.list_by_user(user_id)


reimbursement_service = ReimbursementService(reimbursement_store)
