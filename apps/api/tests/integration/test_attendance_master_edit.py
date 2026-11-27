# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EDIT-UNUSED-20261126: unused identity edits, reference protection and draft-only rules."""

import pytest
from httpx import AsyncClient


pytestmark = pytest.mark.asyncio
BASE = "/api/v1/attendance"


async def test_rule_draft_code_edit_and_published_protection(business_client: AsyncClient, admin_token: str) -> None:
    headers = {"Authorization": f"Bearer {admin_token}"}
    created = await business_client.post(f"{BASE}/rule-sets", headers=headers, json={
        "code": "EDIT_RULE", "name": "Synthetic rule", "timezone": "Asia/Shanghai", "effective_from": "2026-01-01",
    })
    assert created.status_code == 201, created.text
    url = f"{BASE}/rule-sets/{created.json()['id']}"
    edited = await business_client.patch(url, headers=headers, json={"code": "EDIT_RULE_NEW", "name": "Corrected"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["code"] == "EDIT_RULE_NEW"
    assert (await business_client.patch(url, headers=headers, json={"name": None})).status_code == 422
    assert (await business_client.post(f"{url}/publish", headers=headers)).status_code == 200
    assert (await business_client.patch(url, headers=headers, json={"name": "Cannot edit"})).status_code == 409


async def test_schedule_master_edits_and_json_shift_reference(business_client: AsyncClient, admin_token: str) -> None:
    headers = {"Authorization": f"Bearer {admin_token}"}
    rule = await business_client.post(f"{BASE}/rule-sets", headers=headers, json={
        "code": "EDIT_SHIFT_RULE", "name": "Synthetic rule", "timezone": "Asia/Shanghai", "effective_from": "2026-01-01",
    })
    assert rule.status_code == 201, rule.text
    assert (await business_client.post(f"{BASE}/rule-sets/{rule.json()['id']}/publish", headers=headers)).status_code == 200
    shift = await business_client.post(f"{BASE}/shifts", headers=headers, json={
        "code": "EDIT_SHIFT", "name": "Synthetic shift", "start_time": "09:00:00", "end_time": "18:00:00",
        "rule_set_id": rule.json()["id"], "crosses_midnight": False,
    })
    assert shift.status_code == 201, shift.text
    shift_url = f"{BASE}/shifts/{shift.json()['id']}"
    assert (await business_client.patch(shift_url, headers=headers, json={"code": "EDIT_SHIFT_NEW"})).status_code == 200
    body = {"code": "EDIT_TYPE", "name": "Synthetic type", "requires_shift_cycle": True}
    created = await business_client.post(f"{BASE}/schedule-types", headers=headers, json=body)
    assert created.status_code == 201, created.text
    type_url = f"{BASE}/schedule-types/{created.json()['id']}"
    body["code"] = "EDIT_TYPE_NEW"
    edited = await business_client.patch(type_url, headers=headers, json=body)
    assert edited.status_code == 200, edited.text
    cycle_body = {"code": "EDIT_CYCLE", "name": "Synthetic cycle", "schedule_type_id": created.json()["id"],
                  "cycle_start_date": "2026-01-01", "cycle_days": 1, "shift_sequence": [shift.json()["id"]]}
    cycle = await business_client.post(f"{BASE}/shift-cycles", headers=headers, json=cycle_body)
    assert cycle.status_code == 201, cycle.text
    cycle_body["code"] = "EDIT_CYCLE_NEW"
    assert (await business_client.patch(f"{BASE}/shift-cycles/{cycle.json()['id']}", headers=headers, json=cycle_body)).status_code == 200
    rejected = await business_client.patch(shift_url, headers=headers, json={"code": "BLOCKED"})
    assert rejected.status_code == 409, rejected.text
    assert (await business_client.patch(shift_url, headers=headers, json={"name": "Corrected"})).status_code == 200
    # Existing enable/disable action remains supported; structure does not change.
    assert (await business_client.patch(shift_url, headers=headers, json={"status": "inactive"})).status_code == 200
    body["code"] = "BLOCKED_TYPE"
    assert (await business_client.patch(type_url, headers=headers, json=body)).status_code == 409
    body["code"] = "EDIT_TYPE_NEW"
    body["name"] = "Corrected"
    assert (await business_client.patch(type_url, headers=headers, json=body)).status_code == 200
    window_body = {"code": "EDIT_WINDOW", "name": "Synthetic window", "schedule_type_id": created.json()["id"], "standard_daily_minutes": 480}
    window = await business_client.post(f"{BASE}/flexible-windows", headers=headers, json=window_body)
    assert window.status_code == 201, window.text
    window_body["code"] = "EDIT_WINDOW_NEW"
    edited_window = await business_client.patch(f"{BASE}/flexible-windows/{window.json()['id']}", headers=headers, json=window_body)
    assert edited_window.status_code == 200, edited_window.text


async def test_leave_type_reference_and_grant_rule_draft_edits(business_client: AsyncClient, admin_token: str) -> None:
    headers = {"Authorization": f"Bearer {admin_token}"}
    leave = await business_client.post(f"{BASE}/leave-types", headers=headers, json={"code": "EDIT_LEAVE", "name": "Synthetic leave", "unit": "day"})
    assert leave.status_code == 201, leave.text
    url = f"{BASE}/leave-types/{leave.json()['id']}"
    assert (await business_client.patch(url, headers=headers, json={"code": "EDIT_LEAVE_NEW", "rules": {"balance_mode": "tracked"}})).status_code == 200
    rule = await business_client.post(f"{BASE}/leave-grant-rules", headers=headers, json={
        "code": "EDIT_GRANT", "name": "Synthetic grant", "leave_type_id": leave.json()["id"], "effective_from": "2026-01-01",
    })
    assert rule.status_code == 201, rule.text
    assert (await business_client.patch(url, headers=headers, json={"code": "BLOCKED"})).status_code == 409
    assert (await business_client.patch(url, headers=headers, json={"rules": {"balance_mode": "enforced"}})).status_code == 409
    assert (await business_client.patch(url, headers=headers, json={"name": "Corrected"})).status_code == 200
    grant_url = f"{BASE}/leave-grant-rules/{rule.json()['id']}"
    edited = await business_client.patch(grant_url, headers=headers, json={"code": "EDIT_GRANT_NEW", "entitlement_days": "5", "effective_to": "2026-12-31"})
    assert edited.status_code == 200, edited.text
    assert edited.json()["code"] == "EDIT_GRANT_NEW"
    assert (await business_client.patch(grant_url, headers=headers, json={"effective_from": "2027-01-01"})).status_code == 422
    activated = await business_client.post(f"{grant_url}/activate", headers=headers)
    assert activated.status_code == 200, activated.text
    assert (await business_client.patch(grant_url, headers=headers, json={"name": "Cannot edit"})).status_code == 409
