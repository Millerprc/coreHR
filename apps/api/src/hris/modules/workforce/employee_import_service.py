# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""EMP-IMPORT-20261130: initialize only; preview and commit share an atomic path."""
from datetime import date, datetime
import re
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo
from pydantic import ValidationError
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession
from hris.core.config import get_settings
from hris.core.errors import ApiError
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workforce.employee_import_schemas import EmployeeImportError, EmployeeImportResult, EmployeeImportRow
from hris.modules.workforce.extended_schemas import EmploymentAssignmentCreate, PersonCreate
from hris.modules.workforce.extended_service import ExtendedWorkforceService
from hris.modules.workforce.models import Employment, EmploymentLegalEntityRelation, JobCatalog, JobCatalogVersion, JobDimension, JobDimensionVersion, LegalEntity, Organization, OrganizationVersion, PersonDocument
from hris.modules.workforce.personnel_schemas import PersonContactCreate, PersonDocumentCreate
from hris.modules.workforce.personnel_service import PersonnelService


class RowFailure(Exception):
    def __init__(self, field: str, message: str):
        self.field, self.message = field, message


def fail(field: str, message: str) -> None:
    raise RowFailure(field, message)


async def resolve(db: AsyncSession, model: Any, version: Any, foreign_key: Any, value: str, at: date, field: str, kind: str | None = None) -> Any:
    query = select(model, version).join(version, foreign_key == model.id).where(version.effective_from <= at, or_(version.effective_to.is_(None), version.effective_to >= at))
    if kind:
        query = query.where(model.dimension_type == kind)
    identity = select(model.id).where(model.code == value)
    if kind:
        identity = identity.where(model.dimension_type == kind)
    code_exists = await db.scalar(identity.limit(1))
    matches = list((await db.execute(query.where(model.code == value))).all())
    if not code_exists:
        matches = list((await db.execute(query.where(version.name == value))).all())
    if len(matches) != 1 or matches[0][1].status != "active":
        fail(field, "编号或名称不存在、重名，或在生效日期未启用；请核对基础资料并优先填写编号")
    return matches[0]


async def create_row(row: EmployeeImportRow, db: AsyncSession, service: ExtendedWorkforceService, sensitive: PersonnelService) -> None:
    today = datetime.now(ZoneInfo(get_settings().business_timezone)).date()
    if row.effective_from < row.hire_date:
        fail("effective_from", "任职生效日期不能早于入职日期")
    if row.employment_status == "active" and row.hire_date > today:
        fail("hire_date", "在职员工的入职日期不能晚于今天")
    if row.employment_status == "terminated":
        if row.end_date is None or row.end_date < row.effective_from or row.end_date > today:
            fail("end_date", "离职员工须填写离职日期，且不早于任职生效日、不晚于今天")
    elif row.end_date is not None:
        fail("end_date", "非离职员工不能填写离职日期")
    if row.birth_date and row.birth_date >= row.hire_date:
        fail("birth_date", "出生日期必须早于入职日期")
    if row.first_work_date and (row.first_work_date > row.hire_date or (row.birth_date and row.first_work_date <= row.birth_date)):
        fail("first_work_date", "参加工作时间须晚于出生日期且不晚于本次入职日期")
    if bool(row.level) != bool(row.grade):
        fail("grade", "职级和职等须同时填写或同时留空")
    if row.passport_number and not row.passport_country:
        fail("passport_country", "填写护照时必须填写签发国家代码")
    if row.phone and (not re.fullmatch(r"\+?[0-9 ()-]+", row.phone) or not 7 <= len(re.sub(r"[^0-9]", "", row.phone)) <= 15):
        fail("phone", "手机号码须含7至15位数字，可含开头加号、空格、括号或连字符，不可含字母")
    organization, _ = await resolve(db, Organization, OrganizationVersion, OrganizationVersion.organization_id, row.organization, row.effective_from, "organization")
    job, job_version = await resolve(db, JobCatalog, JobCatalogVersion, JobCatalogVersion.job_id, row.job, row.effective_from, "job")
    legal = list((await db.scalars(select(LegalEntity).where(LegalEntity.code == row.legal_entity))).all())
    if not legal:
        legal = list((await db.scalars(select(LegalEntity).where(LegalEntity.name == row.legal_entity))).all())
    if len(legal) != 1 or legal[0].status != "active" or legal[0].effective_from > row.hire_date or (legal[0].effective_to and legal[0].effective_to < (row.end_date or row.effective_from)):
        fail("legal_entity", "劳动关系法人不存在、重名、未启用或不覆盖入职及任职日期")
    from hris.modules.workforce.legal_entity_service import ensure_legal_entity_available
    await ensure_legal_entity_available(db, legal[0].id, row.hire_date)
    await ensure_legal_entity_available(db, legal[0].id, row.effective_from)
    dictionary = select(DataDictionaryItem).join(DataDictionary, DataDictionaryItem.dictionary_id == DataDictionary.id).where(DataDictionary.code == "EMPLOYEE_TYPE", DataDictionary.is_active.is_(True))
    types = list((await db.scalars(dictionary.where(DataDictionaryItem.code == row.employee_type))).all())
    if not types:
        types = list((await db.scalars(dictionary.where(DataDictionaryItem.name == row.employee_type))).all())
    if len(types) != 1 or not types[0].is_active:
        fail("employee_type", "员工类型不存在、重名或未启用；请先维护员工类型字典")
    level = grade = None
    if row.level:
        level, _ = await resolve(db, JobDimension, JobDimensionVersion, JobDimensionVersion.dimension_id, row.level, row.effective_from, "level", "LEVEL")
        grade, grade_version = await resolve(db, JobDimension, JobDimensionVersion, JobDimensionVersion.dimension_id, row.grade, row.effective_from, "grade", "GRADE")
        accepted = False
        for interval in job_version.grade_ranges or []:
            if interval["level_code"] != level.code:
                continue
            _, minimum = await resolve(db, JobDimension, JobDimensionVersion, JobDimensionVersion.dimension_id, interval["grade_min_code"], row.effective_from, "grade", "GRADE")
            _, maximum = await resolve(db, JobDimension, JobDimensionVersion, JobDimensionVersion.dimension_id, interval["grade_max_code"], row.effective_from, "grade", "GRADE")
            accepted |= minimum.sort_order <= grade_version.sort_order <= maximum.sort_order
        if not job_version.grade_ranges:
            accepted = level.id == job_version.level_dimension_id and grade.id == job_version.grade_dimension_id
        if not accepted:
            fail("grade", "所填职级职等不在该职位允许的区间内")
    person = await service.create_person(PersonCreate(employee_number=row.employee_number, legal_name=row.legal_name, display_name=row.display_name,
        gender_code=row.gender_code, birth_date=row.birth_date, reserve_employee_number=False, change_reason="员工初始化"))
    person.nickname, person.first_work_date, person.notes = row.nickname, row.first_work_date, row.notes
    # Initialization records an existing state, not approval. Documents remain unverified.
    employment = Employment(person_id=person.id, employee_type_code=types[0].code, status=row.employment_status,
        planned_start_date=row.hire_date, actual_start_date=None if row.employment_status == "pending_start" else row.hire_date,
        end_date=row.end_date, contract_legal_entity_id=legal[0].id, payroll_legal_entity_id=legal[0].id,
        social_insurance_legal_entity_id=legal[0].id, tax_legal_entity_id=legal[0].id, version=1)
    db.add(employment)
    await db.flush()
    for kind in ("contract", "payroll", "social_insurance", "tax"):
        db.add(EmploymentLegalEntityRelation(employment_id=employment.id, relation_kind=kind, legal_entity_id=legal[0].id,
            effective_from=row.hire_date, effective_to=row.end_date, version=1, change_reason=row.change_reason))
    assignment = await service.create_assignment(EmploymentAssignmentCreate(employment_id=employment.id,
        organization_id=organization.id, job_id=job.id, relation_type="primary", effective_from=row.effective_from,
        effective_to=row.end_date, change_reason="员工初始化"))
    assignment.level_id = level.id if level else None
    assignment.grade_id = grade.id if grade else None
    for value, kind, country, primary in ((row.national_id, "NATIONAL_ID", "CN", True), (row.passport_number, "PASSPORT", row.passport_country, not bool(row.national_id))):
        if value:
            document = await sensitive.create_document(person.id, PersonDocumentCreate(document_type_code=kind, document_number=value,
                issuing_country_code=country, is_primary=primary, effective_from=row.effective_from, verification_status="unverified", change_reason="员工初始化"))
            duplicate = await db.scalar(select(PersonDocument.id).where(PersonDocument.person_id != person.id,
                PersonDocument.document_type_code == kind, PersonDocument.issuing_country_code == country,
                PersonDocument.document_number_digest == document.document_number_digest).limit(1))
            if duplicate:
                fail("national_id" if kind == "NATIONAL_ID" else "passport_number", "该证件已关联其他人员；初始化不得重复建档")
    if row.phone:
        await sensitive.create_contact(person.id, PersonContactCreate(contact_type="personal_phone", contact_value=row.phone,
            is_primary=True, effective_from=row.effective_from, change_reason="员工初始化"))
    service._audit(action="initialize", object_type="employment", object_id=employment.id, reason="员工CSV初始化",
        after={"person_id": str(person.id), "status": row.employment_status, "assignment_id": str(assignment.id)})
    await db.flush()


async def import_rows(rows: list[tuple[int, dict[str, str]]], db: AsyncSession, *, actor_id: UUID, trace_id: str, dry_run: bool) -> EmployeeImportResult:
    from hris.modules.workforce.legal_entity_service import lock_legal_entities

    await lock_legal_entities(db)
    errors: list[EmployeeImportError] = []
    service = ExtendedWorkforceService(db, actor_id=actor_id, trace_id=trace_id)
    sensitive = PersonnelService(db, actor_id=actor_id, trace_id=trace_id)
    batch = await db.begin_nested()
    try:
        # EMP-IMPORT-20261130: workflow conversion also acquires employee-number
        # before document writes. Keep that order; architecture writers never
        # allocate employee numbers. Bound contention instead of hanging imports.
        previous_timeout = await db.scalar(text("SHOW lock_timeout"))
        await db.execute(text("SET LOCAL lock_timeout = '5s'"))
        await service._lock_sequence("EMPLOYEE_NUMBER", 6, 999999)
        await service._lock_job_architecture()
        # PEOPLE-DICT-20261201: serialize type resolution with both dictionary editors.
        await db.execute(text("LOCK TABLE data_dictionaries, data_dictionary_items IN SHARE ROW EXCLUSIVE MODE"))
        await db.execute(text("LOCK TABLE person_documents IN SHARE ROW EXCLUSIVE MODE"))
        seen = set()
        for number, values in rows:
            try:
                async with db.begin_nested():
                    row = EmployeeImportRow.model_validate(values)
                    if row.employee_number in seen:
                        fail("employee_number", "文件内工号重复；每行只能新增一名员工")
                    seen.add(row.employee_number)
                    await create_row(row, db, service, sensitive)
            except RowFailure as exc:
                errors.append(EmployeeImportError(row=number, field=exc.field, message=exc.message))
            except ValidationError as exc:
                first = exc.errors(include_input=False, include_context=False)[0]
                field = str(first["loc"][0]) if first["loc"] else None
                message = "必填项为空，或格式/长度不符合要求"
                if field == "employee_number": message = "工号必须为6位纯数字，请按文本填写并保留前导零"
                if field == "is_primary": message = "初始化仅支持主要任职；兼岗请建档后维护"
                if field in ("operation", "change_type"): message = "仅支持员工初始化，不支持调岗、离职或覆盖更新操作"
                if field in ("birth_date", "hire_date", "first_work_date", "effective_from", "end_date"):
                    message = "日期不能为空" if first["type"] == "missing" else "日期无效，请填写真实日期，格式YYYY-MM-DD或YYYY/MM/DD"
                errors.append(EmployeeImportError(row=number, field=field, message=message))
            except ApiError as exc:
                errors.append(EmployeeImportError(row=number, message=exc.message))
            except IntegrityError:
                errors.append(EmployeeImportError(row=number, message="工号或关联数据发生冲突，请重新预检；未覆盖已有数据"))
        await db.execute(text("SELECT set_config('lock_timeout', :timeout, true)"), {"timeout": previous_timeout})
        if dry_run or errors:
            await batch.rollback()
        else:
            await batch.commit()
    except OperationalError as exc:
        if batch.is_active:
            await batch.rollback()
        if getattr(exc.orig, "sqlstate", None) in ("55P03", "40P01"):
            raise ApiError(status_code=409, code="EMPLOYEE_IMPORT_BUSY", message="相关数据正在被其他操作使用，请稍后重新预检并导入") from None
        raise
    except BaseException:
        if batch.is_active:
            await batch.rollback()
        raise
    return EmployeeImportResult(total=len(rows), valid=len(rows)-len(errors), errors=errors, committed=not dry_run and not errors)
