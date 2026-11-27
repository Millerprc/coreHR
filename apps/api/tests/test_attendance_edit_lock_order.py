# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EDIT-UNUSED-20261126: publish/approval locks must precede row locks."""

from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from hris.core.errors import ApiError
from hris.modules.attendance.extended_service import ExtendedAttendanceService
from hris.modules.attendance.grant_service import LeaveGrantService
from hris.modules.attendance.schedule_service import ScheduleManagementService
from hris.modules.attendance.service import AttendanceService


@pytest.mark.parametrize("service_type,method,table", [
    (AttendanceService, "publish_rule_set", "attendance_rule_sets"),
    (LeaveGrantService, "activate_leave_grant_rule", "leave_grant_rules"),
    (LeaveGrantService, "issue_leave_grant_batch", "leave_balance_accounts"),
    (ScheduleManagementService, "publish_publish_batch", "schedule_assignments"),
])
async def test_publish_locks_tables_before_rows(service_type, method, table):
    session = AsyncMock()
    session.get.return_value = None
    service = service_type(session, actor_id=uuid4(), trace_id="synthetic-lock-order")
    with pytest.raises(ApiError):
        await getattr(service, method)(uuid4())
    calls = session.mock_calls
    assert calls[0][0] == "execute"
    assert f"LOCK TABLE {table}" in str(calls[0].args[0]) or table in str(calls[0].args[0])
    assert calls[1][0] == "get"
    assert calls[1].kwargs["with_for_update"] is True


@pytest.mark.parametrize("group", ["schedule", "leave"])
async def test_edit_and_regular_writers_use_identical_table_order(group):
    session = AsyncMock()
    service = ExtendedAttendanceService(session, actor_id=uuid4(), trace_id="synthetic-lock-order")
    lock = getattr(service, f"_lock_{group}_edit_dependencies")
    await lock()
    await lock(editing=True)
    ordinary, editing = [str(call.args[0]) for call in session.execute.call_args_list]
    assert ordinary.endswith(" IN ROW EXCLUSIVE MODE")
    assert editing.endswith(" IN SHARE ROW EXCLUSIVE MODE")
    assert ordinary.split(" IN ")[0] == editing.split(" IN ")[0]
