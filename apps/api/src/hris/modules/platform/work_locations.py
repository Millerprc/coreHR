# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from sqlalchemy import select, text

from hris.core.errors import ApiError
from hris.modules.platform.models import DataDictionary, DataDictionaryItem


def location_options(active_only=True):
    query = select(DataDictionaryItem.code, DataDictionaryItem.name).join(DataDictionary).where(
        DataDictionary.code == "WORK_LOCATION")
    if active_only:
        query = query.where(DataDictionary.is_active.is_(True), DataDictionaryItem.is_active.is_(True))
    return query.order_by(DataDictionaryItem.sort_order, DataDictionaryItem.code)


async def validate_work_locations(db, codes):
    if not codes:
        return
    # 写引用与字典停用互斥，避免校验之后并发停用。
    await db.execute(text("LOCK TABLE data_dictionaries, data_dictionary_items IN SHARE MODE"))
    found = set(await db.scalars(location_options().where(DataDictionaryItem.code.in_(codes))))
    if len(codes) != len(found):
        raise ApiError(status_code=422, code="WORK_LOCATION_INVALID", message="请选择已启用且不重复的工作地")

