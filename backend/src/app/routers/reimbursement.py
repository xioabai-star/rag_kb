"""报销操作的 HTTP 入口。任务编号来自路径，业务归属由登录身份确定。"""

from typing import Annotated
from fastapi import APIRouter, Depends, Path

from app.routers.security import get_current_user
from app.schemas.reimbursement import ConfirmReimbursementRequest, DraftVersion, ReviseReimbursementRequest
from app.services.reimbursement.service import reimbursement_service

router = APIRouter(prefix="/reimbursement", tags =["reimbursement"])

@router.get("/drafts/{task_id}")
async def get_reimbursement_drafts(
        task_id:str,
        user: dict = Depends(get_current_user)
) -> dict:
    return await reimbursement_service.get_by_task_id(
        user_id= user["sub"],
        task_id = task_id,
    )


@router.post("/drafts/{task_id}/confirm")
async def confirm_reimbursement_draft(
    task_id: str,
    request: ConfirmReimbursementRequest,
    user: dict = Depends(get_current_user),
) -> dict:
    return await reimbursement_service.confirm_draft(
        user_id=user["sub"],
        task_id=task_id,
        expected_revision=request.expected_revision,
        idempotency_key=str(request.idempotency_key),
    )


@router.put("/drafts/{task_id}")
async def revise_draft(task_id: str, request: ReviseReimbursementRequest, user: dict = Depends(get_current_user)) -> dict:
    return await reimbursement_service.revise_draft(
        user["sub"], task_id, request.expected_revision, request.city, request.nightly_amount_fen,
        {"check_in_date": request.check_in_date.isoformat(), "check_out_date": request.check_out_date.isoformat(), "reason": request.reason},
    )


@router.post("/drafts/{task_id}/cancel")
async def cancel_draft(task_id: str, request: DraftVersion, user: dict = Depends(get_current_user)) -> dict:
    return await reimbursement_service.cancel_draft(user["sub"], task_id, request.expected_revision)


@router.get("/claims/{claim_id}")
async def get_claim(claim_id: Annotated[int, Path(gt=0, le=9223372036854775807)], user: dict = Depends(get_current_user)) -> dict:
    return await reimbursement_service.get_claim(user["sub"], claim_id)
