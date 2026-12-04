# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: synthetic-only contract signing evidence and effective-date tests."""
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from hris.core.errors import ApiError
from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
from hris.modules.workflow.contract_scenarios import (
    ensure_contract_simulated_signature, prepare_contract_scenario,
    record_contract_simulated_signature,
)
from hris.modules.workflow.extended_service import LifecycleService
from hris.modules.workflow.extended_schemas import ContractCreate
from hris.modules.workflow.models import (
    ContractRecord, WorkflowDefinition, WorkflowInstance, WorkflowTask, WorkflowVersion,
)
from hris.modules.workforce.models import Employment, HrEvent, Person

pytestmark = pytest.mark.asyncio


async def context(session, *, adapter="contract_signing", sign_mode="all", days=0):
    actor = uuid4()
    service = LifecycleService(session, actor_id=actor, trace_id="synthetic-contract")
    today = service._business_today()
    person = Person(employee_number="956789", legal_name="Synthetic signer", display_name="Synthetic signer", status="active")
    session.add(person)
    await session.flush()
    values = {"person_id": str(person.id), "contract_type_code": "LABOR", "contract_number": "SYN-BPMS-SIGN",
              "effective_date": (today + timedelta(days=days)).isoformat(), "reason": "Synthetic signing"}
    if adapter == "contract_renewal":
        old = await service.create_contract(ContractCreate(person_id=person.id, contract_type_code="LABOR",
            contract_number="SYN-BPMS-PREVIOUS", effective_from=today-timedelta(days=100),
            effective_to=today-timedelta(days=1), change_reason="Synthetic original"))
        values["contract_id"] = str(old.id)
    submission_id = uuid4()
    _, event_id = await prepare_contract_scenario(session, actor, "synthetic-contract", submission_id, adapter, values)
    event = await session.get(HrEvent, event_id)
    runtime_definition = WorkflowDefinition(code="SYN-SIGN", name="Synthetic signing", category="bpms", status="active", active_version=1)
    session.add(runtime_definition)
    await session.flush()
    runtime_version = WorkflowVersion(workflow_definition_id=runtime_definition.id, version=1, status="active", definition={}, change_reason="Synthetic")
    version = BPMSVersion(code="SYN-SIGN", version=1, status="published", created_by=actor,
        definition={"adapter": adapter, "nodes": [{"id": "sign", "type": "simulated_signature", "sign_mode": sign_mode}]})
    session.add_all([runtime_version, version])
    await session.flush()
    instance = WorkflowInstance(instance_number="SYN-SIGN", workflow_version_id=runtime_version.id,
        business_object_type="hr_event", business_object_id=event.id, status="running", current_node_code="sign",
        started_by=actor, started_at=datetime.now(UTC), context={})
    session.add(instance)
    await session.flush()
    event.workflow_instance_id = instance.id
    submission = BPMSSubmission(id=submission_id, version_id=version.id, created_by=actor, idempotency_key=uuid4(),
        checksum="0"*64, values=values, submitted_values=values, runtime_instance_id=instance.id)
    tasks = [WorkflowTask(workflow_instance_id=instance.id, node_code="sign", sign_mode=sign_mode,
        assignee_type="user", assignee_ref=str(uuid4()), status="pending") for _ in range(2)]
    session.add_all([submission, *tasks])
    await session.flush()
    return service, event, instance, tasks, values


def approve(task):
    task.status, task.decision = "approved", "approve"
    task.decided_by, task.decided_at = uuid4(), datetime.now(UTC)


async def test_signing_requires_server_task_evidence_and_is_idempotent(db_session):
    service, event, instance, tasks, values = await context(db_session)
    assert await db_session.scalar(select(func.count()).select_from(ContractRecord)) == 0
    retry = await prepare_contract_scenario(db_session, uuid4(), "synthetic", event.idempotency_key, "contract_signing", values)
    assert retry == ("hr_event", event.id)
    event.status = "ready"
    with pytest.raises(ApiError, match="模拟电子签署"):
        await service._execute_hr_event_if_due(event)
    approve(tasks[0])
    assert not await record_contract_simulated_signature(db_session, instance.id, "sign")
    approve(tasks[1])
    assert await record_contract_simulated_signature(db_session, instance.id, "sign")
    await ensure_contract_simulated_signature(db_session, event)
    assert await service._execute_hr_event_if_due(event)
    assert not await service._execute_hr_event_if_due(event)
    contract = await db_session.get(ContractRecord, UUID(event.actual_payload["new_contract_id"]))
    assert contract.signed_on == service._business_today()
    assert contract.metadata_payload["simulated_signature"]["simulation_only"] is True
    assert await db_session.scalar(select(func.count()).select_from(ContractRecord)) == 1


async def test_future_signed_contract_waits_for_effective_date(db_session):
    service, event, instance, tasks, _ = await context(db_session, days=10, sign_mode="any")
    event.status = "ready"
    with pytest.raises(ApiError):
        await service._execute_hr_event_if_due(event)
    approve(tasks[0])
    tasks[1].status = "cancelled"
    assert await record_contract_simulated_signature(db_session, instance.id, "sign")
    event.status = "ready"
    assert not await service._execute_hr_event_if_due(event)
    assert event.status == "scheduled"
    assert await db_session.scalar(select(func.count()).select_from(ContractRecord)) == 0
    assert await service._execute_hr_event_if_due(event, event.effective_date)


async def test_renewal_preserves_lineage_and_server_signature(db_session):
    service, event, instance, tasks, _ = await context(db_session, adapter="contract_renewal")
    event.status = "ready"
    with pytest.raises(ApiError):
        await service._execute_hr_event_if_due(event)
    for task in tasks:
        approve(task)
    assert await record_contract_simulated_signature(db_session, instance.id, "sign")
    assert await service._execute_hr_event_if_due(event)
    successor = await db_session.get(ContractRecord, UUID(event.actual_payload["new_contract_id"]))
    assert str(successor.predecessor_contract_id) == str(event.object_id)
    assert successor.signed_on == service._business_today()
    assert successor.metadata_payload["simulated_signature"]["simulation_only"] is True


async def test_forged_signature_and_foreign_contract_person_are_rejected(db_session):
    _, event, _, _, values = await context(db_session, adapter="contract_renewal")
    for override in ({"signed_on": "2000-01-01"}, {"_simulated_signature": {"simulation_only": True}}, {"person_id": str(uuid4())}):
        with pytest.raises(ApiError):
            await prepare_contract_scenario(db_session, uuid4(), "synthetic", uuid4(), "contract_renewal", {**values, **override})
    event.planned_payload = {**event.planned_payload, "_simulated_signature": {"node_id": "sign", "simulation_only": True}}
    with pytest.raises(ApiError):
        await ensure_contract_simulated_signature(db_session, event)


async def test_signing_rejects_employment_owned_by_other_person(db_session):
    service, _, _, _, values = await context(db_session)
    other = Person(employee_number="956788", legal_name="Synthetic other", display_name="Synthetic other", status="active")
    db_session.add(other)
    await db_session.flush()
    employment = Employment(person_id=other.id, employee_type_code="REGULAR", status="active",
                            planned_start_date=service._business_today(), version=1)
    db_session.add(employment)
    await db_session.flush()
    with pytest.raises(ApiError) as caught:
        await prepare_contract_scenario(db_session, uuid4(), "synthetic", uuid4(), "contract_signing",
                                        {**values, "employment_id": str(employment.id)})
    assert caught.value.code == "CONTRACT_RELATION_PERSON_MISMATCH"
