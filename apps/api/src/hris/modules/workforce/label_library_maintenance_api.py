# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-DICT-MOVE-20261201: scoped personnel facade over the shared label dictionary."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from hris.core.errors import ApiError
from hris.modules.platform.configuration_schemas import (
    DictionaryCreate, DictionaryItemCreate, DictionaryItemDeactivate,
    DictionaryItemListResponse, DictionaryItemResponse, DictionaryItemUpdate,
    DictionaryListResponse, DictionaryResponse,
)
from hris.modules.platform.configuration_service import ConfigurationService
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workforce.extended_api import AdminUser, DbSession

router = APIRouter(prefix="/api/v1/workforce/label-library-maintenance", tags=["person-label-library"])
LABEL_CODE = "PERSON_LABEL_LIBRARY"


class LabelLibraryCreate(DictionaryCreate):
    code: Literal["PERSON_LABEL_LIBRARY"]


async def _require_dictionary(db: DbSession, dictionary_id: UUID) -> None:
    found = await db.scalar(select(DataDictionary.id).where(
        DataDictionary.id == dictionary_id, DataDictionary.code == LABEL_CODE,
    ))
    if found is None:
        raise ApiError(status_code=404, code="LABEL_LIBRARY_NOT_FOUND", message="员工标签库不存在")


async def _require_item(db: DbSession, item_id: UUID) -> None:
    found = await db.scalar(select(DataDictionaryItem.id).join(DataDictionary).where(
        DataDictionaryItem.id == item_id, DataDictionary.code == LABEL_CODE,
    ))
    if found is None:
        raise ApiError(status_code=404, code="LABEL_LIBRARY_ITEM_NOT_FOUND", message="员工标签库条目不存在")


@router.get("/dictionaries", response_model=DictionaryListResponse)
async def list_dictionaries(db: DbSession, user: AdminUser,
    limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0),
) -> DictionaryListResponse:
    # Reading an uninitialized library must never create configuration data.
    dictionary = await db.scalar(select(DataDictionary).where(DataDictionary.code == LABEL_CODE))
    items = [DictionaryResponse.model_validate(dictionary)] if dictionary and offset == 0 else []
    return DictionaryListResponse(items=items, total=int(dictionary is not None), limit=limit, offset=offset)


@router.post("/dictionaries", response_model=DictionaryResponse, status_code=201)
async def create_dictionary(payload: LabelLibraryCreate, db: DbSession, user: AdminUser, request: Request) -> DictionaryResponse:
    service = ConfigurationService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    result = await service.create_dictionary(payload)
    return DictionaryResponse.model_validate(result)


@router.get("/dictionaries/{dictionary_id}/items", response_model=DictionaryItemListResponse)
async def list_items(dictionary_id: UUID, db: DbSession, user: AdminUser, request: Request) -> DictionaryItemListResponse:
    await _require_dictionary(db, dictionary_id)
    service = ConfigurationService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    items = await service.list_items(dictionary_id)
    return DictionaryItemListResponse(items=[DictionaryItemResponse.model_validate(item) for item in items], total=len(items))


@router.post("/dictionaries/{dictionary_id}/items", response_model=DictionaryItemResponse, status_code=201)
async def create_item(dictionary_id: UUID, payload: DictionaryItemCreate, db: DbSession, user: AdminUser, request: Request) -> DictionaryItemResponse:
    service = ConfigurationService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    await service._lock_structure()
    await _require_dictionary(db, dictionary_id)
    # The shared service validates same-dictionary parents, levels and cycles.
    return DictionaryItemResponse.model_validate(await service.create_item(dictionary_id, payload))


@router.patch("/dictionary-items/{item_id}", response_model=DictionaryItemResponse)
async def update_item(item_id: UUID, payload: DictionaryItemUpdate, db: DbSession, user: AdminUser, request: Request) -> DictionaryItemResponse:
    service = ConfigurationService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    await service._lock_structure()
    await _require_item(db, item_id)
    return DictionaryItemResponse.model_validate(await service.update_item(item_id, payload))


@router.post("/dictionary-items/{item_id}/deactivate", response_model=DictionaryItemResponse)
async def deactivate_item(item_id: UUID, payload: DictionaryItemDeactivate, db: DbSession, user: AdminUser, request: Request) -> DictionaryItemResponse:
    service = ConfigurationService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    await service._lock_structure()
    await _require_item(db, item_id)
    return DictionaryItemResponse.model_validate(await service.deactivate_item(item_id, payload.reason))
