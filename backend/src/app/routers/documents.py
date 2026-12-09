"""文档上传、列表与删除的 HTTP 入口。"""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile

from app.routers.security import get_current_user
from app.bootstrap import get_document_service

router = APIRouter(
    prefix="/documents", tags=["documents"], dependencies=[Depends(get_current_user)]
)


@router.post("/upload")
async def upload_document(
    file: Annotated[UploadFile, File()], service=Depends(get_document_service)
) -> dict:
    record = await service.ingest(file.filename or "", await file.read())
    return asdict(record)


@router.get("")
async def list_documents(service=Depends(get_document_service)) -> dict:
    return {"documents": [asdict(record) for record in service.list_documents()]}


@router.delete("/{doc_id}")
async def delete_document(doc_id: str, service=Depends(get_document_service)) -> dict:
    await service.delete(doc_id)
    return {"ok": True}
