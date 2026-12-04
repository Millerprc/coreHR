# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: lifecycle adapters own HR effects, not the generic engine."""
from datetime import date, timedelta
import json
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.errors import ApiError
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workforce.extended_schemas import EmploymentAssignmentCreate, EmploymentCreate
from hris.modules.workforce.extended_service import ExtendedWorkforceService
from hris.modules.workforce.models import (
    AgreementRelationship, Employment, EmploymentAssignment, EmploymentLegalEntityRelation,
    HrEvent, Organization, OrganizationVersion, OrganizationPersonRelation, Person, PersonDocument,
)
from hris.modules.workflow.extended_schemas import HrEventCreate

COMPOSITE_EVENTS = {"PREBOARDING", "INTERN_CONVERSION", "OUTSOURCE_CONVERSION", "HANDOVER"}
SCENARIOS = {
    "preboarding", "onboarding", "confirmation", "intern_conversion", "outsource_conversion",
    "transfer", "secondment", "concurrent_assignment", "termination", "handover",
}


def fail(message: str, code: str = "LIFECYCLE_SCENARIO_INVALID") -> None:
    raise ApiError(status_code=422, code=code, message=message)


class ScenarioInput(BaseModel):
    person_id: UUID
    reason: str = Field(min_length=1, max_length=500)
    effective_date: date | None = None
    employment_id: UUID | None = None
    source_relation_type: Literal["employment", "agreement"] | None = None
    source_relation_id: UUID | None = None
    employee_type_code: str | None = None
    planned_start_date: date | None = None
    probation_end_date: date | None = None
    organization_id: UUID | None = None
    job_id: UUID | None = None
    contract_legal_entity_id: UUID | None = None
    payroll_legal_entity_id: UUID | None = None
    social_insurance_legal_entity_id: UUID | None = None
    tax_legal_entity_id: UUID | None = None
    effective_to: date | None = None
    end_reason_code: str | None = None
    handover_items: str | None = Field(default=None, max_length=10000)
    handover_notes: str | None = Field(default=None, max_length=3000)


def parse_input(values: dict[str, Any]) -> ScenarioInput:
    try:
        data = ScenarioInput.model_validate(values)
    except ValidationError as exc:
        fields = ", ".join(".".join(str(p) for p in e["loc"]) for e in exc.errors())
        fail("请检查生命周期必填字段或格式：" + fields)
    if not data.reason.strip():
        fail("办理原因不能为空")
    return data


async def resolve_employment(session: AsyncSession, data: ScenarioInput, scenario: str) -> Employment:
    query = select(Employment).where(Employment.person_id == data.person_id)
    if data.employment_id:
        query = query.where(Employment.id == data.employment_id)
    else:
        query = query.where(Employment.status == ("pending_start" if scenario == "onboarding" else "active"))
    rows = list((await session.scalars(query.with_for_update())).all())
    if len(rows) != 1:
        fail("请选择该员工唯一且符合办理状态的劳动关系")
    row = rows[0]
    allowed = {"pending_start"} if scenario == "onboarding" else {"active"}
    if scenario == "handover":
        allowed = {"active", "terminated"}
    if row.status not in allowed:
        fail("当前劳动关系状态不能办理该流程")
    if data.effective_date and data.effective_date < row.planned_start_date:
        fail("流程生效日不能早于本次入职日期")
    if scenario != "handover" and data.effective_date and row.end_date and data.effective_date > row.end_date:
        fail("流程生效日不在本次劳动关系有效期内")
    return row


async def prepare_scenario(
    session: AsyncSession, actor_id: UUID, trace_id: str, submission_id: UUID,
    adapter: str, values: dict[str, Any],
) -> tuple[str, UUID]:
    from hris.modules.workflow.extended_service import LifecycleService

    if adapter not in SCENARIOS:
        fail("未知生命周期场景")
    data = parse_input(values)
    service = LifecycleService(session, actor_id=actor_id, trace_id=trace_id)
    effective = service._business_today() if adapter == "preboarding" else data.effective_date
    if effective is None:
        fail("请填写生效日期")
    if adapter in {"transfer", "secondment", "concurrent_assignment"}:
        await validate_department(session, data.organization_id, effective)
    planned = data.model_dump(mode="json", exclude_none=True) | {"scenario": adapter}
    if adapter in {"preboarding", "intern_conversion", "outsource_conversion"}:
        object_type, object_id = "person", data.person_id
    else:
        employment = await resolve_employment(session, data, adapter)
        object_type, object_id = "employment", employment.id
        planned["employment_id"] = str(employment.id)
    if adapter == "handover":
        lines = [line.strip() for line in (data.handover_items or "").splitlines() if line.strip()]
        if not lines or len(lines) > 100:
            fail("交接清单请每行填写一项，共1至100项")
        # Requirement: handover is independent; final approval attests the whole list.
        # Caller-provided completed flags are never accepted as proof.
        planned["checklist"] = [{"item": line} for line in lines]
    event = await service.create_hr_event(HrEventCreate(
        idempotency_key=submission_id, event_type=adapter.upper(), object_type=object_type,
        object_id=object_id, effective_date=effective, reason=data.reason,
        execution_mode="approval", planned_payload=planned,
    ))
    return "hr_event", event.id


async def validate_composite(session: AsyncSession, payload: HrEventCreate) -> None:
    data = parse_input(payload.planned_payload)
    if payload.event_type == "HANDOVER":
        row = await resolve_employment(session, data, "handover")
        if payload.object_type != "employment" or row.id != payload.object_id:
            fail("交接劳动关系与员工不一致")
        lines = [s.strip() for s in (data.handover_items or "").splitlines() if s.strip()]
        if not lines or len(lines) > 100:
            fail("交接清单请每行填写一项，共1至100项")
        return
    if payload.object_type != "person" or payload.object_id != data.person_id:
        fail("流程自然人与业务对象不一致")
    if await session.get(Person, data.person_id, with_for_update=True) is None:
        fail("员工档案不存在")
    start = data.planned_start_date if payload.event_type == "PREBOARDING" else payload.effective_date
    if start is None:
        fail("请填写计划入职日期")
    if not all([data.employee_type_code, data.organization_id, data.job_id, data.contract_legal_entity_id]):
        fail("请填写员工类型、部门、职位和劳动关系法人")
    item = await session.scalar(select(DataDictionaryItem.id).join(DataDictionary).where(
        DataDictionary.code == "EMPLOYEE_TYPE", DataDictionary.is_active.is_(True),
        DataDictionaryItem.code == data.employee_type_code, DataDictionaryItem.is_active.is_(True),
    ))
    if item is None:
        fail("员工类型不存在或未启用")
    await validate_department(session, data.organization_id, start)
    workforce = ExtendedWorkforceService(session, actor_id=UUID(int=0), trace_id="scenario-validation")
    if not await workforce._job_effective_at(data.job_id, start):
        fail("目标职位在生效日期不可用")
    from hris.modules.workforce.legal_entity_service import ensure_legal_entity_available
    for key in ("contract_legal_entity_id", "payroll_legal_entity_id", "social_insurance_legal_entity_id", "tax_legal_entity_id"):
        legal_id = getattr(data, key)
        if legal_id:
            await ensure_legal_entity_available(session, legal_id, start)
    document = await session.scalar(select(PersonDocument.id).where(
        PersonDocument.person_id == data.person_id, PersonDocument.is_primary.is_(True),
        PersonDocument.verification_status == "verified", PersonDocument.effective_from <= start,
        or_(PersonDocument.effective_to.is_(None), PersonDocument.effective_to >= start),
        or_(PersonDocument.expiry_date.is_(None), PersonDocument.expiry_date >= start),
    ).limit(1))
    if document is None:
        fail("计划入职日须存在已核验且有效的主要证件")
    if payload.event_type != "PREBOARDING":
        await conversion_source(session, data, start)


async def conversion_source(session: AsyncSession, data: ScenarioInput, start: date):
    if not data.source_relation_type or not data.source_relation_id:
        fail("请选择待结束的原劳动关系或协议关系")
    model = Employment if data.source_relation_type == "employment" else AgreementRelationship
    source = await session.get(model, data.source_relation_id, with_for_update=True)
    if source is None or source.person_id != data.person_id:
        fail("原关系不存在或不属于所选员工")
    source_start = source.planned_start_date if isinstance(source, Employment) else source.effective_from
    source_end = source.end_date if isinstance(source, Employment) else source.effective_to
    if isinstance(source, Employment) and source.status != "active":
        fail("只有在职劳动关系可以转正式")
    if source_start >= start or (source_end is not None and source_end < start - timedelta(days=1)):
        fail("转正式日期须晚于原关系开始日，且原关系在转换前一日有效")
    return source


async def close_employment_relations(session: AsyncSession, employment_id: UUID, end: date) -> list[dict[str, Any]]:
    """Close only this employment's assignments/legal rows; never independent agreements."""
    changes = []
    for model, foreign_key in ((EmploymentAssignment, "employment_id"), (EmploymentLegalEntityRelation, "employment_id")):
        rows = list((await session.scalars(select(model).where(
            getattr(model, foreign_key) == employment_id,
            or_(model.effective_to.is_(None), model.effective_to > end),
        ).with_for_update())).all())
        for row in rows:
            if row.effective_from > end:
                fail("原关系存在结束日之后的任职或法人版本，请先撤销未来变更")
            changes.append({"kind": model.__tablename__, "id": str(row.id), "effective_to": row.effective_to.isoformat() if row.effective_to else None})
            row.effective_to = end
    # BPMS-20261201 review: person-level concurrent records remain attributable via source event.
    # Never close manual records or assignments from another employment of the same person.
    source_ids = {str(value) for value in (await session.scalars(select(HrEvent.id).where(
        HrEvent.object_type == "employment", HrEvent.object_id == employment_id,
        HrEvent.event_type == "CONCURRENT_ASSIGNMENT",
    ))).all()}
    person_id = await session.scalar(select(Employment.person_id).where(Employment.id == employment_id))
    exclusive_end = end + timedelta(days=1)
    concurrent = list((await session.scalars(select(OrganizationPersonRelation).where(
        OrganizationPersonRelation.person_id == person_id,
        OrganizationPersonRelation.relation_type == "concurrent",
        or_(OrganizationPersonRelation.effective_to.is_(None), OrganizationPersonRelation.effective_to > exclusive_end),
    ).with_for_update())).all())
    for row in concurrent:
        try:
            note = json.loads(row.note or "{}")
        except (TypeError, ValueError):
            continue
        source_id = note.get("source_event_id") if isinstance(note, dict) else None
        if not isinstance(source_id, str) or source_id not in source_ids:
            continue
        if row.effective_from >= exclusive_end:
            fail("原关系存在结束日之后的兼岗，请先撤销未来变更")
        changes.append({"kind": row.__tablename__, "id": str(row.id),
            "effective_to": row.effective_to.isoformat() if row.effective_to else None,
            "closed_at": exclusive_end.isoformat()})
        row.effective_to = exclusive_end
    return changes


async def execute_composite(session: AsyncSession, actor_id: UUID, trace_id: str, event: HrEvent) -> dict[str, Any]:
    # Requirement: conversion means end/rejoin, never an in-place employee-type edit.
    # Nested transaction also protects approval callbacks, not just the due-event worker.
    async with session.begin_nested():
        from hris.modules.workforce.legal_entity_service import lock_legal_entities
        await lock_legal_entities(session)
        payload = HrEventCreate(event_type=event.event_type, object_type=event.object_type,
            object_id=event.object_id, effective_date=event.effective_date, reason=event.reason,
            planned_payload=event.planned_payload)
        await validate_composite(session, payload)
        data = parse_input(event.planned_payload)
        if event.event_type == "HANDOVER":
            return {"employment_id": str(event.object_id), "checklist": [
                {"item": line.strip(), "completed": True} for line in data.handover_items.splitlines() if line.strip()
            ], "handover_notes": data.handover_notes, "completion_basis": "final_approval"}
        workforce = ExtendedWorkforceService(session, actor_id=actor_id, trace_id=trace_id)
        start = data.planned_start_date if event.event_type == "PREBOARDING" else event.effective_date
        before: dict[str, Any] = {}
        if event.event_type != "PREBOARDING":
            source = await conversion_source(session, data, start)
            end = start - timedelta(days=1)
            before = {"source_relation_type": data.source_relation_type, "source_relation_id": str(source.id)}
            if isinstance(source, Employment):
                before |= {"status": source.status, "end_date": source.end_date.isoformat() if source.end_date else None,
                    "closed_relations": await close_employment_relations(session, source.id, end)}
                source.status, source.end_date = "terminated", end
                source.end_reason_code = event.event_type
                source.version += 1
            else:
                before["effective_to"] = source.effective_to.isoformat() if source.effective_to else None
                source.effective_to = end
            await session.flush()
        employment = await workforce.create_employment(EmploymentCreate(
            person_id=data.person_id, employee_type_code=data.employee_type_code, planned_start_date=start,
            probation_end_date=data.probation_end_date, contract_legal_entity_id=data.contract_legal_entity_id,
            payroll_legal_entity_id=data.payroll_legal_entity_id, social_insurance_legal_entity_id=data.social_insurance_legal_entity_id,
            tax_legal_entity_id=data.tax_legal_entity_id, change_reason=event.reason,
        ))
        assignment = await workforce.create_assignment(EmploymentAssignmentCreate(
            employment_id=employment.id, organization_id=data.organization_id, job_id=data.job_id,
            relation_type="primary", effective_from=start, change_reason=event.reason,
        ))
        if event.event_type != "PREBOARDING":
            employment.status, employment.actual_start_date = "active", start
        event.before_payload = before
        person = await session.get(Person, data.person_id)
        return {"person_id": str(data.person_id), "employee_number": person.employee_number,
            "employment_id": str(employment.id), "assignment_id": str(assignment.id), "status": employment.status}


async def validate_standard_event(session: AsyncSession, event: HrEvent) -> None:
    scenario = event.planned_payload.get("scenario")
    if scenario in SCENARIOS and not event.event_type.startswith("ROLLBACK_"):
        data = parse_input(event.planned_payload | {"employment_id": str(event.object_id), "effective_date": event.effective_date})
        await resolve_employment(session, data, scenario)
        if scenario in {"transfer", "secondment", "concurrent_assignment"}:
            await validate_department(session, data.organization_id, event.effective_date)


async def validate_department(session: AsyncSession, organization_id: UUID | None, at: date) -> None:
    if not organization_id:
        fail("请选择目标部门")
    # A master row alone is not an effective department; validate the dated active version.
    version = await session.scalar(select(OrganizationVersion).where(
        OrganizationVersion.organization_id == organization_id,
        OrganizationVersion.effective_from <= at,
        or_(OrganizationVersion.effective_to.is_(None), OrganizationVersion.effective_to >= at),
    ).order_by(OrganizationVersion.version.desc()).limit(1).with_for_update())
    if version is None or version.status != "active":
        fail("目标部门在生效日期未启用或不存在有效版本", "LIFECYCLE_DEPARTMENT_NOT_EFFECTIVE")


async def restore_closed_relations(session: AsyncSession, changes: list[dict[str, Any]], end: date) -> None:
    models = {model.__tablename__: model for model in (EmploymentAssignment, EmploymentLegalEntityRelation, OrganizationPersonRelation)}
    for change in changes:
        model = models.get(change["kind"])
        if model is None:
            fail("无法识别原关联快照")
        row = await session.get(model, UUID(change["id"]), with_for_update=True)
        expected_end = date.fromisoformat(change["closed_at"]) if change.get("closed_at") else end
        if row is None or row.effective_to != expected_end:
            fail("离职后的任职或法人关联已被修改，不能直接回退")
        row.effective_to = date.fromisoformat(change["effective_to"]) if change["effective_to"] else None
