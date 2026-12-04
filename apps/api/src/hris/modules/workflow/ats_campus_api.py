# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""管理端校招批次；字典身份与扩展资料在同一事务内维护。"""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, model_validator

from hris.core.errors import ApiError
from hris.core.licensing.guard import ensure_write_allowed
from hris.modules.platform.configuration_schemas import DictionaryItemCreate
from hris.modules.platform.configuration_service import ConfigurationService
from hris.modules.platform.models import DataDictionaryItem
from hris.modules.workflow.ats_campus import CampusWindow, batch_rows, business_day, describe
from hris.modules.workflow.ats_dictionary_api import dictionary_id
from hris.modules.workflow.extended_api import AdminUser, DbSession

router = APIRouter(prefix="/api/v1/ats/campus-batches", tags=["ATS 校招批次"])


class WindowWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    season: Literal["spring", "autumn", "demo"]
    valid_from: date
    valid_to: date
    is_active: bool = True

    @model_validator(mode="after")
    def check_dates(self):
        if self.valid_from > self.valid_to:
            raise ValueError("批次结束日期不得早于开始日期")
        return self


class WindowCreate(WindowWrite):
    code: str = Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,49}$")
    season: Literal["spring", "autumn"]


class WindowUpdate(WindowWrite):
    expected_etag: str = Field(pattern=r"^[a-f0-9]{64}$")


@router.get("")
async def list_batches(db: DbSession, user: AdminUser):
    rows = await db.execute(batch_rows(DataDictionaryItem, CampusWindow)
                            .order_by(DataDictionaryItem.sort_order, DataDictionaryItem.code))
    today = business_day()
    return {"items": [describe(item, window, today) for item, window in rows]}


async def write_batch(code, payload, request, db, user, *, creating):
    await ensure_write_allowed("lifecycle", session=db)
    config = ConfigurationService(db, actor_id=user.id, trace_id=request.state.trace_id)
    await config._lock_structure()
    row = (await db.execute(batch_rows(DataDictionaryItem, CampusWindow)
                            .where(DataDictionaryItem.code == code).execution_options(populate_existing=True))).one_or_none()
    if creating and row:
        raise ApiError(status_code=409, code="ATS_BATCH_EXISTS", message="校招批次编号已存在")
    if not creating and not row:
        raise ApiError(status_code=404, code="ATS_BATCH_NOT_FOUND", message="校招批次不存在")
    item, window = row if row else (None, None)
    today = business_day()
    before = describe(item, window, today) if item else {}
    if not creating and payload.expected_etag != before["etag"]:
        raise ApiError(status_code=409, code="ATS_BATCH_CONFLICT", message="校招批次已被其他人修改，请刷新并重新确认后保存")
    if payload.season == "demo" and not (window and window.season == "demo"):
        raise ApiError(status_code=422, code="ATS_BATCH_DEMO_RESERVED", message="请选择春招或秋招；演示类型仅保留给原演示批次")
    if item is None:
        item = await config.create_item(await dictionary_id(db, "CAMPUS_BATCH"),
                                        DictionaryItemCreate(code=code, name=payload.name), campus_window=True)
    item.name, item.is_active = payload.name, payload.is_active
    if window is None:
        window = CampusWindow(item_id=item.id)
        db.add(window)
    window.season, window.valid_from, window.valid_to = payload.season, payload.valid_from, payload.valid_to
    result = describe(item, window, today)
    await config._audit(action="ats.campus_batch.create" if creating else "ats.campus_batch.update",
                        object_type="ats_campus_batch", object_id=item.id, reason=None,
                        before=jsonable_encoder(before), after=jsonable_encoder(result))
    return result


@router.post("", status_code=201)
async def create_batch(payload: WindowCreate, request: Request, db: DbSession, user: AdminUser):
    return await write_batch(payload.code, payload, request, db, user, creating=True)


@router.put("/{code}")
async def update_batch(code: str, payload: WindowUpdate, request: Request, db: DbSession, user: AdminUser):
    return await write_batch(code, payload, request, db, user, creating=False)
