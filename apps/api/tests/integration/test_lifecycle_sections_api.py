# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.workforce.models import HrEvent
from hris.modules.workflow.extended_service import LifecycleService

URL = "/api/v1/lifecycle/hr-events"


@pytest.mark.asyncio
async def test_section_totals_pagination_and_history(
    business_client: AsyncClient, db_session: AsyncSession, admin_token: str,
) -> None:
    owner = uuid4()
    groups = {
        "onboarding": ["PREBOARDING", "WITHDRAWAL"],
        "confirmation": ["INTERN_CONVERSION", "OUTSOURCE_CONVERSION"],
        "movement": ["SECONDMENT", "ROLLBACK_TRANSFER", "CONCURRENT_ASSIGNMENT"],
        "departure": ["HANDOVER", "TERMINATION"],
        "contracts": ["CONTRACT_SIGNING", "CONTRACT_RENEWAL"],
    }
    for kinds in groups.values():
        for kind in kinds:
            db_session.add(HrEvent(event_number=uuid4().hex, event_type=kind,
                                   object_type="person", object_id=owner, effective_date=date.today(),
                                   status="scheduled" if kind == "SECONDMENT" else "executed",
                                   source="test", reason="合成测试"))
    await db_session.flush()
    headers = {"Authorization": f"Bearer {admin_token}"}
    params = {"object_id": str(owner)}
    for section, kinds in groups.items():
        seen = set()
        for offset in range(len(kinds)):
            response = await business_client.get(URL, headers=headers, params={
                **params, "section": section, "limit": 1, "offset": offset,
            })
            assert response.status_code == 200
            page = response.json()
            assert page["total"] == len(kinds)
            seen.add(page["items"][0]["event_type"])
        assert seen == set(kinds)
    scheduled = await business_client.get(URL, headers=headers, params={
        **params, "section": "movement", "status": "scheduled",
    })
    assert [row["event_type"] for row in scheduled.json()["items"]] == ["SECONDMENT"]
    all_records = await business_client.get(URL, headers=headers, params=params)
    assert all_records.json()["total"] == sum(map(len, groups.values()))
    invalid = await business_client.get(URL, headers=headers, params={"section": "unknown"})
    assert invalid.status_code == 422


@pytest.mark.asyncio
async def test_sections_do_not_grant_approvers_access(
    business_client: AsyncClient, restricted_token: str,
) -> None:
    params = {"section": "onboarding"}
    assert (await business_client.get(URL, params=params)).status_code == 401
    response = await business_client.get(URL, params=params, headers={
        "Authorization": f"Bearer {restricted_token}",
    })
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_manual_processing_only_selects_due_rows_in_this_ledger(
    business_client: AsyncClient, db_session: AsyncSession, admin_token: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    due_date = date(1980, 1, 1)
    called = []

    async def record_execution(self, event, process_date):
        called.append(event.event_type)
        return True

    monkeypatch.setattr(LifecycleService, "_execute_hr_event_if_due", record_execution)
    for kind, start in [("TRANSFER", due_date), ("END_ASSIGNMENT", date(1979, 12, 31)), ("HANDOVER", due_date),
                        ("SECONDMENT", date(1980, 1, 2))]:
        db_session.add(HrEvent(event_number=uuid4().hex, event_type=kind,
                               object_type="employment", object_id=uuid4(), effective_date=start,
                               status="scheduled", source="test", reason="合成测试"))
    await db_session.flush()
    response = await business_client.post(
        f"{URL}/process", params={"section": "movement"}, json={"as_of": due_date.isoformat()},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    assert called == ["END_ASSIGNMENT", "TRANSFER"]
