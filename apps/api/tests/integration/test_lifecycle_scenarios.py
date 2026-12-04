# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Synthetic BPMS lifecycle effects: approval, temporal execution and safe replay."""
from datetime import timedelta
import json
from uuid import uuid4

import pytest
from sqlalchemy import select

from hris.core.errors import ApiError
from hris.modules.platform.models import DataDictionary, DataDictionaryItem, UserAccount
from hris.modules.workforce.models import (
    AgreementRelationship, Employment, EmploymentAssignment, HrEvent, JobCatalog,
    LegalEntity, Organization, OrganizationType, OrganizationVersion, OrganizationPersonRelation, Person, PersonDocument,
)
from hris.modules.workflow.extended_schemas import HrEventRollbackCreate
from hris.modules.workflow.extended_service import LifecycleService
from hris.modules.workflow.lifecycle_scenarios import prepare_scenario

pytestmark = pytest.mark.asyncio


async def seed(session, admin_token):
    actor = await session.scalar(select(UserAccount).where(UserAccount.username == "test-admin"))
    if actor is None:
        actor = await session.scalar(select(UserAccount).limit(1))
    service = LifecycleService(session, actor_id=actor.id, trace_id="synthetic-lifecycle")
    today = service._business_today()
    person = Person(employee_number="988821", legal_name="合成流程员工", display_name="合成流程员工", status="active")
    organization = Organization(code="SCENARIO_ORG")
    legal = LegalEntity(code="SCENARIO_LEGAL", name="合成流程法人", country_code="CN", status="active", effective_from=today - timedelta(days=100))
    job = JobCatalog(code="SCENARIO_JOB", name="合成流程职位", status="active", effective_from=today - timedelta(days=100), attributes={})
    dictionary = await session.scalar(select(DataDictionary).where(DataDictionary.code == "EMPLOYEE_TYPE"))
    if dictionary is None:
        dictionary = DataDictionary(code="EMPLOYEE_TYPE", name="合成员工类型", is_active=True)
        session.add(dictionary)
        await session.flush()
    item = DataDictionaryItem(dictionary_id=dictionary.id, code="SCENARIO_REGULAR", name="合成正式", is_active=True, sort_order=0)
    session.add_all([person, organization, legal, job, item])
    await session.flush()
    organization_type = OrganizationType(code="SCENARIO_TYPE", name="合成部门", is_active=True)
    session.add(organization_type)
    await session.flush()
    session.add(OrganizationVersion(organization_id=organization.id, organization_type_id=organization_type.id,
        name="合成流程部门", status="active", effective_from=today-timedelta(days=100), version=1))
    session.add(PersonDocument(person_id=person.id, document_type_code="TEST_ID", issuing_country_code="CN",
        is_primary=True, verification_status="verified", effective_from=today - timedelta(days=100),
        document_number_key_version="test", document_number_nonce=b"synthetic", document_number_ciphertext=b"synthetic",
        masked_document_number="TEST***", document_number_digest=uuid4().hex))
    await session.flush()
    values = {"person_id": str(person.id), "reason": "合成流程验证", "effective_date": today.isoformat(),
        "employee_type_code": item.code, "organization_id": str(organization.id), "job_id": str(job.id),
        "contract_legal_entity_id": str(legal.id)}
    return service, person, values


async def add_employment(session, person, values, start, status="active"):
    from uuid import UUID
    legal_id = UUID(values["contract_legal_entity_id"])
    employment = Employment(person_id=person.id, employee_type_code="SCENARIO_INTERN", status=status,
        planned_start_date=start, actual_start_date=start if status == "active" else None,
        contract_legal_entity_id=legal_id, payroll_legal_entity_id=legal_id,
        social_insurance_legal_entity_id=legal_id, tax_legal_entity_id=legal_id, version=1)
    session.add(employment)
    await session.flush()
    assignment = EmploymentAssignment(employment_id=employment.id,
        organization_id=UUID(values["organization_id"]), job_id=UUID(values["job_id"]),
        relation_type="primary", effective_from=start, version=1)
    session.add(assignment)
    await session.flush()
    return employment, assignment


async def prepare(session, service, adapter, values, key=None):
    kind, event_id = await prepare_scenario(session, service._actor_id, service._trace_id, key or uuid4(), adapter, values)
    assert kind == "hr_event"
    return await session.get(HrEvent, event_id)


async def approve(service, event, at=None):
    event.status = "ready"
    return await service._execute_hr_event_if_due(event, at)


async def test_preboarding_approval_creates_pending_then_separate_onboarding(db_session, admin_token):
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    key = uuid4()
    values["planned_start_date"] = (today + timedelta(days=10)).isoformat()
    event = await prepare(db_session, service, "preboarding", values, key)
    assert event.status == "pending_approval"
    assert await db_session.scalar(select(Employment.id).where(Employment.person_id == person.id)) is None
    assert await prepare(db_session, service, "preboarding", values, key) is event
    assert await approve(service, event)
    employment = await db_session.scalar(select(Employment).where(Employment.person_id == person.id))
    assert employment.status == "pending_start"
    assert person.employee_number == "988821"
    assert await db_session.scalar(select(EmploymentAssignment.id).where(EmploymentAssignment.employment_id == employment.id))
    assert not await service._execute_hr_event_if_due(event)
    arrival = await prepare(db_session, service, "onboarding", values | {"effective_date": values["planned_start_date"]})
    assert await approve(service, arrival, today + timedelta(days=10))
    assert employment.status == "active"
    with pytest.raises(ApiError) as caught:
        await service.rollback_hr_event(event.id, HrEventRollbackCreate(execution_mode="direct", effective_date=today, reason="合成拒绝错误回退"))
    assert caught.value.code == "HR_EVENT_COMPOSITE_ROLLBACK_UNSUPPORTED"


@pytest.mark.parametrize("adapter,source_kind", [("intern_conversion", "employment"), ("outsource_conversion", "agreement")])
async def test_conversion_waits_then_closes_source_and_preserves_identity(db_session, admin_token, adapter, source_kind):
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    if source_kind == "employment":
        source, assignment = await add_employment(db_session, person, values, today - timedelta(days=30))
    else:
        source = AgreementRelationship(person_id=person.id, agreement_type_code="SYNTHETIC_OUTSOURCE", effective_from=today - timedelta(days=30), source="test")
        db_session.add(source)
        await db_session.flush()
    future = today + timedelta(days=5)
    event = await prepare(db_session, service, adapter, values | {"effective_date": future.isoformat(), "source_relation_type": source_kind, "source_relation_id": str(source.id)})
    assert not await approve(service, event)
    assert event.status == "scheduled"
    assert (source.end_date if source_kind == "employment" else source.effective_to) is None
    assert await service._execute_hr_event_if_due(event, future)
    rows = list((await db_session.scalars(select(Employment).where(Employment.person_id == person.id))).all())
    new = next(row for row in rows if str(row.id) == event.actual_payload["employment_id"])
    assert new.status == "active" and new.planned_start_date == future
    assert person.employee_number == "988821"
    assert new.employee_type_code == "SCENARIO_REGULAR"
    assert (source.end_date if source_kind == "employment" else source.effective_to) == future - timedelta(days=1)
    if source_kind == "employment":
        assert source.status == "terminated"
        assert source.employee_type_code == "SCENARIO_INTERN"
        assert assignment.effective_to == future - timedelta(days=1)
    assert not await service._execute_hr_event_if_due(event, future)


async def test_conversion_failure_rolls_back_source_end(db_session, admin_token):
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    source = AgreementRelationship(person_id=person.id, agreement_type_code="SYNTHETIC_OUTSOURCE", effective_from=today - timedelta(days=30), source="test")
    db_session.add(source)
    await db_session.flush()
    await add_employment(db_session, person, values, today - timedelta(days=20))
    event = await prepare(db_session, service, "outsource_conversion", values | {"source_relation_type": "agreement", "source_relation_id": str(source.id)})
    with pytest.raises(ApiError) as caught:
        await approve(service, event)
    assert caught.value.code == "EMPLOYMENT_PERIOD_OVERLAP"
    await db_session.refresh(source)
    assert source.effective_to is None


async def test_handover_is_independent_and_termination_relations_can_rollback(db_session, admin_token):
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    employment, assignment = await add_employment(db_session, person, values, today - timedelta(days=20))
    unrelated = AgreementRelationship(person_id=person.id, agreement_type_code="OTHER", effective_from=today - timedelta(days=30), source="test")
    db_session.add(unrelated)
    await db_session.flush()
    handover = await prepare(db_session, service, "handover", values | {"employment_id": str(employment.id), "handover_items": "归还设备\n移交工作"})
    termination = await prepare(db_session, service, "termination", values)
    assert await approve(service, termination)
    assert employment.status == "terminated" and assignment.effective_to == today
    assert handover.status == "pending_approval" and unrelated.effective_to is None
    assert await approve(service, handover)
    assert handover.actual_payload["checklist"] == [{"item": "归还设备", "completed": True}, {"item": "移交工作", "completed": True}]
    await service.rollback_hr_event(termination.id, HrEventRollbackCreate(execution_mode="direct", effective_date=today, reason="合成离职回退"))
    assert employment.status == "active" and assignment.effective_to is None


async def test_confirmation_revalidates_status_and_conversion_checks_source_owner(db_session, admin_token):
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    employment, _ = await add_employment(db_session, person, values, today - timedelta(days=20))
    confirmation = await prepare(db_session, service, "confirmation", values)
    employment.status = "terminated"
    with pytest.raises(ApiError):
        await approve(service, confirmation)
    assert employment.status == "terminated"
    employment.status = "active"
    assert await approve(service, confirmation)
    assert employment.probation_end_date == today
    other = Person(employee_number="988822", legal_name="合成另一人", display_name="合成另一人", status="active")
    db_session.add(other)
    await db_session.flush()
    agreement = AgreementRelationship(person_id=other.id, agreement_type_code="OTHER", effective_from=today - timedelta(days=10), source="test")
    db_session.add(agreement)
    await db_session.flush()
    with pytest.raises(ApiError):
        await prepare(db_session, service, "outsource_conversion", values | {"source_relation_type": "agreement", "source_relation_id": str(agreement.id)})
    assert agreement.effective_to is None


async def test_termination_closes_only_traceable_concurrent_and_restores_exclusive_end(db_session, admin_token):
    from uuid import UUID
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    employment, _ = await add_employment(db_session, person, values, today-timedelta(days=20))
    source = HrEvent(event_number="SYNTHETIC-CONCURRENT", event_type="CONCURRENT_ASSIGNMENT", object_type="employment",
        object_id=employment.id, effective_date=today-timedelta(days=10), status="completed", source="test",
        reason="test", before_payload={}, planned_payload={}, actual_payload={}, attempts=1, version=1)
    db_session.add(source)
    await db_session.flush()
    linked = OrganizationPersonRelation(person_id=person.id, organization_id=UUID(values["organization_id"]),
        relation_type="concurrent", effective_from=today-timedelta(days=10), note=json.dumps({"source_event_id": str(source.id)}))
    manual = OrganizationPersonRelation(person_id=person.id, organization_id=UUID(values["organization_id"]),
        relation_type="concurrent", effective_from=today-timedelta(days=10), note="manual")
    other = OrganizationPersonRelation(person_id=person.id, organization_id=UUID(values["organization_id"]),
        relation_type="concurrent", effective_from=today-timedelta(days=10), note=json.dumps({"source_event_id": str(uuid4())}))
    db_session.add_all([linked, manual, other])
    await db_session.flush()
    event = await prepare(db_session, service, "termination", values)
    assert await approve(service, event)
    assert linked.effective_to == today+timedelta(days=1)
    assert manual.effective_to is None and other.effective_to is None
    await service.rollback_hr_event(event.id, HrEventRollbackCreate(execution_mode="direct", effective_date=today, reason="合成恢复"))
    assert linked.effective_to is None


@pytest.mark.parametrize("adapter", ["preboarding", "intern_conversion", "transfer", "secondment", "concurrent_assignment"])
async def test_department_effective_version_checked_on_submit_and_execute(db_session, admin_token, adapter):
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    if adapter != "preboarding":
        employment, _ = await add_employment(db_session, person, values, today-timedelta(days=20))
        values |= {"source_relation_type": "employment", "source_relation_id": str(employment.id)}
    values["planned_start_date"] = today.isoformat()
    version = await db_session.scalar(select(OrganizationVersion).where(OrganizationVersion.name == "合成流程部门"))
    version.status = "inactive"
    with pytest.raises(ApiError) as caught:
        await prepare(db_session, service, adapter, values)
    assert caught.value.code == "LIFECYCLE_DEPARTMENT_NOT_EFFECTIVE"
    version.status = "active"
    version.effective_from = today+timedelta(days=1)
    with pytest.raises(ApiError) as caught:
        await prepare(db_session, service, adapter, values)
    assert caught.value.code == "LIFECYCLE_DEPARTMENT_NOT_EFFECTIVE"
    version.effective_from = today-timedelta(days=100)
    event = await prepare(db_session, service, adapter, values)
    version.status = "inactive"
    await db_session.flush()
    with pytest.raises(ApiError) as caught:
        await approve(service, event)
    assert caught.value.code == "LIFECYCLE_DEPARTMENT_NOT_EFFECTIVE"


async def test_two_pending_renewals_cannot_fork_predecessor(db_session, admin_token):
    from hris.modules.workflow.models import ContractRecord
    from hris.modules.workflow.extended_schemas import ContractCreate, HrEventCreate
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    original = await service.create_contract(ContractCreate(person_id=person.id, contract_type_code="LABOR",
        contract_number="SYN-FORK-OLD", effective_from=today-timedelta(days=60),
        effective_to=today-timedelta(days=1), change_reason="synthetic"))
    events = []
    for number in ("SYN-FORK-A", "SYN-FORK-B"):
        events.append(await service.create_hr_event(HrEventCreate(event_type="CONTRACT_RENEWAL", object_type="contract",
            object_id=original.id, effective_date=today, reason="合成并发续签", execution_mode="approval",
            planned_payload={"contract_number": number})))
    assert await approve(service, events[0])
    with pytest.raises(ApiError) as caught:
        await approve(service, events[1])
    assert caught.value.code == "CONTRACT_RENEWAL_SOURCE_CHANGED"
    successors = list((await db_session.scalars(select(ContractRecord).where(ContractRecord.predecessor_contract_id == original.id))).all())
    assert len(successors) == 1
    # Cancelled successor remains in the audit trail but must not block a corrected renewal.
    await service.rollback_hr_event(events[0].id, HrEventRollbackCreate(
        execution_mode="direct", effective_date=today, reason="合成撤销错误续签"))
    assert original.status == "active" and successors[0].status == "cancelled"
    assert await approve(service, events[1])
    successors = list((await db_session.scalars(select(ContractRecord).where(
        ContractRecord.predecessor_contract_id == original.id))).all())
    assert len(successors) == 2
    assert {row.contract_number for row in successors if row.status == "active"} == {"SYN-FORK-B"}


async def test_future_concurrent_start_on_exclusive_end_requires_explicit_cancellation(db_session, admin_token):
    from uuid import UUID
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    employment, _ = await add_employment(db_session, person, values, today-timedelta(days=20))
    source = HrEvent(event_number="SYN-FUTURE-CONCURRENT", event_type="CONCURRENT_ASSIGNMENT", object_type="employment",
        object_id=employment.id, effective_date=today+timedelta(days=1), status="completed", source="test",
        reason="test", before_payload={}, planned_payload={}, actual_payload={}, attempts=1, version=1)
    db_session.add(source)
    await db_session.flush()
    relation = OrganizationPersonRelation(person_id=person.id, organization_id=UUID(values["organization_id"]),
        relation_type="concurrent", effective_from=today+timedelta(days=1),
        note=json.dumps({"source_event_id": str(source.id)}))
    db_session.add(relation)
    await db_session.flush()
    event = await prepare(db_session, service, "termination", values)
    with pytest.raises(ApiError, match="撤销未来变更"):
        async with db_session.begin_nested():
            await approve(service, event)
    await db_session.refresh(relation)
    await db_session.refresh(employment)
    assert relation.effective_to is None and employment.status == "active"
