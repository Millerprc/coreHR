# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS 基础资料归共享字典；招聘管理员的入口仅能维护招聘资料。"""
from typing import Literal, Union
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import model_validator
from sqlalchemy import select

from hris.core.errors import ApiError
from hris.modules.platform.configuration_schemas import DictionaryItemCreate, DictionaryItemUpdate, DictionaryItemListResponse, DictionaryItemResponse
from hris.modules.platform.configuration_service import ConfigurationService
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workflow.extended_api import AdminUser, DbSession
from hris.modules.workforce.organization_api import OrganizationAdmin

router = APIRouter(prefix="/api/v1/ats/dictionaries", tags=["ATS 招聘基础资料"])
Category = Literal["RECRUITMENT_TYPE", "RECRUITMENT_SOURCE", "RECRUITMENT_STAGE", "CAMPUS_BATCH"]


class ItemUpdate(DictionaryItemUpdate):
    is_active: bool | None = None

    @model_validator(mode="after")
    def check_status(self):
        if "is_active" in self.model_fields_set and self.is_active is None:
            raise ValueError("状态不能为空")
        return self


async def dictionary_id(db, category):
    value = await db.scalar(select(DataDictionary.id).where(DataDictionary.code == category, DataDictionary.is_active.is_(True)))
    if value is None:
        raise ApiError(status_code=404, code="ATS_DICTIONARY_MISSING", message="招聘字典未初始化或已禁用")
    return value


@router.get("/{category}/items", response_model=DictionaryItemListResponse)
async def list_items(category: Union[Category, Literal["WORK_LOCATION"]], db: DbSession, user: AdminUser):
    items = (await db.scalars(select(DataDictionaryItem).where(DataDictionaryItem.dictionary_id == await dictionary_id(db, category))
                             .order_by(DataDictionaryItem.sort_order, DataDictionaryItem.code))).all()
    return DictionaryItemListResponse(items=[DictionaryItemResponse.model_validate(item) for item in items], total=len(items))


@router.post("/{category}/items", response_model=DictionaryItemResponse, status_code=201)
async def create_item(category: Category, payload: DictionaryItemCreate, request: Request, db: DbSession, user: AdminUser):
    service = ConfigurationService(db, actor_id=user.id, trace_id=request.state.trace_id)
    return await service.create_item(await dictionary_id(db, category), payload)


@router.patch("/{category}/items/{item_id}", response_model=DictionaryItemResponse)
async def edit_item(category: Category, item_id: UUID, payload: ItemUpdate, request: Request, db: DbSession, user: AdminUser):
    service = ConfigurationService(db, actor_id=user.id, trace_id=request.state.trace_id)
    await service._lock_structure()
    item = await db.get(DataDictionaryItem, item_id)
    if item is None or item.dictionary_id != await dictionary_id(db, category):
        raise ApiError(status_code=404, code="ATS_ITEM_NOT_FOUND", message="该招聘分类中没有这条资料")
    changes = payload.model_dump(exclude_unset=True, exclude={"is_active"})
    if changes:
        item = await service.update_item(item_id, DictionaryItemUpdate(**changes))
    if payload.is_active is False:
        item = await service.deactivate_item(item_id, "招聘资料停用")
    elif payload.is_active is True:
        item = await service.activate_item(item_id)
    return item


# 两端共用工作地，维护归组织管理员；招聘权限只能读取其选项。
work_location_router = APIRouter(prefix="/api/v1/organization-work-locations", tags=["组织工作地"])


@work_location_router.get("", response_model=DictionaryItemListResponse)
async def work_location_list(db: DbSession, user: OrganizationAdmin):
    return await list_items("WORK_LOCATION", db, user)


@work_location_router.post("", response_model=DictionaryItemResponse, status_code=201)
async def work_location_create(payload: DictionaryItemCreate, request: Request, db: DbSession, user: OrganizationAdmin):
    return await create_item("WORK_LOCATION", payload, request, db, user)


@work_location_router.patch("/{item_id}", response_model=DictionaryItemResponse)
async def work_location_update(item_id: UUID, payload: ItemUpdate, request: Request, db: DbSession, user: OrganizationAdmin):
    return await edit_item("WORK_LOCATION", item_id, payload, request, db, user)
