# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from hris.core.business_calendar import business_date
from hris.modules.attendance import accrual_scheduler as scheduler


@pytest.mark.parametrize(("instant", "expected"), [
    ("2026-12-31T15:59:59+00:00", date(2026, 12, 31)),
    ("2026-12-31T16:00:00+00:00", date(2027, 1, 1)),
    ("2026-11-30T16:30:00+00:00", date(2026, 12, 1)),
])
def test_shanghai_calendar_boundary(instant, expected):
    assert business_date(datetime.fromisoformat(instant)) == expected


@pytest.mark.asyncio
async def test_accrual_uses_business_month_and_system_actor(monkeypatch):
    session = AsyncMock()
    session.scalar.return_value = True
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = session
    service = MagicMock()
    service.return_value.run_accrual = AsyncMock(return_value=scheduler.AccrualRunResult())
    day = date(2027, 1, 1)
    monkeypatch.setattr(scheduler, "business_date", lambda: day)
    monkeypatch.setattr(scheduler, "LeaveGrantService", service)
    await scheduler.LeaveAccrualScheduler(session_factory=factory).run_once()
    assert service.call_args.kwargs["actor_id"] == scheduler.SYSTEM_ACTOR_ID
    service.return_value.run_accrual.assert_awaited_once_with(
        period_code="2027-01", period_type="month", grant_date=day, auto_issue=False)
