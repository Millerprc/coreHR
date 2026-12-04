# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-SCENARIOS-20261201: full HTTP authoring, approval and business-effect wiring."""
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from enterprise_support import requires_enterprise
from hris.modules.bpms.models import BPMSSubmission
from hris.modules.platform.models import UserAccount
from hris.modules.platform.task_models import BackgroundTask
from hris.modules.workflow.models import ContractRecord, WorkflowInstance
from hris.modules.workflow.extended_schemas import ContractCreate
from hris.modules.workforce.models import Employment, HrEvent
from .test_lifecycle_scenarios import seed, add_employment

pytestmark = pytest.mark.asyncio


async def start(client, session, headers, scene, values, *, hide_date=False):
    actor = await session.scalar(select(UserAccount).where(UserAccount.username == "synthetic-admin"))
    catalog = await client.get("/api/v1/bpms/scenarios", headers=headers)
    assert catalog.status_code == 200, catalog.text
    definition = next(item["definition"] for item in catalog.json()["items"] if item["code"] == scene)
    definition["code"] = "SCENE_" + uuid4().hex
    for node in definition["nodes"]:
        if node["type"] in {"approval", "simulated_signature"}:
            node["assignee_ids"] = [str(actor.id)]
            if hide_date:
                node["field_permissions"]["effective_date"] = "hidden"
    created = await client.post("/api/v1/bpms/versions", headers=headers, json=definition)
    assert created.status_code == 201, created.text
    root = "/api/v1/bpms/versions/" + created.json()["id"]
    published = await client.post(root + "/publish", headers=headers, json={"revision": 1})
    assert published.status_code == 200, published.text
    fields = {field["key"] for field in definition["fields"]}
    command = {"values": {k: v for k, v in values.items() if k in fields}, "idempotency_key": str(uuid4())}
    submitted = await client.post(root + "/submissions", headers=headers, json=command)
    assert submitted.status_code == 201, submitted.text
    retry = await client.post(root + "/submissions", headers=headers, json=command)
    assert retry.json()["id"] == submitted.json()["id"]
    return "/api/v1/bpms/submissions/" + submitted.json()["id"]


async def approve(client, path, headers):
    detail = await client.get(path, headers=headers)
    assert detail.status_code == 200, detail.text
    task = next(t for t in detail.json()["tasks"] if t["status"] == "pending")
    command = {"task_id": task["id"], "decision": "approve", "comment": "Synthetic confirmation"}
    result = await client.post(path + "/decisions", headers=headers, json=command)
    assert result.status_code == 200, result.text
    duplicate = await client.post(path + "/decisions", headers=headers, json=command)
    assert duplicate.status_code == 200, duplicate.text
    return result.json()


@pytest.mark.parametrize("scene,future", [("contract_signing", False), ("contract_renewal", False), ("contract_signing", True)])
@requires_enterprise
async def test_contract_http_signing_and_due_worker(business_client, db_session, admin_token, monkeypatch, scene, future):
    service, person, values = await seed(db_session, admin_token)
    today = service._business_today()
    values.update(contract_type_code="LABOR", contract_number="HTTP_" + uuid4().hex,
                  legal_entity_id=values["contract_legal_entity_id"], effective_date=(today + timedelta(days=5 if future else 0)).isoformat())
    if scene == "contract_renewal":
        old = await service.create_contract(ContractCreate(person_id=person.id, contract_type_code="LABOR", contract_number="OLD_" + uuid4().hex,
            effective_from=today-timedelta(days=100), effective_to=today-timedelta(days=1), change_reason="Synthetic old"))
        values["contract_id"] = str(old.id)
    headers = {"Authorization": "Bearer " + admin_token}
    path = await start(business_client, db_session, headers, scene, values)
    after_approval = await approve(business_client, path, headers)
    assert after_approval["status"] == "running"
    assert after_approval["signature_status"] == "not_signed"
    assert await db_session.scalar(select(ContractRecord.id).where(ContractRecord.contract_number == values["contract_number"])) is None
    signed = await approve(business_client, path, headers)
    assert signed["status"] == "completed"
    assert signed["signature_status"] == "simulated_signed"
    submission = await db_session.get(BPMSSubmission, UUID(path.rsplit("/", 1)[1]))
    instance = await db_session.get(WorkflowInstance, submission.runtime_instance_id)
    event = await db_session.get(HrEvent, instance.business_object_id)
    if future:
        assert signed["business_status"] == "scheduled"
        task = await db_session.scalar(select(BackgroundTask).where(BackgroundTask.idempotency_key == "bpms-event:" + str(event.id)))
        assert task is not None
        from hris.modules.platform.task_handlers import _execute_bpms_hr_event
        from hris.modules.workflow.extended_service import LifecycleService
        monkeypatch.setattr(LifecycleService, "_business_today", staticmethod(lambda: event.effective_date))
        assert (await _execute_bpms_hr_event(db_session, task))["executed"] is True
        assert (await _execute_bpms_hr_event(db_session, task))["already_completed"] is True
    else:
        assert signed["business_status"] == "completed"
    contract = await db_session.scalar(select(ContractRecord).where(ContractRecord.contract_number == values["contract_number"]))
    assert contract is not None and contract.signed_on == today
    assert contract.metadata_payload["simulated_signature"]["simulation_only"] is True


@requires_enterprise
async def test_preboarding_and_onboarding_are_distinct_http_flows(business_client, db_session, admin_token):
    service, person, values = await seed(db_session, admin_token)
    values["planned_start_date"] = service._business_today().isoformat()
    headers = {"Authorization": "Bearer " + admin_token}
    path = await start(business_client, db_session, headers, "preboarding", values)
    await approve(business_client, path, headers)
    employment = await db_session.scalar(select(Employment).where(Employment.person_id == person.id))
    assert employment.status == "pending_start"
    values["employment_id"] = str(employment.id)
    path = await start(business_client, db_session, headers, "onboarding", values)
    await approve(business_client, path, headers)
    assert employment.status == "active"


@pytest.mark.parametrize("scene", ["confirmation", "transfer", "secondment", "concurrent_assignment", "termination", "handover", "intern_conversion", "outsource_conversion"])
@requires_enterprise
async def test_other_lifecycle_templates_execute(business_client, db_session, admin_token, scene):
    service, person, values = await seed(db_session, admin_token)
    old, _ = await add_employment(db_session, person, values, service._business_today()-timedelta(days=20))
    values.update(employment_id=str(old.id), source_relation_type="employment", handover_items="Synthetic handover item", end_reason_code="PERSONAL")
    path = await start(business_client, db_session, {"Authorization": "Bearer " + admin_token}, scene, values)
    result = await approve(business_client, path, {"Authorization": "Bearer " + admin_token})
    assert result["business_status"] == "completed"


@requires_enterprise
async def test_hidden_effective_date_has_no_derived_metadata_leak(business_client, db_session, admin_token):
    service, person, values = await seed(db_session, admin_token)
    old, _ = await add_employment(db_session, person, values, service._business_today()-timedelta(days=20))
    values["employment_id"] = str(old.id)
    headers = {"Authorization": "Bearer " + admin_token}
    path = await start(business_client, db_session, headers, "confirmation", values, hide_date=True)
    detail = await business_client.get(path, headers=headers)
    assert "effective_date" not in detail.json()["values"]
    assert "business_effective_date" not in detail.json()
