# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

# Requirement: PEOPLE-RESUME-20261201 — 原始文件流上传，文件名不进入URL日志。
from datetime import datetime
from urllib.parse import quote, unquote
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import BaseModel, ConfigDict

from hris.core.errors import ApiError
from hris.modules.workforce.personnel_api import DbSession, SensitiveEditor, SensitiveRevealer, SensitiveViewer
from hris.modules.workforce.person_attachment_service import MAX_ATTACHMENT_BYTES, PersonAttachmentService, invalid_file, validate_metadata

router = APIRouter(prefix="/api/v1/workforce/persons", tags=["person-attachments"])


class AttachmentMetadata(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime


@router.post("/{person_id}/attachments", response_model=AttachmentMetadata, status_code=201)
async def upload_attachment(person_id: UUID, request: Request, db: DbSession, user: SensitiveEditor, x_filename: str = Header(..., max_length=3072)):
    try:
        filename = unquote(x_filename, errors="strict")
    except UnicodeDecodeError:
        raise invalid_file() from None
    content_type = request.headers.get("content-type", "")
    validate_metadata(filename, content_type)
    service = PersonAttachmentService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    await service.require_person(person_id)
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_ATTACHMENT_BYTES:
            raise ApiError(status_code=413, code="ATTACHMENT_TOO_LARGE", message="附件不能超过10MiB")
        content.extend(chunk)
    return await service.create(person_id, filename, content_type, bytes(content))


@router.get("/{person_id}/attachments", response_model=list[AttachmentMetadata])
async def list_attachments(person_id: UUID, request: Request, db: DbSession, user: SensitiveViewer):
    return await PersonAttachmentService(db, actor_id=user.id, trace_id=str(request.state.trace_id)).list(person_id)


@router.get("/{person_id}/attachments/{attachment_id}/download")
async def download_attachment(person_id: UUID, attachment_id: UUID, request: Request, db: DbSession, user: SensitiveRevealer, reason: str = Query(..., min_length=1, max_length=500)):
    if not reason.strip():
        raise ApiError(status_code=422, code="REASON_REQUIRED", message="下载附件需要填写原因")
    item, content = await PersonAttachmentService(db, actor_id=user.id, trace_id=str(request.state.trace_id)).download(person_id, attachment_id, reason.strip())
    return Response(content=content, media_type=item.content_type, headers={"Content-Disposition": f"attachment; filename=\"attachment\"; filename*=UTF-8''{quote(item.filename, safe='')}", "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
