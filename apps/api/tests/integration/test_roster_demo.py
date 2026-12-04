# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import pytest
from sqlalchemy import select

from hris.core.business_calendar import business_date
from hris.modules.platform.models import UserAccount
from hris.modules.platform.roster_demo import demo_account_eligible, phone_digest, provision, resolve_phone_account
from hris.modules.platform.security import verify_password
from hris.modules.workforce.models import Employment, Person, PersonContact

pytestmark = pytest.mark.asyncio


async def employee(db, phone=None, *, active=True):
    day = business_date()
    person = Person(legal_name="合成人员", display_name="合成人员")
    db.add(person)
    await db.flush()
    db.add(Employment(person_id=person.id, employee_type_code="TEST", planned_start_date=day,
                      status="active" if active else "pending_start"))
    if phone:
        db.add(PersonContact(person_id=person.id, contact_type="personal_phone", is_primary=True,
                             contact_value_digest=phone_digest(phone), effective_from=day, masked_contact_value="***",
                             contact_value_key_version="unused", contact_value_nonce=b"", contact_value_ciphertext=b""))
    await db.flush()
    return person


async def test_employee_uses_phone_not_internal_name_and_cannot_admin(monkeypatch, db_session, business_client, synthetic_personnel_keys):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("COREHR_ROSTER_DEMO_ENABLED", "true")
    phone = "13000002311"
    person = await employee(db_session, phone)
    await provision(db_session, apply=True)

    async def login(name, password):
        return await business_client.post("/api/v1/auth/login", json={"username":name, "password":password})

    assert (await login(f"roster-demo-{person.id}", "123456")).status_code == 401
    first = (await login(phone, "123456")).json()
    assert first["user"]["must_change_password"] and first["user"]["permissions"] == []
    headers = {"Authorization": f"Bearer {first['access_token']}"}
    mine = "/api/v1/lifecycle/resume-screenings/mine"
    assert (await business_client.get(mine, headers=headers)).json()["code"] == "PASSWORD_CHANGE_REQUIRED"
    password = "synthetic-new-demo-password"
    assert (await business_client.post("/api/v1/auth/change-initial-password", headers=headers,
                                       json={"new_password":password})).status_code == 204
    assert (await business_client.get(mine, headers=headers)).status_code == 401
    assert (await login(phone, "123456")).status_code == 401
    fresh = (await login(phone, password)).json()
    headers = {"Authorization": f"Bearer {fresh['access_token']}"}
    assert (await business_client.get(mine, headers=headers)).json()["total"] == 0
    assert (await business_client.get("/api/v1/platform/users", headers=headers)).status_code == 403
    monkeypatch.delenv("COREHR_ROSTER_DEMO_ENABLED")
    assert (await business_client.get(mine, headers=headers)).status_code == 401


async def test_demo_account_provision_skips_unsafe_and_is_idempotent(monkeypatch, db_session, synthetic_personnel_keys):
    monkeypatch.setenv("APP_ENV","development")
    monkeypatch.setenv("COREHR_ROSTER_DEMO_ENABLED","true")
    db = db_session
    eligible = await employee(db, "13000002101")
    dupe = await employee(db, "13000002102")
    await employee(db, "13000002102")
    await employee(db, "13000002103", active=False)
    missing = await employee(db)
    occupied = await employee(db, "13000002104")
    native = UserAccount(username="13000002104", display_name="已有账号",password_hash="do-not-touch")
    db.add(native)
    await db.flush()
    assert (await provision(db))["created"] == 0
    assert await resolve_phone_account(db, "13000002101") is None
    result = await provision(db, apply=True)
    assert result["created"] >= 1 and result["ambiguous"] >= 2
    row = await resolve_phone_account(db, "13000002101")
    assert row.person_id == eligible.id and row.must_change_password and verify_password("123456", row.password_hash)
    assert row.username != "13000002101"
    assert not (await db.scalars(select(UserAccount.id).where(UserAccount.person_id.in_(
        [dupe.id, missing.id, occupied.id])))).all()
    initial_hash = row.password_hash
    assert (await provision(db, apply=True))["created"] == 0
    assert row.password_hash == initial_hash and native.password_hash == "do-not-touch"
    assert await resolve_phone_account(db, row.username) is None
    assert await resolve_phone_account(db, "abc13000002101") is None
    assert await demo_account_eligible(db, row)
    await employee(db, "13000002101")
    assert not await demo_account_eligible(db, row)


async def test_disabled_without_explicit_dev_env(monkeypatch, db_session):
    monkeypatch.delenv("APP_ENV", raising=False)
    assert await resolve_phone_account(db_session, "13000002101") is None
    with pytest.raises(ValueError, match="APP_ENV"):
        await provision(db_session, apply=True)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.delenv("COREHR_ROSTER_DEMO_ENABLED", raising=False)
    with pytest.raises(ValueError, match="COREHR_ROSTER_DEMO_ENABLED"):
        await provision(db_session, apply=True)


async def test_terminated_or_rebound_employee_loses_existing_demo_session(monkeypatch, db_session, synthetic_personnel_keys):
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("COREHR_ROSTER_DEMO_ENABLED", "true")
    db = db_session
    pid = (await employee(db, "13000002105")).id
    await provision(db, apply=True)
    user = await resolve_phone_account(db, "13000002105")
    employment = await db.scalar(select(Employment).where(Employment.person_id == pid))
    employment.status = "ended"
    await db.flush()
    assert not await demo_account_eligible(db, user)
    employment.status = "active"
    contact = await db.scalar(select(PersonContact).where(PersonContact.person_id == pid))
    contact.contact_value_digest = phone_digest("13000002106")
    await db.flush()
    assert await resolve_phone_account(db, "13000002105") is None
    assert await resolve_phone_account(db, "13000002106") is None
