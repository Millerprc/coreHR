# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from uuid import uuid4


async def test_dimension_edit_code_audit_conflict_and_reference_guard(business_client, admin_token, restricted_token, db_session):
    from sqlalchemy import select
    from hris.modules.workforce.models import AuditLog
    h = {"Authorization": f"Bearer {admin_token}"}
    endpoint = "/api/v1/workforce/job-dimensions"
    base = {"dimension_type": "DUTY", "code": "OLD", "name": "Old", "effective_from": "2020-01-01", "change_reason": "test"}
    created = await business_client.post(endpoint, headers=h, json=base)
    assert created.status_code == 201, created.text
    row = created.json()
    body = dict(code="NEW", name="Edited", effective_from=row["effective_from"], target_version=1, edit_token=row["edit_token"])
    denied = await business_client.patch(f"{endpoint}/{row['id']}", headers={"Authorization": f"Bearer {restricted_token}"}, json=body)
    assert denied.status_code == 403
    edited = await business_client.patch(f"{endpoint}/{row['id']}", headers=h, json=body)
    assert edited.status_code == 200, edited.text
    assert edited.json()["code"] == "NEW"
    assert edited.json()["version"] == 1
    stale = await business_client.patch(f"{endpoint}/{row['id']}", headers=h, json=body)
    assert stale.status_code == 409
    for kind, code in (("LEVEL", "P7"), ("GRADE", "MID")):
        response = await business_client.post(endpoint, headers=h, json={**base, "dimension_type": kind, "code": code})
        assert response.status_code == 201, response.text
    for kind, parent in (("FAMILY", None), ("CATEGORY", "FAMILY"), ("SUBCATEGORY", "CATEGORY")):
        response = await business_client.post(endpoint, headers=h, json={**base, "dimension_type": kind, "code": kind, "parent_dimension_type": parent, "parent_dimension_code": parent})
        assert response.status_code == 201, response.text
    job = await business_client.post("/api/v1/workforce/jobs", headers=h, json={"code": "J", "name": "J", "duty_code": "NEW", "subclass_code": "SUBCATEGORY", "grade_ranges": [{"level_code": "P7", "grade_min_code": "MID", "grade_max_code": "MID"}], "effective_from": "2020-01-01", "change_reason": "test"})
    assert job.status_code == 201, job.text
    job_row = job.json()
    job_fields = {key: value for key, value in job_row.items() if key in {"code", "name", "duty_code", "subclass_code", "grade_ranges", "level_code", "grade_code", "class_code", "sequence_code", "status", "effective_from", "effective_to", "source_job_id", "notes", "attributes", "edit_token"}}
    job_fields.update(code="J_NEW", target_version=1)
    job_edited = await business_client.patch(f"/api/v1/workforce/jobs/{job_row['id']}", headers=h, json=job_fields)
    assert job_edited.status_code == 200, job_edited.text
    assert job_edited.json()["code"] == "J_NEW"
    stale_job = await business_client.patch(f"/api/v1/workforce/jobs/{job_row['id']}", headers=h, json=job_fields)
    assert stale_job.status_code == 409
    from datetime import date
    from uuid import UUID
    from hris.modules.workforce.models import HrEvent
    db_session.add(HrEvent(event_number="SYNTHETIC_JOB_REFERENCE", event_type="TRANSFER", object_type="person", object_id=UUID(job_row["id"]), effective_date=date.today(), status="draft", source="test", reason="test", planned_payload={"assignment": {"job_id": job_row["id"]}}))
    await db_session.flush()
    job_fields.update(code="J_BLOCKED", edit_token=job_edited.json()["edit_token"])
    rejected_job = await business_client.patch(f"/api/v1/workforce/jobs/{job_row['id']}", headers=h, json=job_fields)
    assert rejected_job.status_code == 409, rejected_job.text
    job_fields.update(code="J_NEW", name="Display rename")
    job_renamed = await business_client.patch(f"/api/v1/workforce/jobs/{job_row['id']}", headers=h, json=job_fields)
    assert job_renamed.status_code == 200, job_renamed.text
    body.update(edit_token=edited.json()["edit_token"], code="NEWER")
    blocked = await business_client.patch(f"{endpoint}/{row['id']}", headers=h, json=body)
    assert blocked.status_code == 409, blocked.text
    body.update(code="NEW", name="Display name", notes="note")
    renamed = await business_client.patch(f"{endpoint}/{row['id']}", headers=h, json=body)
    assert renamed.status_code == 200, renamed.text
    audit = (await db_session.scalars(select(AuditLog).where(AuditLog.object_type == "job_dimension", AuditLog.action == "edit"))).all()
    assert len(audit) == 2


async def test_historical_dimension_cannot_be_edited(business_client, admin_token):
    h = {"Authorization": f"Bearer {admin_token}"}
    endpoint = "/api/v1/workforce/job-dimensions"
    row = (await business_client.post(endpoint, headers=h, json={"dimension_type": "DUTY", "code": "HISTORY", "name": "Old", "effective_from": "2010-01-01", "effective_to": "2011-01-01", "change_reason": "test"})).json()
    response = await business_client.patch(f"{endpoint}/{row['id']}", headers=h, json=dict(code="NEW", name="New", effective_from=row["effective_from"], effective_to=row["effective_to"], target_version=1, edit_token=row["edit_token"]))
    assert response.status_code == 409, response.text
    assert response.json()["code"] == "JOB_DIMENSION_HISTORY_READONLY"


async def test_all_six_dimension_types_support_direct_correction(business_client, admin_token):
    h = {"Authorization": f"Bearer {admin_token}"}
    endpoint = "/api/v1/workforce/job-dimensions"
    for kind, parent in (("DUTY", None), ("LEVEL", None), ("GRADE", None),
                         ("FAMILY", None), ("CATEGORY", "FAMILY"), ("SUBCATEGORY", "CATEGORY")):
        created = await business_client.post(endpoint, headers=h, json={
            "dimension_type": kind, "code": kind, "name": kind,
            "effective_from": "2090-01-01", "change_reason": "test",
            "parent_dimension_type": parent, "parent_dimension_code": parent,
        })
        assert created.status_code == 201, created.text
        row = created.json()
        body = {"code": kind, "name": f"Corrected {kind}",
                "effective_from": row["effective_from"], "target_version": 1,
                "edit_token": row["edit_token"], "parent_dimension_type": parent,
                "parent_dimension_code": parent}
        edited = await business_client.patch(f"{endpoint}/{row['id']}", headers=h, json=body)
        assert edited.status_code == 200, edited.text
        assert edited.json()["version"] == 1
        assert edited.json()["name"] == f"Corrected {kind}"
        body.update(effective_from="2090-02-01", edit_token=edited.json()["edit_token"])
        period_edit = await business_client.patch(f"{endpoint}/{row['id']}", headers=h, json=body)
        assert period_edit.status_code == 422
        assert period_edit.json()["code"] == "JOB_DIMENSION_EDIT_PERIOD_FIXED"


async def test_validated_dimension_version_import_protects_code(business_client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    endpoint = "/api/v1/workforce/job-dimensions"
    created = await business_client.post(endpoint, headers=headers, json={
        "dimension_type": "LEVEL", "code": "IMPORT_LEVEL", "name": "合成职级",
        "effective_from": "2026-01-01", "change_reason": "synthetic",
    })
    assert created.status_code == 201, created.text
    item = created.json()
    validated = await business_client.post("/api/v1/governance/import-batches/validate", headers=headers, json={
        "entity_type": "job_dimension_version", "source_system": "synthetic", "source_table": "dimension_edit_ref",
        "idempotency_key": str(uuid4()), "rows": [{"source_record_id": "level", "data": {
            "dimension_type": "LEVEL", "dimension_code": "IMPORT_LEVEL", "dimension_name": "未来职级",
            "effective_from": "2090-01-01", "change_reason": "synthetic",
        }}],
    })
    assert validated.status_code == 201, validated.text
    assert validated.json()["valid_rows"] == 1
    blocked = await business_client.patch(f"{endpoint}/{item['id']}", headers=headers, json={
        "code": "RENAMED", "name": item["name"], "target_version": 1,
        "effective_from": item["effective_from"], "edit_token": item["edit_token"],
    })
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "JOB_DIMENSION_REFERENCED"
    executed = await business_client.post(f"/api/v1/governance/import-batches/{validated.json()['id']}/execute", headers=headers, json={"reason": "synthetic"})
    assert executed.status_code == 200, executed.text
    assert executed.json()["imported_rows"] == 1


async def test_validated_job_version_import_protects_code(business_client, admin_token):
    headers = {"Authorization": f"Bearer {admin_token}"}
    codes = {}
    for kind in ("LEVEL", "GRADE", "CLASS", "SEQUENCE"):
        code = f"IMPORT_{kind}"
        created = await business_client.post("/api/v1/workforce/job-dimensions", headers=headers, json={
            "dimension_type": kind, "code": code, "name": code,
            "effective_from": "2026-01-01", "change_reason": "synthetic",
        })
        assert created.status_code == 201, created.text
        codes[f"{kind.lower()}_code"] = code
    created = await business_client.post("/api/v1/workforce/jobs", headers=headers, json={
        **codes, "code": "IMPORT_JOB", "name": "合成职位", "effective_from": "2026-01-01", "change_reason": "synthetic",
    })
    assert created.status_code == 201, created.text
    item = created.json()
    validated = await business_client.post("/api/v1/governance/import-batches/validate", headers=headers, json={
        "entity_type": "job_version", "source_system": "synthetic", "source_table": "job_edit_ref",
        "idempotency_key": str(uuid4()), "rows": [{"source_record_id": "job", "data": {
            **codes, "job_code": "IMPORT_JOB", "job_name": "未来职位",
            "effective_from": "2090-01-01", "change_reason": "synthetic",
        }}],
    })
    assert validated.status_code == 201, validated.text
    assert validated.json()["valid_rows"] == 1
    blocked = await business_client.patch(f"/api/v1/workforce/jobs/{item['id']}", headers=headers, json={
        **codes, "code": "RENAMED", "name": item["name"], "target_version": 1,
        "effective_from": item["effective_from"], "edit_token": item["edit_token"],
    })
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["code"] == "JOB_REFERENCED"
    executed = await business_client.post(f"/api/v1/governance/import-batches/{validated.json()['id']}/execute", headers=headers, json={"reason": "synthetic"})
    assert executed.status_code == 200, executed.text
    assert executed.json()["imported_rows"] == 1


async def test_concurrent_position_note_protects_job_structure(business_client, admin_token, db_session):
    import json
    from datetime import date
    from hris.modules.workforce.models import Organization, OrganizationPersonRelation, Person

    headers = {"Authorization": f"Bearer {admin_token}"}
    for kind in ("LEVEL", "GRADE", "CLASS", "SEQUENCE"):
        created = await business_client.post("/api/v1/workforce/job-dimensions", headers=headers, json={
            "dimension_type": kind, "code": kind, "name": kind,
            "effective_from": "2026-01-01", "change_reason": "synthetic",
        })
        assert created.status_code == 201, created.text
    created = await business_client.post("/api/v1/workforce/jobs", headers=headers, json={
        "code": "NOTE_JOB", "name": "兼岗职位", "level_code": "LEVEL", "grade_code": "GRADE", "class_code": "CLASS", "sequence_code": "SEQUENCE",
        "effective_from": "2026-01-01", "change_reason": "synthetic",
    })
    assert created.status_code == 201, created.text
    item = created.json()
    person = Person(legal_name="合成人员", display_name="合成人员", status="active")
    organization = Organization(code="NOTE_ORG")
    db_session.add_all([person, organization])
    await db_session.flush()
    db_session.add(OrganizationPersonRelation(
        organization_id=organization.id, person_id=person.id, relation_type="concurrent",
        effective_from=date(2026, 1, 1), note=json.dumps({"v": 1, "job_id": item["id"]}),
    ))
    await db_session.flush()
    body = {"code": "RENAMED", "name": item["name"], "level_code": "LEVEL", "grade_code": "GRADE", "class_code": "CLASS", "sequence_code": "SEQUENCE",
            "target_version": 1, "effective_from": item["effective_from"], "edit_token": item["edit_token"]}
    blocked = await business_client.patch(f"/api/v1/workforce/jobs/{item['id']}", headers=headers, json=body)
    assert blocked.status_code == 409, blocked.text
    assert "兼岗" in blocked.json()["message"]
    body.update(code="NOTE_JOB", name="可更正名称")
    changed = await business_client.patch(f"/api/v1/workforce/jobs/{item['id']}", headers=headers, json=body)
    assert changed.status_code == 200, changed.text
