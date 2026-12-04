# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""校招批次的日期是业务日，首尾均包含；不批量改写职位或历史应聘。"""
from datetime import date, datetime
from hashlib import sha256
import json
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import CheckConstraint, ForeignKey, String, select
from sqlalchemy.orm import Mapped, mapped_column

from hris.core.config import get_settings
from hris.core.errors import ApiError
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.shared.db.base import Base


class CampusWindow(Base):
    __tablename__ = "ats_campus_windows"
    __table_args__ = (
        CheckConstraint("valid_from <= valid_to", name="ck_ats_campus_dates"),
        CheckConstraint("season IN ('spring','autumn','demo')", name="ck_ats_campus_season"),
    )
    item_id: Mapped[UUID] = mapped_column(ForeignKey("data_dictionary_items.id"), primary_key=True)
    valid_from: Mapped[date]
    valid_to: Mapped[date]
    season: Mapped[str] = mapped_column(String(12))


def business_day():
    return datetime.now(ZoneInfo(get_settings().business_timezone)).date()


def batch_rows(*columns):
    return (select(*columns).select_from(DataDictionaryItem)
            .join(DataDictionary, DataDictionary.id == DataDictionaryItem.dictionary_id)
            .outerjoin(CampusWindow, CampusWindow.item_id == DataDictionaryItem.id)
            .where(DataDictionary.code == "CAMPUS_BATCH", DataDictionary.is_active.is_(True)))


def active_batch_codes(day):
    return batch_rows(DataDictionaryItem.code).where(
        DataDictionaryItem.is_active.is_(True), CampusWindow.valid_from <= day, CampusWindow.valid_to >= day)


def describe(item, window, day):
    season = window.season if window else "legacy"
    # 只校验管理员实际维护的内容；跨午夜自动变成到期不应被识别为他人编辑。
    fields = [item.code, item.name, item.is_active, season,
              window.valid_from.isoformat() if window else None, window.valid_to.isoformat() if window else None]
    etag = sha256(json.dumps(fields, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    status = ("disabled" if not item.is_active else "unconfigured" if not window else
              "upcoming" if day < window.valid_from else "expired" if day > window.valid_to else "active")
    return dict(code=item.code, name=item.name, is_active=item.is_active, status=status, etag=etag,
                season=season, employment_type={"spring":"intern", "autumn":"regular"}.get(season, "unspecified"),
                valid_from=window.valid_from if window else None, valid_to=window.valid_to if window else None)


async def validate_batch(db, request, day, *, publishing):
    row = (await db.execute(batch_rows(DataDictionaryItem, CampusWindow)
                           .where(DataDictionaryItem.code == request.campus_batch_code))).one_or_none()
    if not row or not row[0].is_active or not row[1]:
        raise ApiError(status_code=422, code="ATS_BATCH_REQUIRED", message="请选择已启用且已设置有效期的校招批次")
    window = row[1]
    if window.valid_to < day or (publishing and window.valid_from > day):
        raise ApiError(status_code=422, code="ATS_BATCH_INACTIVE", message="校招批次不在有效期内，不能发布或更新对外职位")
    if request.valid_from < window.valid_from or request.valid_to > window.valid_to:
        raise ApiError(status_code=422, code="ATS_BATCH_RANGE", message="职位有效期须完整落在所选校招批次的起止日期内")
