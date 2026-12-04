# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""EMP-IMPORT-20261130: synthetic-only atomic initialization regressions."""
import csv
import io
import json
from base64 import urlsafe_b64encode
from datetime import date
import pytest
from sqlalchemy import select, func
from hris.modules.workforce.models import Organization, OrganizationType, OrganizationVersion, LegalEntity, JobCatalog, JobCatalogVersion, Person, Employment, EmploymentAssignment, EmploymentLegalEntityRelation, PersonContact, PersonDocument
from hris.modules.platform.models import DataDictionary, DataDictionaryItem, NumberSequence
from hris.modules.workforce.models import JobDimension, JobDimensionVersion
from hris.modules.workforce.extended_service import ExtendedWorkforceService
from hris.core.errors import ApiError
from uuid import uuid4
from hris.core.config import get_settings
from hris.modules.workforce.models import AuditLog

PATH = "/api/v1/employee-import"


def content(rows):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def row(**changes):
    return dict(employee_number="989001", legal_name="合成人员", organization="IMPORTORG", job="IMPORTJOB", legal_entity="IMPORTLEGAL", employee_type="REGULAR", employment_status="active", hire_date="2026-01-01", effective_from="2026-01-01", **changes)


async def seed(db):
    organization = Organization(code="IMPORTORG")
    kind = OrganizationType(code="IMPORTTYPE", name="合成类型")
    legal = LegalEntity(code="IMPORTLEGAL", name="合成法人", country_code="CN", effective_from=date(2020,1,1))
    job = JobCatalog(code="IMPORTJOB", name="合成职位", effective_from=date(2020,1,1))
    dictionary = await db.scalar(select(DataDictionary).where(DataDictionary.code == "EMPLOYEE_TYPE"))
    if dictionary is None:
        dictionary = DataDictionary(code="EMPLOYEE_TYPE", name="员工类型", is_active=True)
        db.add(dictionary)
    db.add_all([organization, kind, legal, job])
    await db.flush()
    item = await db.scalar(select(DataDictionaryItem).where(DataDictionaryItem.dictionary_id == dictionary.id, DataDictionaryItem.code == "REGULAR"))
    if item is None:
        db.add(DataDictionaryItem(dictionary_id=dictionary.id, code="REGULAR", name="正式员工"))
    db.add_all([OrganizationVersion(organization_id=organization.id, organization_type_id=kind.id, name="合成部门", effective_from=date(2020,1,1)),
        JobCatalogVersion(job_id=job.id, version=1, name="合成职位", effective_from=date(2020,1,1), change_reason="合成测试")])
    await db.flush()


async def test_preview_commit_and_repeat(business_client, db_session, admin_token):
    await seed(db_session)
    headers = {"Authorization": f"Bearer {admin_token}"}
    payload = content([row(nickname="synthetic", first_work_date="2020-01-01", notes="合成备注")])
    sequence_before = (await db_session.execute(select(NumberSequence.code, NumberSequence.current_value))).all()
    audit_before = await db_session.scalar(select(func.count()).select_from(AuditLog))
    preview = await business_client.post(PATH+"/import", headers=headers, content=payload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["errors"] == [], preview.text
    assert not preview.json()["committed"]
    assert await db_session.scalar(select(Person.id).where(Person.employee_number=="989001")) is None
    assert (await db_session.execute(select(NumberSequence.code, NumberSequence.current_value))).all() == sequence_before
    assert await db_session.scalar(select(func.count()).select_from(AuditLog)) == audit_before
    commit = await business_client.post(PATH+"/import?dry_run=false", headers=headers, content=payload)
    assert commit.json()["committed"], commit.text
    person = await db_session.scalar(select(Person).where(Person.employee_number=="989001"))
    assert person.nickname == "synthetic" and person.display_name == "合成人员"
    employment = await db_session.scalar(select(Employment).where(Employment.person_id==person.id))
    assert employment.status == "active"
    assert await db_session.scalar(select(func.count()).select_from(EmploymentLegalEntityRelation).where(EmploymentLegalEntityRelation.employment_id==employment.id)) == 4
    repeated = await business_client.post(PATH+"/import?dry_run=false", headers=headers, content=payload)
    assert not repeated.json()["committed"] and repeated.json()["errors"]


async def test_one_bad_row_rolls_back_batch(business_client, db_session, admin_token):
    await seed(db_session)
    good = row()
    bad = {**good, "employee_number":"989002", "organization":"MISSING"}
    response = await business_client.post(PATH+"/import?dry_run=false", headers={"Authorization":f"Bearer {admin_token}"}, content=content([good,bad]))
    assert response.status_code == 200, response.text
    assert not response.json()["committed"] and response.json()["errors"][0]["row"] == 3
    assert await db_session.scalar(select(Person.id).where(Person.employee_number.in_(["989001","989002"]))) is None


async def test_permission_and_template(business_client, admin_token, restricted_token):
    assert (await business_client.get(PATH+"/template")).status_code == 401
    assert (await business_client.post(PATH+"/import", headers={"Authorization":f"Bearer {restricted_token}"}, content=b"invalid")).status_code == 403
    response = await business_client.get(PATH+"/template", headers={"Authorization":f"Bearer {admin_token}"})
    assert response.status_code == 200 and response.content.startswith(b"PK")
    assert response.headers["cache-control"] == "no-store"


async def test_excel_template_dynamic_options_and_roundtrip(business_client, db_session, admin_token):
    from openpyxl import load_workbook
    from hris.modules.workforce.employee_import_codec import HEADERS
    await seed(db_session)
    headers = {"Authorization": f"Bearer {admin_token}"}
    response = await business_client.get(PATH+"/template", headers=headers)
    assert response.status_code == 200, response.text
    book = load_workbook(io.BytesIO(response.content))
    assert book["下拉选项"].cell(1, 3).value == "IMPORTORG"
    assert book["下拉选项"].cell(1, 4).value == "IMPORTJOB"
    sheet = book["员工导入"]
    values = row()
    for column, (_, key) in enumerate(HEADERS, 1):
        sheet.cell(2, column, values.get(key, ""))
    output = io.BytesIO()
    book.save(output)
    book.close()
    result = await business_client.post(PATH+"/import", headers=headers, content=output.getvalue())
    assert result.status_code == 200, result.text
    assert result.json()["valid"] == 1, result.text
    assert not result.json()["committed"]
    version = await db_session.scalar(select(JobCatalogVersion).join(JobCatalog).where(JobCatalog.code == "IMPORTJOB"))
    version.status = "inactive"
    await db_session.flush()
    refreshed = await business_client.get(PATH+"/template", headers=headers)
    book = load_workbook(io.BytesIO(refreshed.content))
    assert book["下拉选项"].cell(1, 4).value is None
    book.close()


@pytest.mark.parametrize("field,value", [("employee_number","0000001"),("employment_status","terminated"),("is_primary","false"),("level","P7"),("passport_number","SYNTHETIC")])
async def test_invalid_rows(business_client, db_session, admin_token, field, value):
    await seed(db_session)
    data = {**row(), field:value}
    response = await business_client.post(PATH+"/import", headers={"Authorization":f"Bearer {admin_token}"}, content=content([data]))
    assert response.status_code == 200, response.text
    assert response.json()["valid"] == 0 and not response.json()["committed"]


async def test_sensitive_encryption_and_identity_dedup(business_client, db_session, admin_token, monkeypatch):
    await seed(db_session)
    monkeypatch.setenv("COREHR_PERSONNEL_ENCRYPTION_KEYS", json.dumps({"synthetic-v1":urlsafe_b64encode(bytes(range(32))).decode()}))
    monkeypatch.setenv("COREHR_PERSONNEL_ACTIVE_KEY_VERSION", "synthetic-v1")
    monkeypatch.setenv("COREHR_PERSONNEL_SEARCH_KEY", urlsafe_b64encode(bytes(reversed(range(32)))).decode())
    get_settings.cache_clear()
    try:
        data = row(national_id="110101199001010010", phone="13900000000")
        headers = {"Authorization":f"Bearer {admin_token}"}
        response = await business_client.post(PATH+"/import?dry_run=false", headers=headers, content=content([data]))
        assert response.json()["committed"], response.text
        person = await db_session.scalar(select(Person).where(Person.employee_number=="989001"))
        document = await db_session.scalar(select(PersonDocument).where(PersonDocument.person_id==person.id))
        assert document.verification_status == "unverified"
        assert data["national_id"].encode() not in document.document_number_ciphertext
        contact = await db_session.scalar(select(PersonContact).where(PersonContact.person_id==person.id))
        assert data["phone"].encode() not in contact.contact_value_ciphertext
        audits = (await db_session.scalars(select(AuditLog))).all()
        assert all(data["national_id"] not in json.dumps(a.after_payload) and data["phone"] not in json.dumps(a.after_payload) for a in audits)
        duplicate = await business_client.post(PATH+"/import?dry_run=false", headers=headers, content=content([{**data,"employee_number":"989002"}]))
        assert not duplicate.json()["committed"] and "其他人员" in duplicate.text
        assert await db_session.scalar(select(Person.id).where(Person.employee_number=="989002")) is None
    finally:
        get_settings.cache_clear()


async def test_terminated_closes_all_relations(business_client, db_session, admin_token):
    await seed(db_session)
    data = {**row(), "employment_status":"terminated", "end_date":"2026-02-01"}
    response = await business_client.post(PATH+"/import?dry_run=false", headers={"Authorization":f"Bearer {admin_token}"}, content=content([data]))
    assert response.json()["committed"], response.text
    person = await db_session.scalar(select(Person).where(Person.employee_number=="989001"))
    employment = await db_session.scalar(select(Employment).where(Employment.person_id==person.id))
    assignment = await db_session.scalar(select(EmploymentAssignment).where(EmploymentAssignment.employment_id==employment.id))
    assert employment.status == "terminated" and assignment.effective_to == date(2026,2,1)
    relations = (await db_session.scalars(select(EmploymentLegalEntityRelation).where(EmploymentLegalEntityRelation.employment_id==employment.id))).all()
    assert len(relations)==4 and all(item.effective_to==date(2026,2,1) for item in relations)


@pytest.mark.parametrize("phone", ["abc", "+", "139AB000000", "123"])
async def test_invalid_phone_is_row_error(business_client, db_session, admin_token, phone):
    await seed(db_session)
    response = await business_client.post(PATH+"/import", headers={"Authorization":f"Bearer {admin_token}"}, content=content([row(phone=phone)]))
    assert response.status_code==200 and response.json()["errors"][0]["field"]=="phone", response.text
    assert response.json()["valid"]==0


@pytest.mark.parametrize("value", ["", "2026-02-30"])
async def test_date_error_is_readable(business_client, db_session, admin_token, value):
    await seed(db_session)
    response = await business_client.post(PATH+"/import", headers={"Authorization":f"Bearer {admin_token}"}, content=content([{**row(), "hire_date":value}]))
    assert response.json()["errors"][0]["field"] == "hire_date"
    assert "日期" in response.json()["errors"][0]["message"]


@pytest.mark.parametrize("mode", ["disabled_code", "ambiguous_name"])
async def test_employee_type_resolution_never_guesses(business_client, db_session, admin_token, mode):
    await seed(db_session)
    dictionary = await db_session.scalar(select(DataDictionary).where(DataDictionary.code=="EMPLOYEE_TYPE"))
    regular = await db_session.scalar(select(DataDictionaryItem).where(DataDictionaryItem.dictionary_id==dictionary.id, DataDictionaryItem.code=="REGULAR"))
    if mode=="disabled_code":
        regular.is_active=False
        name="REGULAR"
        value="REGULAR"
    else:
        name=regular.name
        value=name
    db_session.add(DataDictionaryItem(dictionary_id=dictionary.id, code="ANOTHER", name=name, is_active=True))
    await db_session.flush()
    response = await business_client.post(PATH+"/import", headers={"Authorization":f"Bearer {admin_token}"}, content=content([{**row(), "employee_type":value}]))
    assert response.json()["errors"][0]["field"] == "employee_type", response.text


async def test_grade_range_archive_and_reference_protection(business_client, db_session, admin_token):
    await seed(db_session)
    level=JobDimension(dimension_type="LEVEL",code="IMPORTL")
    grades=[JobDimension(dimension_type="GRADE",code=f"IMPORTG{i}") for i in range(1,4)]
    db_session.add_all([level,*grades])
    await db_session.flush()
    for rank,dimension in enumerate([level,*grades]):
        db_session.add(JobDimensionVersion(dimension_id=dimension.id, version=1, name=dimension.code, sort_order=rank, effective_from=date(2020,1,1), change_reason="合成"))
    job=await db_session.scalar(select(JobCatalog).where(JobCatalog.code=="IMPORTJOB"))
    version=await db_session.scalar(select(JobCatalogVersion).where(JobCatalogVersion.job_id==job.id))
    version.grade_ranges=[{"level_code":"IMPORTL","grade_min_code":"IMPORTG1","grade_max_code":"IMPORTG2"}]
    await db_session.flush()
    headers={"Authorization":f"Bearer {admin_token}"}
    denied=await business_client.post(PATH+"/import",headers=headers,content=content([row(level="IMPORTL",grade="IMPORTG3")]))
    assert denied.json()["errors"][0]["field"]=="grade", denied.text
    accepted=await business_client.post(PATH+"/import?dry_run=false",headers=headers,content=content([row(level="IMPORTL",grade="IMPORTG2")]))
    assert accepted.json()["committed"], accepted.text
    person=await db_session.scalar(select(Person).where(Person.employee_number=="989001"))
    archive=await business_client.get(f"/api/v1/workforce/persons/{person.id}",headers=headers)
    assert archive.json()["assignments"][0]["level_code"]=="IMPORTL", archive.text
    assert archive.json()["assignments"][0]["grade_code"]=="IMPORTG2"
    # Remove the job's range to isolate the employee-assignment reference.
    version=await db_session.get(JobCatalogVersion,version.id)
    version.grade_ranges=[]
    await db_session.flush()
    svc=ExtendedWorkforceService(db_session,actor_id=uuid4(),trace_id="synthetic-reference")
    for at in (date(2026,1,1),date.min):
        with pytest.raises(ApiError,match="") as exc:
            await svc._check_dimension_references(grades[1],at)
        assert exc.value.code=="JOB_DIMENSION_REFERENCED"
