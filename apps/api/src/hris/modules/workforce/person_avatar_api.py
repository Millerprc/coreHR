# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-AVATAR-20261201: current photo is independent from sensitive attachments."""
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from hris.core.errors import ApiError
from hris.modules.platform.dependencies import require_permissions
from hris.modules.platform.models import UserAccount
from hris.modules.workforce.personnel_api import DbSession
from hris.modules.workforce.person_avatar_service import MAX_BYTES, MIME_FORMAT, PersonAvatarService, invalid_image

router = APIRouter(prefix="/api/v1/workforce/persons", tags=["person-avatar"])
Viewer = Annotated[UserAccount, Depends(require_permissions("PERSON_VIEW"))]
Editor = Annotated[UserAccount, Depends(require_permissions("PERSON_VIEW", "PERSON_EDIT_BASIC"))]
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


class AvatarVersion(BaseModel):
    version: UUID


@router.get("/{person_id}/avatar")
async def read_avatar(person_id: UUID, request: Request, db: DbSession, user: Viewer):
    content = await PersonAvatarService(db, actor_id=user.id, trace_id=str(request.state.trace_id)).read(person_id)
    return Response(content=content, status_code=204 if content is None else 200,
        media_type="image/png" if content is not None else None, headers=HEADERS)


@router.put("/{person_id}/avatar", response_model=AvatarVersion)
async def put_avatar(person_id: UUID, request: Request, db: DbSession, user: Editor):
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type not in MIME_FORMAT:
        raise invalid_image()
    service = PersonAvatarService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    await service.require_person(person_id)
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_BYTES:
            raise ApiError(status_code=413, code="AVATAR_TOO_LARGE", message="头像不能超过2MiB")
        content.extend(chunk)
    return AvatarVersion(version=await service.save(person_id, bytes(content), content_type))
