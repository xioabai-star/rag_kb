"""报销草稿创建工具入口。"""

from app.repositories.reimbursement import ReimbursementStore
from app.services.reimbursement.service import ReimbursementService


async def create_reimbursement_draft(
    store: ReimbursementStore,
    user_id: str,
    thread_id: str,
    city: str,
    nightly_amount_fen: list[int],
    stay_details: dict[str, str] | None = None,
) -> dict:
    return await ReimbursementService(store).create_draft(
        user_id=user_id,
        thread_id=thread_id,
        city=city,
        nightly_amount_fen=nightly_amount_fen,
        stay_details= stay_details,
    )
