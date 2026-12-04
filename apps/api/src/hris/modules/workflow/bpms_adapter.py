# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: explicit HR/workflow integration; core BPMS imports no HR ORM."""
from datetime import UTC, datetime, time
from typing import Any
from uuid import UUID
from sqlalchemy import select, or_
from hris.contracts.workflow import WorkflowStartCommand, WorkflowDecisionCommand
from hris.modules.bpms.schemas import BPMSDefinition
from hris.modules.bpms.service import fail
from hris.modules.platform.models import UserAccount, DataDictionary, DataDictionaryItem
from hris.modules.workflow.engine import resolve_engine
from hris.modules.workflow.models import WorkflowDefinition, WorkflowVersion, WorkflowInstance, WorkflowTask, ContractRecord
from hris.modules.workflow.extended_service import LifecycleService
from hris.modules.workforce.models import Person, Organization, OrganizationVersion, JobCatalog as Job, LegalEntity, Employment, EmploymentAssignment, AgreementRelationship, HrEvent
from hris.modules.workforce.organization_models import OrganizationLeader, OrganizationHrg
from hris.modules.workflow.bpms_scenarios import validate_scenario_definition


class HRWorkflowRuntime:
    async def reference_labels(self, definition: BPMSDefinition, values: dict[str, Any]) -> dict[str, str]:
        # BPMS-20261201: resolve only values already authorized by submission field policy.
        labels = {}
        models = {"person": Person, "position": Job, "legal_entity": LegalEntity, "employment": Employment, "agreement": AgreementRelationship, "contract": ContractRecord}
        for field in definition.fields:
            if field.key not in values:
                continue
            if field.type == "department":
                labels[field.key] = await self.organization_label(UUID(values[field.key]))
            elif field.type in models:
                row = await self.session.get(models[field.type], UUID(values[field.key]))
                if row:
                    labels[field.key] = self.reference_label(field.type, row)
            elif field.type == "employee_type":
                label = await self.session.scalar(select(DataDictionaryItem.name).join(DataDictionary).where(DataDictionary.code == "EMPLOYEE_TYPE", DataDictionaryItem.code == values[field.key]))
                labels[field.key] = label or values[field.key]
        return labels

    @staticmethod
    def reference_label(kind, row):
        if kind == "employment":
            return f"{row.employee_type_code} · {row.planned_start_date} · {row.status}"
        if kind == "agreement":
            return f"{row.agreement_type_code} · {row.effective_from}"
        if kind == "contract":
            return row.contract_number
        return row.display_name if kind in {"person", "user"} else row.name

    def audit(self, object_id: UUID, action: str, details: dict):
        from hris.modules.workforce.models import AuditLog
        self.session.add(AuditLog(occurred_at=datetime.now(UTC), actor_id=self.actor_id, trace_id=self.trace_id, action=action, object_type="bpms", object_id=object_id, reason=None, before_payload={}, after_payload=details, source="api"))

    async def options(self, kind: str, q: str, person_id: UUID | None = None):
        # BPMS-SCENARIOS-20261201: pick real related records instead of requiring pasted UUIDs.
        if kind == "employee_type":
            rows = (await self.session.execute(select(DataDictionaryItem.code, DataDictionaryItem.name).join(DataDictionary).where(DataDictionary.code == "EMPLOYEE_TYPE", DataDictionary.is_active.is_(True), DataDictionaryItem.is_active.is_(True), DataDictionaryItem.name.contains(q, autoescape=True)).order_by(DataDictionaryItem.sort_order, DataDictionaryItem.code).limit(100))).all()
            return [{"value": code, "label": label} for code, label in rows]
        if kind in {"employment", "agreement", "contract"}:
            if person_id is None:
                return []
            model = {"employment": Employment, "agreement": AgreementRelationship, "contract": ContractRecord}[kind]
            rows = (await self.session.scalars(select(model).where(model.person_id == person_id).order_by(model.created_at.desc(), model.id).limit(100))).all()
            return [{"value": str(row.id), "label": self.reference_label(kind, row)} for row in rows if q.casefold() in self.reference_label(kind, row).casefold()]
        if kind == "department":
            today = self.lifecycle._business_today()
            rows = (await self.session.execute(select(OrganizationVersion.organization_id, OrganizationVersion.name).where(OrganizationVersion.status == "active", OrganizationVersion.effective_from <= today, or_(OrganizationVersion.effective_to.is_(None), OrganizationVersion.effective_to >= today), OrganizationVersion.name.contains(q, autoescape=True)).order_by(OrganizationVersion.name).limit(100))).all()
            return [{"value": str(r[0]), "label": r[1]} for r in rows]
        model = {"person": Person, "department": Organization, "position": Job, "legal_entity": LegalEntity, "user": UserAccount}[kind]
        label = model.display_name if kind in {"person", "user"} else model.name
        rows = (await self.session.execute(select(model.id, label).where(label.contains(q, autoescape=True)).order_by(label, model.id).limit(100))).all()
        return [{"value": str(row[0]), "label": row[1]} for row in rows]

    async def snapshot(self, person_id: UUID):
        row = await self.assignment(person_id)
        organization = await self.organization_label(row.organization_id)
        job = await self.session.get(Job, row.job_id) if row.job_id else None
        return {"current_organization": organization, "current_position": job.name if job else "未设置"}

    async def organization_label(self, organization_id: UUID) -> str:
        today = self.lifecycle._business_today()
        name = await self.session.scalar(select(OrganizationVersion.name).where(OrganizationVersion.organization_id == organization_id, OrganizationVersion.effective_from <= today, or_(OrganizationVersion.effective_to.is_(None), OrganizationVersion.effective_to >= today)).order_by(OrganizationVersion.version.desc()).limit(1))
        return name or (await self.session.get(Organization, organization_id)).code

    async def tasks(self):
        from hris.modules.bpms.models import BPMSSubmission
        rows = (await self.session.execute(select(BPMSSubmission.id, WorkflowTask.id, WorkflowTask.node_code, WorkflowTask.status).join(WorkflowTask, WorkflowTask.workflow_instance_id == BPMSSubmission.runtime_instance_id).where(WorkflowTask.assignee_type == "user", WorkflowTask.assignee_ref == str(self.actor_id), WorkflowTask.status == "pending").order_by(WorkflowTask.created_at).limit(100))).all()
        return [{"submission_id": str(r[0]), "task_id": str(r[1]), "node_code": r[2], "status": r[3]} for r in rows]

    def __init__(self, session, actor_id: UUID, trace_id: str):
        self.session, self.actor_id = session, actor_id
        self.trace_id = trace_id
        self.lifecycle = LifecycleService(session, actor_id=actor_id, trace_id=trace_id)
        self.engine = resolve_engine(session, actor_id=actor_id, trace_id=trace_id, business_object_handler=self)

    async def on_workflow_finished(self, instance, *, approved: bool):
        if instance.business_object_type == "ats_request_approval":
            from hris.modules.workflow.ats_approval import finish_approval
            await finish_approval(self, instance, approved)
            return
        # BPMS-SCENARIOS-20261201: signature evidence is obtained from completed server tasks.
        if approved:
            from hris.modules.workflow.contract_scenarios import record_contract_simulated_signature
            from hris.modules.bpms.models import BPMSVersion
            definition = await self.session.scalar(select(BPMSVersion).join(WorkflowVersion, WorkflowVersion.workflow_definition_id == BPMSVersion.runtime_definition_id).where(WorkflowVersion.id == instance.workflow_version_id))
            if definition:
                for node in BPMSDefinition.model_validate(definition.definition).nodes:
                    if node.type == "simulated_signature":
                        await record_contract_simulated_signature(self.session, instance.id, node.id)
        await self.lifecycle.on_workflow_finished(instance, approved=approved)
        if approved and instance.business_object_type == "hr_event":
            from zoneinfo import ZoneInfo
            from hris.core.config import get_settings
            from hris.modules.platform.task_queue import TaskQueue
            event = await self.session.get(HrEvent, instance.business_object_id)
            if event and event.status == "scheduled":
                # BPMS-SCENARIOS-20261201: due effects use the existing durable worker queue.
                await TaskQueue(self.session).enqueue("bpms.hr_event.execute", {
                    "event_id": str(event.id), "actor_id": str(self.actor_id),
                }, created_by=self.actor_id, idempotency_key="bpms-event:" + str(event.id),
                    available_at=datetime.combine(event.effective_date, time.min, ZoneInfo(get_settings().business_timezone)))

    async def publish(self, version_id: UUID, definition: BPMSDefinition) -> UUID:
        validate_scenario_definition(definition)
        # BPMS-20261201: no unsafe implicit fallback to SYSTEM_ADMIN.
        if any(f.type == "attachment" for f in definition.fields):
            fail("附件控件尚未完成申请级授权适配，暂不能发布")
        if any(f.type == "dictionary" for f in definition.fields):
            fail("基础资料选择器尚未绑定资料类别，暂不能发布")
        for node in definition.nodes:
            if definition.adapter != "recruitment_request" and node.type in {"approval", "simulated_signature"} and node.assignee_kind != "fixed" and not any(f.key == "person_id" and f.type == "person" and f.required and not f.visible_when and not f.readonly for f in definition.fields):
                fail("动态审批人需要始终可见、可编辑且必填的 person_id 员工字段")
            if node.type in {"approval", "simulated_signature"} and node.assignee_kind == "fixed":
                count = len((await self.session.scalars(select(UserAccount.id).where(UserAccount.id.in_(node.assignee_ids), UserAccount.status == "active"))).all())
                if count != len(set(node.assignee_ids)) or not count:
                    fail("审批人必须是有效登录账号")
        runtime = WorkflowDefinition(code="BPMS_" + version_id.hex, name=definition.name, category="bpms", status="active", active_version=1)
        self.session.add(runtime)
        await self.session.flush()
        nodes = [{"code": n.id, "name": n.label, "node_type": "action" if n.type == "condition" else "approval" if n.type == "simulated_signature" else n.type, "sign_mode": n.sign_mode, "assignees": []} for n in definition.nodes]
        edges = []
        for edge in definition.edges:
            condition = None
            if edge.condition:
                condition = {"mode": edge.condition.mode, "rules": [{"path": "values." + r.field, "operator": r.operator, **({"value": r.value} if r.operator != "exists" else {})} for r in edge.condition.rules]}
            edges.append({"source": edge.source, "target": edge.target, "condition": condition})
        self.session.add(WorkflowVersion(workflow_definition_id=runtime.id, version=1, status="active", definition={"nodes": nodes, "edges": edges}, change_reason="BPMS-20261201 发布不可变版本"))
        await self.session.flush()
        return runtime.id

    async def employment(self, person_id: UUID):
        rows = (await self.session.scalars(select(Employment).where(Employment.person_id == person_id, Employment.status == "active"))).all()
        if len(rows) != 1:
            fail("员工必须有且仅有一条有效雇佣关系")
        return rows[0]

    async def assignment(self, person_id: UUID):
        employment = await self.employment(person_id)
        today = self.lifecycle._business_today()
        row = await self.session.scalar(select(EmploymentAssignment).where(EmploymentAssignment.employment_id == employment.id, EmploymentAssignment.relation_type == "primary", EmploymentAssignment.effective_from <= today, or_(EmploymentAssignment.effective_to.is_(None), EmploymentAssignment.effective_to >= today)).order_by(EmploymentAssignment.version.desc()).limit(1))
        if row is None:
            fail("员工没有当前主任职，无法解析负责人")
        return row

    async def validate_references(self, definition: BPMSDefinition, values: dict[str, Any]) -> dict[str, Any]:
        models = {"person": Person, "department": Organization, "position": Job, "legal_entity": LegalEntity, "employment": Employment, "agreement": AgreementRelationship, "contract": ContractRecord}
        for field in definition.fields:
            value = values.get(field.key)
            if value is None or value == "":
                continue
            if field.type in {"attachment", "dictionary"}:
                fail("当前控件未完成安全适配")
            if field.type in models:
                try:
                    key = UUID(str(value))
                except ValueError:
                    fail(field.label + "引用无效")
                record = await self.session.get(models[field.type], key)
                if record is None:
                    fail(field.label + "记录不存在")
                if field.type in {"employment", "agreement", "contract"} and (not values.get("person_id") or str(record.person_id) != str(values["person_id"])):
                    fail(field.label + "不属于所选人员")
            elif field.type == "employee_type":
                found = await self.session.scalar(select(DataDictionaryItem.id).join(DataDictionary).where(DataDictionary.code == "EMPLOYEE_TYPE", DataDictionary.is_active.is_(True), DataDictionaryItem.code == value, DataDictionaryItem.is_active.is_(True)))
                if found is None:
                    fail("员工类型不存在或已禁用")
        trusted = {}
        if values.get("person_id") and any(f.readonly and f.key in {"current_organization", "current_position"} for f in definition.fields):
            assignment = await self.assignment(UUID(str(values["person_id"])))
            organization = await self.organization_label(assignment.organization_id)
            job = await self.session.get(Job, assignment.job_id) if assignment.job_id else None
            for field in definition.fields:
                if field.key == "current_organization" and field.readonly:
                    trusted[field.key] = organization
                if field.key == "current_position" and field.readonly:
                    trusted[field.key] = job.name if job else "未设置"
        return trusted

    async def start(self, definition_id: UUID, submission_id: UUID, definition: BPMSDefinition, values: dict[str, Any]) -> UUID:
        if definition.adapter != "generic":
            from hris.core.licensing.guard import ensure_write_allowed
            from hris.modules.platform.dependencies import ensure_permissions
            await ensure_write_allowed("lifecycle", session=self.session)
            actor = await self.session.get(UserAccount, self.actor_id)
            await ensure_permissions(actor, self.session, "LIFECYCLE_ADMIN")
            if definition.adapter == "onboarding":
                await ensure_permissions(actor, self.session, "ONBOARDING_INITIATE")
        assignees = {}
        for node in definition.nodes:
            if node.type not in {"approval", "simulated_signature"}:
                continue
            ids = list(node.assignee_ids)
            if node.assignee_kind != "fixed":
                if not values.get("person_id") and definition.adapter != "recruitment_request":
                    fail("动态审批人需要 person_id 员工字段")
                if definition.adapter in {"preboarding", "intern_conversion", "outsource_conversion", "recruitment_request"}:
                    organization_id = UUID(str(values["organization_id"]))
                elif definition.adapter == "onboarding":
                    planned = await self.session.get(Employment, UUID(str(values["employment_id"])))
                    if planned is None or str(planned.person_id) != str(values["person_id"]):
                        fail("到岗确认的雇佣关系无效")
                    organization_id = await self.session.scalar(select(EmploymentAssignment.organization_id).where(EmploymentAssignment.employment_id == planned.id, EmploymentAssignment.relation_type == "primary", EmploymentAssignment.effective_from <= planned.planned_start_date, or_(EmploymentAssignment.effective_to.is_(None), EmploymentAssignment.effective_to >= planned.planned_start_date)).limit(1))
                    if organization_id is None:
                        fail("待入职员工未配置计划主任职")
                else:
                    assignment = await self.assignment(UUID(str(values["person_id"])))
                    organization_id = assignment.organization_id
                model = OrganizationLeader if node.assignee_kind == "department_head" else OrganizationHrg
                today = self.lifecycle._business_today()
                ids = list((await self.session.scalars(select(UserAccount.id).join(model, model.person_id == UserAccount.person_id).where(model.organization_id == organization_id, model.status == "active", model.effective_from <= today, or_(model.effective_to.is_(None), model.effective_to >= today), UserAccount.status == "active"))).all())
            else:
                ids = list((await self.session.scalars(select(UserAccount.id).where(UserAccount.id.in_(ids), UserAccount.status == "active"))).all())
            if not ids:
                fail(node.label + "没有有效审批账号，申请被阻断")
            assignees[node.id] = [{"assignee_type": "user", "assignee_ref": str(i)} for i in sorted(set(ids), key=str)]
        object_type, object_id = "bpms_submission", submission_id
        if definition.adapter == "recruitment_request":
            object_type = "ats_request_approval"
        elif definition.adapter in {"contract_signing", "contract_renewal"}:
            from hris.modules.workflow.contract_scenarios import prepare_contract_scenario
            object_type, object_id = await prepare_contract_scenario(self.session, self.actor_id, self.trace_id, submission_id, definition.adapter, values)
        elif definition.adapter != "generic":
            from hris.modules.workflow.lifecycle_scenarios import prepare_scenario
            scenario_values = dict(values)
            if definition.adapter in {"intern_conversion", "outsource_conversion"}:
                scenario_values["source_relation_id"] = values.get("employment_id") if values.get("source_relation_type") == "employment" else values.get("agreement_relationship_id")
            object_type, object_id = await prepare_scenario(self.session, self.actor_id, self.trace_id, submission_id, definition.adapter, scenario_values)
        instance = await self.engine.start_workflow(WorkflowStartCommand(definition_id, object_type, object_id, {"values": values, "assignees": assignees}))
        return instance.id

    async def detail(self, instance_id: UUID) -> dict[str, Any]:
        instance, tasks = await self.engine.get_instance_detail(instance_id)
        business = {}
        if instance.business_object_type == "ats_request_approval":
            from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
            from hris.modules.workforce.models import RecruitmentChange
            change = await self.session.get(RecruitmentChange, instance.business_object_id)
            if change:
                version = await self.session.scalar(select(BPMSVersion).join(BPMSSubmission,
                    BPMSSubmission.version_id == BPMSVersion.id).where(BPMSSubmission.id == change.submission_id))
                defined = {field["key"] for field in version.definition["fields"]}
                # 仅补充模板未定义的信息，不可旁路节点权限返回整份提案。
                business["recruitment_change"] = {"change_reason": change.reason, **{
                    key: change.proposed.get(key) for key in ("campus_batch_code", "target_month") if key not in defined}}
                from hris.modules.workflow.ats_request_contacts import change_contact_labels
                business["recruitment_change"].update(await change_contact_labels(self.session, change.proposed, defined))
                if "work_location_codes" not in defined and "work_location_codes" in change.proposed:
                    # 展示拟议的地点，而非提前覆盖对外职位；模板隐藏字段不通过附加信息泄露。
                    from hris.modules.platform.work_locations import location_options
                    from hris.modules.platform.models import DataDictionaryItem
                    codes = change.proposed["work_location_codes"]
                    names = dict((await self.session.execute(location_options(False).where(DataDictionaryItem.code.in_(codes)))).all())
                    business["recruitment_change"]["work_location_names"] = [names.get(code, code) for code in codes]
        if instance.business_object_type == "hr_event":
            event = await self.session.get(HrEvent, instance.business_object_id)
            if event:
                business = {"business_status": event.status, "business_effective_date": event.effective_date.isoformat(),
                            "signature_status": "simulated_signed" if event.planned_payload.get("_simulated_signature") else "not_signed"}
        return {"status": instance.status, "current_node": instance.current_node_code, **business, "tasks": [{"id": str(t.id), "node_code": t.node_code, "assignee_id": t.assignee_ref, "status": t.status, "decision": t.decision} for t in tasks]}

    async def decide(self, instance_id: UUID, task_id: UUID, decision: str, comment: str | None, values: dict[str, Any]) -> None:
        instance = await self.session.get(WorkflowInstance, instance_id, with_for_update=True)
        task = await self.session.get(WorkflowTask, task_id, with_for_update=True)
        if task is None or task.workflow_instance_id != instance_id or task.assignee_type != "user" or task.assignee_ref != str(self.actor_id):
            fail("无权办理此审批任务", 403)
        instance.context = {**instance.context, "values": values}
        await self.engine.decide_task(task_id, WorkflowDecisionCommand(decision, comment))
        await self.session.flush()
        if decision == "approve":
            from hris.modules.workflow.contract_scenarios import record_contract_simulated_signature
            await record_contract_simulated_signature(self.session, instance_id, task.node_code)
