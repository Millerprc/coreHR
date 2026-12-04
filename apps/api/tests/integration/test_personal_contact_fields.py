# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""员工档案固定联系方式：当天即可更正/清空，但不覆盖其他档案。"""
import json
from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy import event, select

from hris.core.business_calendar import business_date
from hris.core.config import get_settings
from hris.modules.platform.roster_demo import provision
from hris.modules.workforce.models import AuditLog, Person
from .test_personnel_record_api import _configure_synthetic_keys
from .test_roster_demo import employee


@pytest.fixture
def synthetic_keys(monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    yield
    get_settings.cache_clear()


async def test_fixed_fields_lifecycle_and_version_conflicts(
    synthetic_keys, business_client, db_session, admin_token, restricted_token,
):
    owner = Person(legal_name="Fixed Fields", display_name="Synthetic")
    db_session.add(owner)
    await db_session.flush()
    base = f"/api/v1/workforce/persons/{owner.id}"
    headers = {"Authorization": f"Bearer {admin_token}"}
    day = business_date()
    field = base + "/personal-contact-fields/personal_email"
    write = lambda value, key: {"expected_id": key, "value": value}
    http = business_client
    assert (await http.put(field, headers={"Authorization": f"Bearer {restricted_token}"},
                           json=write("hello@example.org", None))).status_code == 403
    assert (await http.put(field, headers=headers, json=write("invalid", None))).status_code == 422
    assert (await http.put(field, headers=headers, json={"expected_id": None})).status_code == 422
    assert (await http.put(base+"/personal-contact-fields/work_phone", headers=headers,
                           json=write(None, None))).status_code == 422

    async def add(kind, value, start, end=None, primary=False):
        response = await http.post(base+"/contacts", headers=headers, json={
            "contact_type": kind, "contact_value": value, "is_primary": primary,
            "effective_from": str(start), "effective_to": str(end) if end else None, "change_reason": "test"})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    async def contacts():
        return {r["id"]:r for r in (await http.get(base+"/contacts",headers=headers)).json()}

    prev = await add("personal_email", "first@example.org", day-timedelta(days=5))
    future = await add("personal_email", "next@example.org", day+timedelta(days=8), primary=True)
    other = await add("work_email", "business@example.org", day)
    assert (await http.put(field, headers=headers, json=write("new@example.org", None))).status_code == 409
    res = await http.put(field, headers=headers, json=write("new@example.org", prev))
    assert res.status_code == 204 and not res.content
    rows = await contacts()
    current, = rows.keys() - {prev, future, other}
    assert rows[prev]["effective_to"] == str(day-timedelta(days=1))
    assert rows[current]["effective_to"] == str(day+timedelta(days=7))
    assert (await http.put(field, headers=headers, json=write("new@example.org", current))).status_code == 204
    assert (await http.put(field, headers=headers, json=write(None, prev))).status_code == 409
    assert (await http.put(field, headers=headers, json=write(None, current))).status_code == 204
    assert (await http.put(field, headers=headers, json=write(None, None))).status_code == 204
    assert (await contacts()).keys() == {prev, future, other}
    assert (await http.put(field, headers=headers, json=write("third@example.org", None))).status_code == 204
    now, = (await contacts()).keys() - {prev, future, other}
    logs = (await db_session.scalars(select(AuditLog).where(AuditLog.object_id == UUID(current)))).all()
    assert {r.action for r in logs} == {"create", "expire"}
    assert "new@example.org" not in json.dumps([r.after_payload for r in logs])

    second = await add("personal_email", "another@example.org", day)
    assert (await http.put(field, headers=headers, json=write(None, now))).status_code == 409
    assert (await contacts()).keys() == {prev, future, other, now, second}
    first_phone = await add("personal_phone", "13100000101", day)
    await add("personal_phone", "13100000102", day)
    assert (await http.put(base+"/personal-contact-fields/personal_phone", headers=headers,
                           json=write("13100000105", first_phone))).status_code == 409


@pytest.mark.parametrize("replacement", [None, "13100000202"])
async def test_phone_correction_revokes_session_without_rebinding(
    synthetic_keys, monkeypatch, business_client, db_session, admin_token, replacement,
):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("COREHR_ROSTER_DEMO_ENABLED", "true")
    old = "13100000201"
    owner = await employee(db_session, old)
    await provision(db_session, apply=True)
    http = business_client
    login = "/api/v1/auth/login"
    first = (await http.post(login, json={"username":old, "password":"123456"})).json()
    token = {"Authorization": f"Bearer {first['access_token']}"}
    path = f"/api/v1/workforce/persons/{owner.id}"
    headers = {"Authorization": f"Bearer {admin_token}"}
    contact, = (await http.get(path+"/contacts", headers=headers)).json()
    field = path+"/personal-contact-fields/personal_phone"
    assert (await http.put(field, headers=headers, json={"value":"abc13100000100", "expected_id":contact["id"]})).status_code == 422
    assert (await http.put(field, headers=headers, json={"value":replacement, "expected_id":contact["id"]})).status_code == 204
    assert (await http.get("/api/v1/lifecycle/resume-screenings/mine", headers=token)).status_code == 401
    for phone in {old, replacement} - {None}:
        assert (await http.post(login, json={"username":phone, "password":"123456"})).status_code == 401


async def test_legacy_contact_writers_lock_owner_before_contact_checks(
    synthetic_keys, db_session, test_engine, business_client, admin_token,
):
    owner = Person(legal_name="Writer lock", display_name="Synthetic")
    db_session.add(owner)
    await db_session.flush()
    path = f"/api/v1/workforce/persons/{owner.id}"
    day = str(business_date())
    headers = {"Authorization": f"Bearer {admin_token}"}
    selects = []

    def record_select(conn, cursor, statement, parameters, context, executemany):
        sql = " ".join(statement.lower().split())
        if sql.startswith("select") and (" from persons " in sql or " from person_contacts " in sql):
            selects.append(sql)

    def assert_owner_first():
        owner_lock = next(i for i, sql in enumerate(selects) if " from persons " in sql and "for update" in sql)
        contact_read = next(i for i, sql in enumerate(selects) if " from person_contacts " in sql)
        assert owner_lock < contact_read
        selects.clear()

    event.listen(test_engine.sync_engine, "before_cursor_execute", record_select)
    try:
        result = await business_client.post(path+"/contacts", headers=headers, json={
            "contact_type":"personal_phone","contact_value":"13100000504","effective_from":day,
            "is_primary":True,"change_reason":"legacy creation"})
        assert result.status_code == 201, result.text
        key = result.json()["id"]
        assert_owner_first()
        result = await business_client.patch(path+"/contacts/"+key, headers=headers,
            json={"contact_value":"13100000505","change_reason":"legacy correction"})
        assert result.status_code == 200, result.text
        assert_owner_first()
        result = await business_client.post(path+"/records/contact/"+key+"/expire", headers=headers,
            json={"effective_to":day,"reason":"legacy expiration"})
        assert result.status_code == 200, result.text
        assert_owner_first()
        assert (await business_client.put(path+"/personal-contact-fields/personal_phone", headers=headers,
            json={"value":None,"expected_id":key})).status_code == 204
        assert_owner_first()
        assert (await business_client.patch(path+"/contacts/"+key, headers=headers,
            json={"contact_value":"13100000506","change_reason":"stale client"})).status_code == 404
    finally:
        event.remove(test_engine.sync_engine, "before_cursor_execute", record_select)
