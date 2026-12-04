# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-FAMILY-20261201: encrypted optional fields and explicit boolean updates."""
import json
from datetime import timedelta
from uuid import UUID
from sqlalchemy import select
from hris.core.business_calendar import business_date
from hris.core.config import get_settings
from hris.modules.workforce.models import Person, FamilyMember, AuditLog
from .test_personnel_record_api import _configure_synthetic_keys


async def test_emergency_contacts_are_current_owned_family_members_only(
    business_client, db_session, admin_token, restricted_token, monkeypatch,
):
    _configure_synthetic_keys(monkeypatch)
    try:
        owners = [Person(legal_name=name, display_name=name) for name in ("Owner A", "Owner B")]
        db_session.add_all(owners)
        await db_session.flush()
        api = business_client
        a, b = (f"/api/v1/workforce/persons/{p.id}" for p in owners)
        headers = {"Authorization": f"Bearer {admin_token}"}
        today = business_date()
        payload = {"name":"Test member", "relationship_code":"SPOUSE", "change_reason":"test",
                   "effective_from": str(today), "effective_to": str(today)}
        member = await api.post(a+"/family-members", headers=headers, json=payload)
        assert member.status_code == 201, member.text
        mid = member.json()["id"]
        mark = {"family_member_id":mid,"change_reason":"select family"}
        path = a+"/emergency-contacts"
        assert (await api.post(path, headers=headers, json={**mark,"name":"Different"})).status_code == 422
        assert (await api.post(path, headers=headers, json={"name":"Friend","phone":"123456"})).status_code == 422
        assert (await api.post(b+"/emergency-contacts", headers=headers, json=mark)).status_code == 404
        assert (await api.post(path, headers={"Authorization":f"Bearer {restricted_token}"}, json=mark)).status_code == 403
        for day in (today-timedelta(days=1), today+timedelta(days=1)):
            other = await api.post(a+"/family-members", headers=headers,
                json={**payload, "effective_from":str(day), "effective_to":str(day)})
            assert other.status_code == 201
            assert (await api.post(path, headers=headers,
                json={**mark, "family_member_id":other.json()["id"]})).status_code == 422
        for _ in range(2):
            result = await api.post(path, headers=headers, json=mark)
            assert result.status_code == 201, result.text
            assert result.json()["id"] == mid and result.json()["record_type"] == "family_member"
        await api.patch(a+"/family-members/"+mid, headers=headers, json={"phone":"13900001234","change_reason":"test"})
        result = (await api.get(path, headers=headers)).json()
        assert len(result) == 1 and result[0]["id"] == mid and result[0]["masked_phone"] == "***"
        cleared = await api.patch(a+"/family-members/"+mid, headers=headers,
            json={"is_emergency_contact":False,"change_reason":"remove designation only"})
        assert cleared.status_code == 200 and cleared.json()["id"] == mid
        assert (await api.get(path, headers=headers)).json() == []
        assert any(row["id"] == mid for row in (await api.get(a+"/family-members", headers=headers)).json())
    finally:
        get_settings.cache_clear()


async def test_family_details_lifecycle(business_client, db_session, admin_token, restricted_token, monkeypatch):
    _configure_synthetic_keys(monkeypatch)
    try:
        person = Person(legal_name="Synthetic family owner", display_name="Synthetic")
        db_session.add(person); await db_session.flush()
        base = f"/api/v1/workforce/persons/{person.id}"
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {"name": "Synthetic Relative", "relationship_code": "SPOUSE", "effective_from": "2020-01-01", "change_reason": "Synthetic"}
        created = await business_client.post(f"{base}/family-members", headers=headers, json=payload)
        assert created.status_code == 201, created.text
        record_id = created.json()["id"]
        assert created.json()["is_emergency_contact"] is False
        assert all(created.json()[f"masked_{field}"] is None for field in ("phone", "occupation", "notes"))
        fields = {"phone": "+86 13900001234", "occupation": "Synthetic profession", "notes": "Private family note"}
        updated = await business_client.patch(f"{base}/family-members/{record_id}", headers=headers,
            json={**fields, "is_emergency_contact": True, "change_reason": "Synthetic update"})
        assert updated.status_code == 200, updated.text
        assert updated.json()["is_emergency_contact"] is True
        record = await db_session.get(FamilyMember, UUID(record_id))
        for field, value in fields.items():
            assert updated.json()[f"masked_{field}"] == "***"
            assert value not in updated.text
            assert value.encode() not in getattr(record, f"{field}_ciphertext")
            reveal = await business_client.post(f"{base}/sensitive-values/family_member/{record_id}/{field}/reveal",
                headers=headers, json={"reason": "Synthetic reveal"})
            assert reveal.status_code == 200 and reveal.json()["value"] == value
        assert (await business_client.get(f"{base}/family-members",
            headers={"Authorization": f"Bearer {restricted_token}"})).status_code == 403
        assert (await business_client.patch(f"{base}/family-members/{record_id}", headers=headers,
            json={"is_emergency_contact": None, "change_reason": "Synthetic"})).status_code == 422
        cleared = await business_client.patch(f"{base}/family-members/{record_id}", headers=headers,
            json={"phone": None, "occupation": None, "notes": None, "is_emergency_contact": False, "change_reason": "Clear optional data"})
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["is_emergency_contact"] is False
        for field in fields:
            assert cleared.json()[f"masked_{field}"] is None
            assert (await business_client.post(f"{base}/sensitive-values/family_member/{record_id}/{field}/reveal",
                headers=headers, json={"reason": "Synthetic"})).status_code == 409
        logs = (await db_session.scalars(select(AuditLog).where(AuditLog.object_id == UUID(record_id)))).all()
        audit_text = json.dumps([log.after_payload for log in logs])
        assert all(value not in audit_text for value in fields.values())
    finally:
        get_settings.cache_clear()
