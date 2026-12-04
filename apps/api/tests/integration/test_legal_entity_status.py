# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""ORG-LEGAL-STATUS-20261201: management status and new-reference validity."""
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from hris.core.config import get_settings
from hris.core.errors import ApiError
from hris.modules.workforce.extended_schemas import LegalEntityResponse
from hris.modules.workforce.legal_entity_service import ensure_legal_entity_available
from hris.modules.workforce.models import AuditLog, LegalEntity, Person
from .test_legal_entity_edit import auth, create
from .test_organization_api import _create_type, _command


def today():
    return datetime.now(ZoneInfo(get_settings().business_timezone)).date()


async def test_status_access_audit_and_independent_expiry(business_client, admin_token, restricted_token, db_session):
    item = await create(business_client, admin_token, effective_to="2021-01-01")
    path = f"/api/v1/workforce/legal-entities/{item['id']}/status"
    assert item["effective_status"] == "expired"
    assert (await business_client.post(path, json={"status": "inactive"})).status_code == 401
    assert (await business_client.post(path, headers=auth(restricted_token), json={"status": "inactive"})).status_code == 403
    assert (await business_client.post(path, headers=auth(admin_token), json={"status": "bad"})).status_code == 422
    assert (await business_client.post(f"/api/v1/workforce/legal-entities/{uuid4()}/status", headers=auth(admin_token), json={"status": "inactive"})).status_code == 404
    for status in ("inactive", "active"):
        response = await business_client.post(path, headers=auth(admin_token), json={"status": status})
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status
        assert response.json()["effective_status"] == "expired"
        assert response.json()["effective_to"] == "2021-01-01"
    audits = list(await db_session.scalars(select(AuditLog).where(AuditLog.object_id == UUID(item["id"]), AuditLog.action == "status")))
    assert len(audits) == 2
    assert audits[0].before_payload["status"] == "active"
    assert audits[0].after_payload["status"] == "inactive"
    assert audits[0].actor_id and audits[0].trace_id


@pytest.mark.parametrize("start,end,expected", [(0, 0, "effective"), (1, 2, "not_yet_effective"), (-2, -1, "expired")])
async def test_business_date_boundaries(db_session, start, end, expected):
    entity = LegalEntity(code=uuid4().hex, name="synthetic", country_code="CN", status="inactive",
        effective_from=today()+timedelta(days=start), effective_to=today()+timedelta(days=end))
    db_session.add(entity)
    await db_session.flush()
    assert LegalEntityResponse.model_validate(entity).effective_status == expected


async def test_guard_blocks_disabled_expired_backfill_and_accepts_future(db_session):
    for status, start, end, target, allowed in [
        ("inactive", -1, 1, 0, False), ("active", -10, -1, -5, False),
        ("active", 2, 5, 1, False), ("active", 2, 5, 3, True), ("active", -1, 0, 0, True),
    ]:
        entity = LegalEntity(code=uuid4().hex, name="synthetic", country_code="CN", status=status,
            effective_from=today()+timedelta(days=start), effective_to=today()+timedelta(days=end))
        db_session.add(entity)
        await db_session.flush()
        if allowed:
            await ensure_legal_entity_available(db_session, entity.id, today()+timedelta(days=target))
        else:
            with pytest.raises(ApiError):
                await ensure_legal_entity_available(db_session, entity.id, today()+timedelta(days=target))


async def test_disabled_organization_existing_relation_can_be_preserved(business_client, admin_token):
    legal = await create(business_client, admin_token)
    kind = await _create_type(business_client, admin_token, "STATUS_KIND", "类型")
    created = await business_client.post("/api/v1/organizations", headers=auth(admin_token), json={
        "name": "原组织", "organization_type_id": kind["id"], "effective_from": today().isoformat(),
        "legal_entity_ids": [legal["id"]], "command": _command(),
    })
    assert created.status_code == 201, created.text
    org = created.json()
    disabled = await business_client.post(f"/api/v1/workforce/legal-entities/{legal['id']}/status", headers=auth(admin_token), json={"status": "inactive"})
    assert disabled.status_code == 200
    changed = await business_client.post(f"/api/v1/organizations/{org['id']}/corrections", headers=auth(admin_token), json={
        "name": "更正名称", "organization_type_id": kind["id"], "target_version": 1, "edit_token": org["edit_token"],
        "legal_entity_ids": [legal["id"]], "command": _command(),
    })
    assert changed.status_code == 200, changed.text
    plan = await business_client.post(f"/api/v1/organizations/{org['id']}/versions", headers=auth(admin_token), json={
        "name": "未来名称", "organization_type_id": kind["id"], "effective_date": (today()+timedelta(days=5)).isoformat(),
        "legal_entity_ids": [legal["id"]], "command": _command(),
    })
    assert plan.status_code == 201, plan.text
    rejected = await business_client.post("/api/v1/organizations", headers=auth(admin_token), json={
        "name": "新组织", "organization_type_id": kind["id"], "effective_from": today().isoformat(),
        "legal_entity_ids": [legal["id"]], "command": _command(),
    })
    assert rejected.status_code == 422, rejected.text


async def test_scheduled_contract_change_rechecks_disabled_target(business_client, admin_token, db_session):
    original_legal = await create(business_client, admin_token)
    target = await create(business_client, admin_token)
    person = Person(legal_name="synthetic", display_name="synthetic")
    db_session.add(person)
    await db_session.flush()
    original = await business_client.post("/api/v1/lifecycle/contracts", headers=auth(admin_token), json={
        "person_id": str(person.id), "contract_type_code": "LABOR", "contract_number": "SCHEDULED_STATUS",
        "legal_entity_id": original_legal["id"], "effective_from": today().isoformat(), "change_reason": "synthetic"})
    assert original.status_code == 201, original.text
    future = (today()+timedelta(days=5)).isoformat()
    scheduled = await business_client.post(f"/api/v1/lifecycle/contracts/{original.json()['id']}/actions", headers=auth(admin_token), json={
        "idempotency_key": str(uuid4()), "action_type": "amendment", "effective_date": future,
        "execution_mode": "direct", "reason": "synthetic", "amendment": {"legal_entity_id": target["id"]}})
    assert scheduled.status_code == 201, scheduled.text
    await business_client.post(f"/api/v1/workforce/legal-entities/{target['id']}/status", headers=auth(admin_token), json={"status": "inactive"})
    processed = await business_client.post("/api/v1/lifecycle/hr-events/process", headers=auth(admin_token), json={"as_of": future})
    assert processed.status_code == 200, processed.text
    assert not processed.json()["processed_ids"]
    assert processed.json()["failed"][0]["event_id"] == scheduled.json()["id"]
    unchanged = await business_client.get(f"/api/v1/lifecycle/contracts/{original.json()['id']}", headers=auth(admin_token))
    assert unchanged.json()["legal_entity_id"] == original_legal["id"]


async def test_disabled_agreement_rejected(business_client, admin_token, db_session):
    legal = await create(business_client, admin_token)
    person = Person(legal_name="synthetic", display_name="synthetic")
    db_session.add(person)
    await db_session.flush()
    await business_client.post(f"/api/v1/workforce/legal-entities/{legal['id']}/status", headers=auth(admin_token), json={"status": "inactive"})
    result = await business_client.post("/api/v1/workforce/agreement-relationships", headers=auth(admin_token), json={
        "person_id": str(person.id), "agreement_type_code": "LABOR", "legal_entity_id": legal["id"],
        "effective_from": today().isoformat(), "change_reason": "synthetic",
    })
    assert result.status_code == 422, result.text


async def test_contract_old_reference_preserved_new_reference_rejected(business_client, admin_token, db_session):
    legal = await create(business_client, admin_token)
    person = Person(legal_name="synthetic", display_name="synthetic")
    db_session.add(person)
    await db_session.flush()
    body = {"person_id": str(person.id), "contract_type_code": "LABOR", "contract_number": "STATUS_CONTRACT",
        "legal_entity_id": legal["id"], "effective_from": today().isoformat(), "change_reason": "synthetic"}
    original = await business_client.post("/api/v1/lifecycle/contracts", headers=auth(admin_token), json=body)
    assert original.status_code == 201, original.text
    await business_client.post(f"/api/v1/workforce/legal-entities/{legal['id']}/status", headers=auth(admin_token), json={"status": "inactive"})
    changed = await business_client.patch(f"/api/v1/lifecycle/contracts/{original.json()['id']}", headers=auth(admin_token), json={
        "legal_entity_id": legal["id"], "expiry_notice_days": 10, "change_reason": "synthetic"})
    assert changed.status_code == 200, changed.text
    rejected = await business_client.post("/api/v1/lifecycle/contracts", headers=auth(admin_token), json={**body, "contract_number": "STATUS_SECOND"})
    assert rejected.status_code == 422, rejected.text


def test_response_uses_configured_timezone(monkeypatch):
    from datetime import UTC, date
    from hris.modules.workforce import extended_schemas

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 1, 17, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr(extended_schemas, "datetime", FixedDateTime)
    monkeypatch.setattr(get_settings(), "business_timezone", "Asia/Shanghai")
    response = LegalEntityResponse(id=uuid4(), code="TZ", name="synthetic", registered_name=None,
        country_code="CN", registration_number=None, status="active", effective_from=date(2026, 12, 2), effective_to=None)
    assert response.effective_status == "effective"
    monkeypatch.setattr(get_settings(), "business_timezone", "UTC")
    assert response.effective_status == "not_yet_effective"
