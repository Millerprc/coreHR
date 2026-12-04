# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-DICT-20261201: employee-type facade over the shared dictionary."""
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field, model_validator
from sqlalchemy import select

from hris.core.errors import ApiError
from hris.modules.platform.configuration_schemas import DictionaryCreate, DictionaryItemCreate, DictionaryItemUpdate, DictionaryItemListResponse, DictionaryItemResponse
from hris.modules.platform.configuration_service import ConfigurationService
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workforce.extended_api import AdminUser, DbSession

router = APIRouter(prefix="/api/v1/workforce/employee-types", tags=["employee-types"])


class EmployeeTypeCreate(DictionaryItemCreate):
    code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,49}$")

    @model_validator(mode="after")
    def flat_type(self):
        if self.parent_item_id is not None:
            raise ValueError("员工类型不设置上下级")
        return self


class EmployeeTypeUpdate(DictionaryItemUpdate):
    code: str | None = Field(default=None, pattern=r"^[A-Z0-9][A-Z0-9_-]{0,49}$")
    is_active: bool | None = None

    @model_validator(mode="after")
    def valid_state(self):
        if self.parent_item_id is not None or ("is_active" in self.model_fields_set and self.is_active is None):
            raise ValueError("员工类型不设置上下级，状态不能为空")
        return self


@router.get("", response_model=DictionaryItemListResponse)
async def list_types(db: DbSession, user: AdminUser) -> DictionaryItemListResponse:
    items = (await db.scalars(select(DataDictionaryItem).join(DataDictionary).where(DataDictionary.code == "EMPLOYEE_TYPE")
        .order_by(DataDictionaryItem.sort_order, DataDictionaryItem.code))).all()
    return DictionaryItemListResponse(items=[DictionaryItemResponse.model_validate(item) for item in items], total=len(items))


@router.post("", response_model=DictionaryItemResponse, status_code=201)
async def create_type(payload: EmployeeTypeCreate, db: DbSession, user: AdminUser, request: Request) -> DictionaryItemResponse:
    service = ConfigurationService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    await service._lock_structure()
    dictionary = await db.scalar(select(DataDictionary).where(DataDictionary.code == "EMPLOYEE_TYPE"))
    if dictionary is None:
        dictionary = await service.create_dictionary(DictionaryCreate(code="EMPLOYEE_TYPE", name="员工类型"))
    item = await service.create_item(dictionary.id, payload)
    return DictionaryItemResponse.model_validate(item)


@router.patch("/{item_id}", response_model=DictionaryItemResponse)
async def update_type(item_id: UUID, payload: EmployeeTypeUpdate, db: DbSession, user: AdminUser, request: Request) -> DictionaryItemResponse:
    service = ConfigurationService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    await service._lock_structure()
    item = await db.scalar(select(DataDictionaryItem).join(DataDictionary).where(DataDictionaryItem.id == item_id, DataDictionary.code == "EMPLOYEE_TYPE"))
    if item is None:
        raise ApiError(status_code=404, code="EMPLOYEE_TYPE_NOT_FOUND", message="员工类型不存在")
    changes = payload.model_dump(exclude_unset=True, exclude={"is_active"})
    if changes:
        item = await service.update_item(item.id, DictionaryItemUpdate(**changes))
    if payload.is_active is False:
        item = await service.deactivate_item(item.id, "员工类型停用")
    elif payload.is_active is True:
        item = await service.activate_item(item.id)
    return DictionaryItemResponse.model_validate(item)
