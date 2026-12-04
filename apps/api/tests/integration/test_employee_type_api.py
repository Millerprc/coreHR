# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-DICT-20261201: shared employee type maintenance and safe references."""
from datetime import date, datetime, UTC, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, func

from hris.modules.platform.models import DataDictionary, DataDictionaryItem, Permission, Role, RolePermission, UserAccount, UserRole, UserSession
from hris.modules.platform.security import token_digest, hash_password
from hris.modules.workforce.models import Employment, OccupancyRule, Person, HrEvent

PATH = "/api/v1/workforce/employee-types"


async def test_permissions_and_read_does_not_initialize(business_client, db_session, restricted_token):
    assert (await business_client.get(PATH)).status_code == 401
    assert (await business_client.get(PATH, headers={"Authorization": f"Bearer {restricted_token}"})).status_code == 403
    permission = await db_session.scalar(select(Permission).where(Permission.code == "WORKFORCE_ADMIN"))
    role = Role(code="TYPE_ADMIN", name="合成", is_system=False, is_active=True)
    user = UserAccount(username="type-admin", display_name="合成", password_hash=hash_password("synthetic-only"), status="active", failed_attempts=0)
    db_session.add_all([role,user]); await db_session.flush()
    token = "type-admin-synthetic"
    now = datetime.now(UTC)
    db_session.add_all([RolePermission(role_id=role.id, permission_id=permission.id),UserRole(user_id=user.id,role_id=role.id),
        UserSession(user_id=user.id,token_hash=token_digest(token),expires_at=now+timedelta(hours=1),last_seen_at=now)])
    await db_session.flush()
    response = await business_client.get(PATH, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200 and response.json()["items"] == []
    assert await db_session.scalar(select(DataDictionary.id).where(DataDictionary.code == "EMPLOYEE_TYPE")) is None


async def test_create_shared_dictionary_edit_and_status(business_client, db_session, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    created = await business_client.post(PATH, headers=headers, json={"code":"REGULAR", "name":"正式员工"})
    assert created.status_code == 201, created.text
    item_id = created.json()["id"]
    dictionary_id = created.json()["dictionary_id"]
    shared = await business_client.get(f"/api/v1/configuration/dictionaries/{dictionary_id}/items", headers=headers)
    assert shared.json()["items"][0]["id"] == item_id
    changed = await business_client.patch(f"{PATH}/{item_id}", headers=headers, json={"code":"FULLTIME", "name":"全职", "sort_order":7})
    assert changed.status_code == 200 and changed.json()["code"] == "FULLTIME", changed.text
    for active in (False, True):
        changed = await business_client.patch(f"{PATH}/{item_id}", headers=headers, json={"is_active":active})
        assert changed.status_code == 200 and changed.json()["is_active"] is active, changed.text
    assert (await business_client.post(PATH, headers=headers, json={"code":"FULLTIME", "name":"重复"})).status_code == 409
    assert await db_session.scalar(select(func.count()).select_from(DataDictionary).where(DataDictionary.code == "EMPLOYEE_TYPE")) == 1


async def test_wrong_dictionary_item_cannot_be_edited(business_client, db_session, admin_token):
    other = DataDictionary(code="OTHER_TYPE", name="其他")
    db_session.add(other); await db_session.flush()
    item = DataDictionaryItem(dictionary_id=other.id, code="OTHER", name="其他")
    db_session.add(item); await db_session.flush()
    response = await business_client.patch(f"{PATH}/{item.id}", headers={"Authorization":f"Bearer {admin_token}"}, json={"is_active":False})
    assert response.status_code == 404


@pytest.mark.parametrize("historical", [False, True])
async def test_employment_protects_codes_and_current_disable(business_client, db_session, admin_token, historical):
    headers={"Authorization":f"Bearer {admin_token}"}
    item=(await business_client.post(PATH, headers=headers, json={"code":"REGULAR", "name":"正式员工"})).json()
    person=Person(legal_name="合成", display_name="合成", employee_number="980001")
    db_session.add(person); await db_session.flush()
    db_session.add(Employment(person_id=person.id, employee_type_code="REGULAR", status="terminated" if historical else "pending_start",
        planned_start_date=date(2020,1,1), end_date=date(2021,1,1) if historical else None))
    await db_session.flush()
    assert (await business_client.patch(f"{PATH}/{item['id']}",headers=headers,json={"code":"NEW"})).status_code==409
    # Generic UI must not bypass the same guard.
    assert (await business_client.patch(f"/api/v1/configuration/dictionary-items/{item['id']}",headers=headers,json={"code":"NEW"})).status_code==409
    disabled=await business_client.post(f"/api/v1/configuration/dictionary-items/{item['id']}/deactivate",headers=headers,json={"reason":"合成"})
    assert disabled.status_code == (200 if historical else 409), disabled.text


async def test_future_occupancy_protects_type(business_client, db_session, admin_token):
    headers={"Authorization":f"Bearer {admin_token}"}
    item=(await business_client.post(PATH,headers=headers,json={"code":"REGULAR","name":"正式员工"})).json()
    db_session.add(OccupancyRule(employee_type_code="REGULAR", counts_for_headcount=True, effective_from=date(2090,1,1), version=1))
    await db_session.flush()
    result=await business_client.patch(f"{PATH}/{item['id']}",headers=headers,json={"is_active":False})
    assert result.status_code==409


@pytest.mark.parametrize("payload", [{"code":"X"*51,"name":"过长"},{"code":"lower","name":"小写"}])
async def test_invalid_codes(business_client,admin_token,payload):
    response=await business_client.post(PATH,headers={"Authorization":f"Bearer {admin_token}"},json=payload)
    assert response.status_code==422


@pytest.mark.parametrize("dictionary_code,max_length", [("EMPLOYEE_TYPE", 50), ("OTHER_TYPE", 100)])
async def test_generic_dictionary_code_limits(business_client, db_session, admin_token, dictionary_code, max_length):
    # PEOPLE-DICT-20261201: generic and personnel entry points enforce the same storage boundary.
    headers = {"Authorization": f"Bearer {admin_token}"}
    dictionary = DataDictionary(code=dictionary_code, name="合成测试")
    db_session.add(dictionary)
    await db_session.flush()
    create_path = f"/api/v1/configuration/dictionaries/{dictionary.id}/items"
    if dictionary_code == "EMPLOYEE_TYPE":
        invalid = await business_client.post(create_path, headers=headers, json={"code": "X" * 51, "name": "超长"})
        assert invalid.status_code == 422, invalid.text
        assert "员工类型编号不能超过50个字符" in invalid.text
    created = await business_client.post(create_path, headers=headers, json={"code": "A" * max_length, "name": "边界"})
    assert created.status_code == 201, created.text
    update_path = f"/api/v1/configuration/dictionary-items/{created.json()['id']}"
    if dictionary_code == "EMPLOYEE_TYPE":
        invalid = await business_client.patch(update_path, headers=headers, json={"code": "X" * 51})
        assert invalid.status_code == 422, invalid.text
        assert "员工类型编号不能超过50个字符" in invalid.text
    updated = await business_client.patch(update_path, headers=headers, json={"code": "B" * max_length})
    assert updated.status_code == 200, updated.text
    assert updated.json()["code"] == "B" * max_length


async def test_ready_event_protects_type_from_both_entry_points(business_client, db_session, admin_token):
    # PEOPLE-DICT-20261201: future approved events retain their employee-type reference.
    headers = {"Authorization": f"Bearer {admin_token}"}
    item = (await business_client.post(PATH, headers=headers, json={"code": "REGULAR", "name": "正式员工"})).json()
    db_session.add(HrEvent(event_number="SYNTHETIC-TYPE-READY", event_type="ONBOARDING", object_type="person",
        object_id=uuid4(), effective_date=date(2090, 1, 1), status="ready", source="test", reason="合成测试",
        planned_payload={"employee_type_code": "REGULAR"}))
    await db_session.flush()
    result = await business_client.patch(f"{PATH}/{item['id']}", headers=headers, json={"is_active": False})
    assert result.status_code == 409
    generic = await business_client.post(f"/api/v1/configuration/dictionary-items/{item['id']}/deactivate",
        headers=headers, json={"reason": "合成测试"})
    assert generic.status_code == 409
