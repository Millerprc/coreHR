# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: contract approval + simulated signing, never real e-signature."""
from datetime import UTC, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.config import get_settings
from hris.core.errors import ApiError
from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
from hris.modules.workflow.extended_schemas import ContractCreate, ContractRenewal, HrEventCreate
from hris.modules.workflow.models import ContractRecord, WorkflowInstance, WorkflowTask
from hris.modules.workforce.models import AgreementRelationship, Employment, HrEvent, Person
from hris.modules.workforce.legal_entity_service import ensure_legal_entity_available


def _fail(message: str, code: str = "CONTRACT_SCENARIO_INVALID") -> None:
    raise ApiError(status_code=422, code=code, message=message)


async def prepare_contract_scenario(
    session: AsyncSession, actor_id: UUID, trace_id: str, submission_id: UUID,
    adapter: str, values: dict[str, Any],
) -> tuple[str, UUID]:
    from hris.modules.workflow.extended_service import LifecycleService

    # Only allowlisted business fields cross this boundary; signature metadata is server-owned.
    if any(key in values for key in ("signed_on", "_simulated_signature", "metadata_payload")):
        _fail("模拟签署信息只能由签署节点生成，不能通过表单填写")
    service = LifecycleService(session, actor_id=actor_id, trace_id=trace_id)
    try:
        person_id = UUID(str(values["person_id"]))
        common = {key: values[key] for key in (
            "contract_number", "effective_to", "legal_entity_id", "expiry_notice_days",
        ) if values.get(key) not in (None, "")}
        metadata = {"bpms_scenario": adapter, "submission_id": str(submission_id)}
        if adapter == "contract_signing":
            contract = ContractCreate(
                **common, person_id=person_id,
                employment_id=values.get("employment_id") or None,
                agreement_relationship_id=values.get("agreement_relationship_id") or None,
                contract_type_code=values["contract_type_code"],
                effective_from=values["effective_date"], change_reason=values["reason"],
                metadata_payload=metadata,
            )
            payload = HrEventCreate(
                idempotency_key=submission_id, event_type="CONTRACT_SIGNING",
                object_type="person", object_id=person_id, effective_date=contract.effective_from,
                reason=values["reason"], planned_payload=contract.model_dump(mode="json"),
            )
        elif adapter == "contract_renewal":
            original = await session.get(ContractRecord, UUID(str(values["contract_id"])), with_for_update=True)
            if original is None:
                _fail("续签原合同不存在")
            if original.person_id != person_id:
                _fail("续签原合同不属于所选员工", "CONTRACT_RELATION_PERSON_MISMATCH")
            renewal = ContractRenewal(**common, metadata_payload=metadata)
            payload = HrEventCreate(
                idempotency_key=submission_id, event_type="CONTRACT_RENEWAL",
                object_type="contract", object_id=original.id,
                effective_date=values["effective_date"], reason=values["reason"],
                planned_payload=renewal.model_dump(mode="json"),
            )
        else:
            _fail("未知合同业务场景")
    except (KeyError, ValueError, TypeError, ValidationError) as exc:
        raise ApiError(status_code=422, code="CONTRACT_SCENARIO_INVALID", message="合同字段格式错误或缺少必填项") from exc
    event = await service.create_hr_event(payload)
    return "hr_event", event.id


async def validate_contract_signing_event(session: AsyncSession, payload: HrEventCreate) -> None:
    if payload.object_type != "person" or payload.execution_mode != "approval":
        _fail("合同签订必须通过人员审批事件办理")
    try:
        contract = ContractCreate.model_validate(payload.planned_payload)
    except ValidationError as exc:
        raise ApiError(status_code=422, code="CONTRACT_SCENARIO_INVALID", message="合同签订字段不完整") from exc
    if contract.person_id != payload.object_id or contract.effective_from != payload.effective_date:
        _fail("合同员工或生效日期与人事事件不一致")
    if await session.get(Person, contract.person_id) is None:
        _fail("合同员工不存在")
    legal_id = contract.legal_entity_id
    for model, reference, entity_field in (
        (Employment, contract.employment_id, "contract_legal_entity_id"),
        (AgreementRelationship, contract.agreement_relationship_id, "legal_entity_id"),
    ):
        if reference is not None:
            relation = await session.get(model, reference)
            if relation is None or relation.person_id != contract.person_id:
                _fail("合同关系不属于所选员工", "CONTRACT_RELATION_PERSON_MISMATCH")
            legal_id = legal_id or getattr(relation, entity_field)
    if legal_id is not None:
        await ensure_legal_entity_available(session, legal_id, contract.effective_from)
    if await session.scalar(select(ContractRecord.id).where(ContractRecord.contract_number == contract.contract_number)):
        _fail("合同编号已存在", "CONTRACT_NUMBER_EXISTS")


async def _signature_context(session: AsyncSession, instance_id: UUID):
    instance = await session.get(WorkflowInstance, instance_id)
    if instance is None or instance.business_object_type != "hr_event":
        return None
    event = await session.get(HrEvent, instance.business_object_id, with_for_update=True)
    if event is None or event.event_type not in {"CONTRACT_SIGNING", "CONTRACT_RENEWAL"}:
        return None
    submission = await session.scalar(select(BPMSSubmission).where(BPMSSubmission.runtime_instance_id == instance.id))
    if submission is None:
        return None
    version = await session.get(BPMSVersion, submission.version_id)
    if version is None or version.definition.get("adapter") not in {"contract_signing", "contract_renewal"}:
        return None
    if event.idempotency_key != submission.id:
        _fail("合同事件与申请不一致")
    return instance, event, version


async def _node_evidence(session: AsyncSession, instance: WorkflowInstance, node: dict[str, Any]):
    tasks = list((await session.scalars(select(WorkflowTask).where(
        WorkflowTask.workflow_instance_id == instance.id, WorkflowTask.node_code == node["id"],
    ).order_by(WorkflowTask.id))).all())
    approved = [t for t in tasks if t.status == "approved" and t.decision == "approve"
                and t.decided_by is not None and t.decided_at is not None]
    if not approved or (node.get("sign_mode", "all") == "all" and len(approved) != len(tasks)):
        return None
    # The signed date derives from actual server task decisions, not request form values.
    decided_at = max(t.decided_at for t in approved)
    if decided_at.tzinfo is None:
        decided_at = decided_at.replace(tzinfo=UTC)
    return {
        "node_id": node["id"], "task_ids": [str(t.id) for t in approved],
        "actor_ids": [str(t.decided_by) for t in approved],
        "signed_on": decided_at.astimezone(ZoneInfo(get_settings().business_timezone)).date().isoformat(),
        "simulation_only": True,
    }


async def record_contract_simulated_signature(session: AsyncSession, instance_id: UUID, node_id: str) -> bool:
    await session.flush()
    context = await _signature_context(session, instance_id)
    if context is None:
        return False
    instance, event, version = context
    node = next((n for n in version.definition["nodes"] if n["id"] == node_id and n["type"] == "simulated_signature"), None)
    if node is None:
        return False
    evidence = await _node_evidence(session, instance, node)
    if evidence is None:
        return False
    existing = event.planned_payload.get("_simulated_signature", {})
    recorded_at = existing.get("recorded_at") if all(existing.get(k) == v for k, v in evidence.items()) else None
    evidence["recorded_at"] = recorded_at or datetime.now(UTC).isoformat()
    metadata = {**event.planned_payload.get("metadata_payload", {}), "simulated_signature": evidence}
    event.planned_payload = {**event.planned_payload, "_simulated_signature": evidence,
                             "signed_on": evidence["signed_on"], "metadata_payload": metadata}
    await session.flush()
    return True


async def ensure_contract_simulated_signature(session: AsyncSession, event: HrEvent) -> None:
    # Existing non-BPMS renewal actions keep their registration behavior.
    is_bpms = event.planned_payload.get("metadata_payload", {}).get("bpms_scenario") in {"contract_signing", "contract_renewal"}
    if event.event_type != "CONTRACT_SIGNING" and not is_bpms:
        return
    evidence = event.planned_payload.get("_simulated_signature")
    if not isinstance(evidence, dict) or event.workflow_instance_id is None:
        _fail("合同尚未完成模拟电子签署", "CONTRACT_SIGNATURE_REQUIRED")
    context = await _signature_context(session, event.workflow_instance_id)
    if context is None or context[1].id != event.id:
        _fail("合同签署记录与流程不一致", "CONTRACT_SIGNATURE_REQUIRED")
    instance, _, version = context
    node = next((n for n in version.definition["nodes"] if n["id"] == evidence.get("node_id") and n["type"] == "simulated_signature"), None)
    verified = await _node_evidence(session, instance, node) if node else None
    if verified is None or any(evidence.get(k) != v for k, v in verified.items()):
        _fail("模拟签署记录缺少有效节点任务依据", "CONTRACT_SIGNATURE_REQUIRED")
    if event.planned_payload.get("signed_on") != verified["signed_on"]:
        _fail("合同签署日期与节点记录不一致", "CONTRACT_SIGNATURE_REQUIRED")


async def execute_contract_signing_event(
    session: AsyncSession, event: HrEvent, actor_id: UUID, trace_id: str,
) -> dict[str, Any]:
    from hris.modules.workflow.extended_service import LifecycleService

    await ensure_contract_simulated_signature(session, event)
    service = LifecycleService(session, actor_id=actor_id, trace_id=trace_id)
    # Caller owns the event lock and transaction; delayed execution preserves effective dating.
    contract = await service.create_contract(ContractCreate.model_validate(event.planned_payload))
    return {**service._contract_snapshot(contract), "new_contract_id": str(contract.id),
            "new_contract_number": contract.contract_number, "simulation_only": True}
