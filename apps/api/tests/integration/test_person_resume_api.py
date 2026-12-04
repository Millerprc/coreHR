# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-RESUME-20261201: encrypted resume additions retain legacy compatibility."""
from uuid import UUID
import json
import pytest
from sqlalchemy import select
from hris.core.config import get_settings
from hris.modules.workforce.models import Person, ProjectExperience, WorkExperience, EducationRecord, AuditLog
from .test_personnel_record_api import _configure_synthetic_keys


@pytest.mark.parametrize("path,kind,model,fields,description", [
    ("work-experiences", "work_experience", WorkExperience,
     {"employer_name": "Synthetic Employer", "job_title": "Engineer", "work_start_date": "2020-01-01"}, "job_description"),
    ("education-records", "education", EducationRecord,
     {"institution_name": "Synthetic School", "education_level_code": "BACHELOR", "major_name": "Engineering", "study_start_date": "2020-01-01"}, "education_description"),
    ("project-experiences", "project_experience", ProjectExperience,
     {"project_name": "Synthetic Project", "project_start_date": "2020-01-01"}, "project_responsibilities"),
])
async def test_resume_lifecycle(business_client, admin_token, restricted_token, db_session, monkeypatch, path, kind, model, fields, description):
    _configure_synthetic_keys(monkeypatch)
    try:
        person = Person(legal_name="Synthetic", display_name="Synthetic")
        other = Person(legal_name="Other", display_name="Other")
        db_session.add_all([person, other]); await db_session.flush()
        base = f"/api/v1/workforce/persons/{person.id}"
        headers = {"Authorization": f"Bearer {admin_token}"}
        payload = {**fields, description: "Confidential resume narrative", "effective_from": "2020-01-01", "change_reason": "Synthetic test"}
        for value in (None, "", "  ", "x"*3001):
            response = await business_client.post(f"{base}/{path}", headers=headers, json={**payload, description: value})
            assert response.status_code == 422, response.text
        omitted = {key: value for key, value in payload.items() if key != description}
        assert (await business_client.post(f"{base}/{path}", headers=headers, json=omitted)).status_code == 422
        created = await business_client.post(f"{base}/{path}", headers=headers, json=payload)
        assert created.status_code == 201, created.text
        record_id = created.json()["id"]
        assert created.json()[f"masked_{description}"] == "***"
        assert payload[description] not in created.text
        record = await db_session.get(model, UUID(record_id))
        assert payload[description].encode() not in getattr(record, f"{description}_ciphertext")
        assert (await business_client.get(f"{base}/{path}", headers={"Authorization": f"Bearer {restricted_token}"})).status_code == 403
        assert (await business_client.patch(f"/api/v1/workforce/persons/{other.id}/{path}/{record_id}", headers=headers,
            json={description: "changed", "change_reason": "Synthetic"})).status_code == 404
        reveal = await business_client.post(f"{base}/sensitive-values/{kind}/{record_id}/{description}/reveal", headers=headers, json={"reason": "Synthetic reveal"})
        assert reveal.status_code == 200 and payload[description] in reveal.text
        changed = await business_client.patch(f"{base}/{path}/{record_id}", headers=headers,
            json={description: "Changed confidential narrative", "change_reason": "Synthetic correction"})
        assert changed.status_code == 200, changed.text
        start_field = next(key for key in fields if key.endswith("start_date"))
        end_field = start_field.replace("start_date", "end_date")
        assert (await business_client.patch(f"{base}/{path}/{record_id}", headers=headers,
            json={end_field: "2010-01-01", "change_reason": "Synthetic"})).status_code == 422
        assert (await business_client.patch(f"{base}/{path}/{record_id}", headers=headers,
            json={description: None, "change_reason": "Synthetic"})).status_code == 422
        if kind != "project_experience":
            # Legacy rows with no new description remain editable when omitted.
            for suffix in ("key_version", "nonce", "ciphertext"):
                setattr(record, f"{description}_{suffix}", None)
            setattr(record, f"masked_{description}", None)
            await db_session.flush()
            updated = await business_client.patch(f"{base}/{path}/{record_id}", headers=headers,
                json={"effective_to": "2030-01-01", "change_reason": "Legacy correction"})
            assert updated.status_code == 200 and updated.json()[f"masked_{description}"] is None
        expired = await business_client.post(f"{base}/records/{kind}/{record_id}/expire", headers=headers,
            json={"effective_to": "2026-01-01", "reason": "Synthetic expiration"})
        assert expired.status_code == 200, expired.text
        audits = (await db_session.scalars(select(AuditLog).where(AuditLog.object_id == UUID(record_id)))).all()
        audit_text = json.dumps([audit.after_payload for audit in audits])
        assert "Confidential resume narrative" not in audit_text
        assert "Changed confidential narrative" not in audit_text
    finally:
        get_settings.cache_clear()
