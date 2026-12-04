# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ORG-LEGAL-20261201: guarded correction of the existing legal-entity fields."""
import asyncio
from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.platform.import_models import ImportBatch, ImportBatchRow
from hris.modules.platform.models import UserAccount
from hris.modules.workforce.legal_entity_service import lock_legal_entities
from hris.modules.workforce.models import AuditLog, HrEvent, Organization, OrganizationLegalEntity
from hris.modules.workforce.organization_models import OrganizationEvent


def auth(token):
    return {"Authorization": f"Bearer {token}"}


async def create(client, token, **overrides):
    response = await client.post("/api/v1/workforce/legal-entities", headers=auth(token), json={
        "code": f"LEGAL_{uuid4().hex[:10]}", "name": "合成法人", "country_code": "CN",
        "effective_from": "2020-01-01", **overrides,
    })
    assert response.status_code == 201, response.text
    return response.json()


async def test_edit_access_validation_and_atomic_audit(business_client, admin_token, restricted_token, db_session):
    item = await create(business_client, admin_token)
    path = f"/api/v1/workforce/legal-entities/{item['id']}"
    assert (await business_client.patch(path, json={"name": "x"})).status_code == 401
    assert (await business_client.patch(path, headers=auth(restricted_token), json={"name": "x"})).status_code == 403
    assert (await business_client.patch(f"/api/v1/workforce/legal-entities/{uuid4()}", headers=auth(admin_token), json={"name": "x"})).status_code == 404
    for data in ({"name": None}, {"code": "  "}, {"country_code": None}, {"effective_from": None},
                 {"effective_to": "2019-01-01"}, {"status": "inactive"}, {"name": " "}):
        result = await business_client.patch(path, headers=auth(admin_token), json=data)
        assert result.status_code == 422, result.text
    second = await create(business_client, admin_token)
    assert (await business_client.patch(path, headers=auth(admin_token), json={"code": second["code"]})).status_code == 409
    assert await db_session.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.object_id == UUID(item["id"]), AuditLog.action == "edit")) == 0
    changed = await business_client.patch(path, headers=auth(admin_token), json={
        "code": " LEGAL_CORRECTED ", "name": " 更正法人 ", "registered_name": "注册名称", "country_code": "HK",
        "registration_number": "123", "effective_from": "2021-01-01", "effective_to": None,
    })
    assert changed.status_code == 200, changed.text
    assert changed.json()["code"] == "LEGAL_CORRECTED"
    assert changed.json()["name"] == "更正法人"
    audit = await db_session.scalar(select(AuditLog).where(AuditLog.object_id == UUID(item["id"]), AuditLog.action == "edit"))
    assert audit.before_payload["code"] == item["code"]
    assert audit.after_payload["code"] == "LEGAL_CORRECTED"
    assert audit.actor_id and audit.trace_id and audit.reason


async def test_history_and_future_edit(business_client, admin_token):
    old = await create(business_client, admin_token, effective_to="2021-01-01")
    assert (await business_client.patch(f"/api/v1/workforce/legal-entities/{old['id']}", headers=auth(admin_token), json={"name": "不可更正"})).status_code == 409
    future = await create(business_client, admin_token, effective_from="2090-01-01")
    assert (await business_client.patch(f"/api/v1/workforce/legal-entities/{future['id']}", headers=auth(admin_token), json={"country_code": "SG"})).status_code == 200


@pytest.mark.parametrize("invalid", [{"name": " "}, {"effective_to": "2019-01-01"}, {"status": "inactive"}])
async def test_create_rejects_invalid_fields(business_client, admin_token, invalid):
    response = await business_client.post("/api/v1/workforce/legal-entities", headers=auth(admin_token), json={
        "code": "SYNTHETIC", "name": "合成法人", "country_code": "CN", "effective_from": "2020-01-01", **invalid,
    })
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("kind", ["fk", "hr", "org", "import"])
@pytest.mark.parametrize("offset", [-365, 0, 365])
async def test_references_protect_all_periods(business_client, admin_token, db_session, kind, offset):
    item = await create(business_client, admin_token)
    entity_id = UUID(item["id"])
    day = date.today() + timedelta(days=offset)
    if kind in {"fk", "org"}:
        organization = Organization(code=f"SYN_{uuid4().hex[:12]}")
        db_session.add(organization)
        await db_session.flush()
        if kind == "fk":
            db_session.add(OrganizationLegalEntity(organization_id=organization.id, legal_entity_id=entity_id,
                effective_from=day, effective_to=day, version=1))
        else:
            db_session.add(OrganizationEvent(organization_id=organization.id, event_type="VERSION_CHANGE",
                effective_date=day, status="planned", payload={"legal_entity_ids": [item["id"]]},
                expected_version=1, idempotency_key=uuid4(), change_reason="synthetic"))
    elif kind == "hr":
        db_session.add(HrEvent(event_number=uuid4().hex, event_type="CONTRACT_AMENDMENT", object_type="contract",
            object_id=uuid4(), effective_date=day, status="planned", source="api", reason="synthetic",
            planned_payload={"nested": {"contract_legal_entity_id": item["id"]}}))
    else:
        actor = await db_session.scalar(select(UserAccount.id).where(UserAccount.username == "synthetic-admin"))
        batch = ImportBatch(entity_type="employment", source_system="synthetic", source_table="synthetic",
            idempotency_key=uuid4(), request_checksum="x" * 64, status="validated", created_by=actor)
        db_session.add(batch)
        await db_session.flush()
        db_session.add(ImportBatchRow(batch_id=batch.id, row_number=1, source_record_id="synthetic", source_checksum="x" * 64,
            status="valid", payload={"legal_entity_code": item["code"], "effective_from": day.isoformat()}))
    await db_session.flush()
    path = f"/api/v1/workforce/legal-entities/{item['id']}"
    for field, value in {"code": "BLOCKED", "country_code": "HK", "registration_number": "123", "effective_from": "2022-01-01", "effective_to": "2090-01-01"}.items():
        response = await business_client.patch(path, headers=auth(admin_token), json={field: value})
        assert response.status_code == 409, response.text
    renamed = await business_client.patch(path, headers=auth(admin_token), json={"name": "更正名称", "registered_name": "更正注册名称"})
    assert renamed.status_code == 200, renamed.text


async def test_pending_name_reference(business_client, admin_token, db_session):
    item = await create(business_client, admin_token)
    actor = await db_session.scalar(select(UserAccount.id).where(UserAccount.username == "synthetic-admin"))
    batch = ImportBatch(entity_type="employment", source_system="synthetic", source_table="synthetic",
        idempotency_key=uuid4(), request_checksum="x" * 64, status="validated", created_by=actor)
    db_session.add(batch)
    await db_session.flush()
    db_session.add(ImportBatchRow(batch_id=batch.id, row_number=1, source_record_id="synthetic", source_checksum="x" * 64,
        status="valid", payload={"legal_entity": item["name"]}))
    await db_session.flush()
    response = await business_client.patch(f"/api/v1/workforce/legal-entities/{item['id']}", headers=auth(admin_token), json={"name": "不可更名"})
    assert response.status_code == 409, response.text
    batch.status = "completed"
    await db_session.flush()
    response = await business_client.patch(f"/api/v1/workforce/legal-entities/{item['id']}", headers=auth(admin_token), json={"name": "允许更名"})
    assert response.status_code == 200, response.text


async def test_reference_shared_lock_blocks_editor_without_blocking_other_writers(test_engine):
    async with AsyncSession(test_engine) as writer, AsyncSession(test_engine) as second_writer, AsyncSession(test_engine) as editor:
        await lock_legal_entities(writer)
        await asyncio.wait_for(lock_legal_entities(second_writer), timeout=2)
        pending = asyncio.create_task(lock_legal_entities(editor, exclusive=True))
        try:
            await asyncio.sleep(0.05)
            assert not pending.done()
            await writer.rollback()
            assert not pending.done()
            await second_writer.rollback()
            await asyncio.wait_for(pending, timeout=2)
        finally:
            if not pending.done():
                pending.cancel()
            await editor.rollback()
