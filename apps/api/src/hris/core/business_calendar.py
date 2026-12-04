# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date, datetime
from zoneinfo import ZoneInfo

from hris.core.config import get_settings


def business_date(instant: datetime | None = None) -> date:
    """业务日按企业时区（当前 Asia/Shanghai），不按服务器或 UTC 自然日截断。"""
    zone = ZoneInfo(get_settings().business_timezone)
    if instant is None:
        return datetime.now(zone).date()
    if instant.utcoffset() is None:
        raise ValueError("换算业务日期需要带时区的时间")
    return instant.astimezone(zone).date()
