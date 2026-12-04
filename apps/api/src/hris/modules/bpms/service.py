# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: version protection and serialized/idempotent command boundary."""
import hashlib
import json
from typing import Any
from uuid import UUID
from sqlalchemy import select, text, func
from sqlalchemy.ext.asyncio import AsyncSession
from hris.core.errors import ApiError
from hris.core.licensing.guard import ensure_write_allowed
from hris.modules.bpms.models import BPMSVersion, BPMSSubmission
from hris.modules.bpms.runtime import Runtime
from hris.modules.bpms.schemas import BPMSDefinition
from hris.modules.bpms.validation import validate_definition, validate_values


def fail(message: str, status: int = 422) -> None:
    raise ApiError(status_code=status, code="BPMS_INVALID", message=message)


class BPMSService:
    def __init__(self, session: AsyncSession, actor_id: UUID, runtime: Runtime):
        self.session, self.actor_id, self.runtime = session, actor_id, runtime

    async def lock(self, key: str) -> None:
        await self.session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": "bpms:" + key})

    def audit(self, object_id: UUID, action: str, **details: Any) -> None:
        self.runtime.audit(object_id, action, details)

    async def get(self, version_id: UUID) -> BPMSVersion:
        row = await self.session.get(BPMSVersion, version_id, with_for_update=True)
        if row is None:
            fail("流程版本不存在", 404)
        return row

    async def save(self, definition: BPMSDefinition, version_id: UUID | None = None, revision: int | None = None) -> BPMSVersion:
        await ensure_write_allowed("workflow", session=self.session)
        await self.lock("definition:" + definition.code)
        if version_id:
            row = await self.get(version_id)
            if row.status != "draft" or row.revision != revision or row.code != definition.code:
                fail("已发布版本不可修改，或草稿已被更新，请刷新后重试", 409)
            row.definition = definition.model_dump(mode="json")
            row.revision += 1
        else:
            version = (await self.session.scalar(select(func.max(BPMSVersion.version)).where(BPMSVersion.code == definition.code)) or 0) + 1
            row = BPMSVersion(code=definition.code, version=version, definition=definition.model_dump(mode="json"), created_by=self.actor_id)
            self.session.add(row)
        await self.session.flush()
        self.audit(row.id, "save", revision=row.revision)
        return row

    async def publish(self, version_id: UUID, revision: int) -> BPMSVersion:
        await ensure_write_allowed("workflow", session=self.session)
        row = await self.get(version_id)
        if row.status == "published":
            return row
        if row.revision != revision:
            fail("草稿已被更新，请刷新", 409)
        definition = BPMSDefinition.model_validate(row.definition)
        validate_definition(definition, supported_nodes={"start", "approval", "simulated_signature", "condition", "end"})
        row.runtime_definition_id = await self.runtime.publish(row.id, definition)
        row.status = "published"
        self.audit(row.id, "publish", version=row.version)
        await self.session.flush()
        return row

    async def submit(self, version_id: UUID, values: dict[str, Any], key: UUID, *, bound_adapter: str | None = None,
                     server_defaults: dict[str, Any] | None = None) -> BPMSSubmission:
        await ensure_write_allowed("workflow", session=self.session)
        await self.lock(f"submit:{self.actor_id}:{key}")
        row = await self.get(version_id)
        if row.status != "published" or not row.runtime_definition_id:
            fail("只能提交已发布流程", 409)
        definition = BPMSDefinition.model_validate(row.definition)
        # ATS 的单据内容只能由绑定入口装载，通用申请不能代替提报。
        if bound_adapter and bound_adapter != definition.adapter:
            fail("此流程版本不是招聘需求审批")
        if definition.adapter == "recruitment_request" and bound_adapter is None:
            fail("请从招聘需求发起审批", 403)
        effective = {**values, **(server_defaults or {})}
        checksum = hashlib.sha256(json.dumps([str(version_id), effective], sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        previous = await self.session.scalar(select(BPMSSubmission).where(BPMSSubmission.created_by == self.actor_id, BPMSSubmission.idempotency_key == key))
        if previous:
            if previous.checksum != checksum:
                fail("幂等键已用于不同申请", 409)
            return previous
        trusted = await self.runtime.validate_references(definition, effective)
        cleaned = validate_values(definition, values, trusted_values=trusted, server_defaults=server_defaults)
        submission = BPMSSubmission(version_id=row.id, created_by=self.actor_id, idempotency_key=key, checksum=checksum, values=cleaned, submitted_values=dict(cleaned))
        self.session.add(submission)
        await self.session.flush()
        submission.runtime_instance_id = await self.runtime.start(row.runtime_definition_id, submission.id, definition, cleaned)
        self.audit(submission.id, "submit", version_id=str(row.id))
        return submission

    async def detail(self, submission_id: UUID) -> dict[str, Any]:
        row = await self.session.get(BPMSSubmission, submission_id, with_for_update=True)
        if row is None:
            fail("申请不存在", 404)
        detail = await self.runtime.detail(row.runtime_instance_id)
        mine = [task for task in detail["tasks"] if task["assignee_id"] == str(self.actor_id)]
        if row.created_by != self.actor_id and not mine:
            fail("没有查看此申请的权限", 403)
        version = await self.get(row.version_id)
        definition = BPMSDefinition.model_validate(version.definition)
        permissions = {}
        if mine:
            assigned = {task["node_code"] for task in mine}
            nodes = [n for n in definition.nodes if n.id in assigned]
            permissions = {field.key: "hidden" for field in definition.fields if any(n.field_permissions.get(field.key) == "hidden" for n in nodes)}
        values = {key: value for key, value in row.values.items() if permissions.get(key) != "hidden"}
        # BPMS-SCENARIOS-20261201: derived metadata must respect the source field policy too.
        if permissions.get("effective_date") == "hidden":
            detail.pop("business_effective_date", None)
        labels = await self.runtime.reference_labels(definition, values)
        return {"id": str(row.id), "version_id": str(row.version_id), "definition": definition.model_dump(mode="json"), "values": values, "value_labels": labels, **detail}

    async def decide(self, submission_id: UUID, task_id: UUID, decision: str, comment: str | None, values: dict[str, Any]) -> dict[str, Any]:
        await ensure_write_allowed("workflow", session=self.session)
        await self.lock("decision:" + str(submission_id))
        await self.detail(submission_id)
        row = await self.session.get(BPMSSubmission, submission_id)
        detail = await self.runtime.detail(row.runtime_instance_id)
        task = next((t for t in detail["tasks"] if t["id"] == str(task_id)), None)
        if not task or task["assignee_id"] != str(self.actor_id):
            fail("只能办理分配给本账号的审批任务", 403)
        command_checksum = hashlib.sha256(json.dumps([str(self.actor_id), decision, comment, values], sort_keys=True, allow_nan=False).encode()).hexdigest()
        if task["status"] != "pending":
            if row.decision_checksums.get(str(task_id)) == command_checksum:
                return await self.detail(submission_id)
            fail("任务已处理", 409)
        version = await self.get(row.version_id)
        definition = BPMSDefinition.model_validate(version.definition)
        node = next(n for n in definition.nodes if n.id == task["node_code"])
        permissions = {f.key: node.field_permissions.get(f.key, "readonly") for f in definition.fields}
        if definition.adapter != "generic" and values:
            fail("人事申请审批阶段不可修改业务字段")
        cleaned = validate_values(definition, values, previous=row.values, permissions=permissions)
        await self.runtime.validate_references(definition, cleaned)
        changed = sorted(k for k in set(row.values) | set(cleaned) if row.values.get(k) != cleaned.get(k))
        before_digest = hashlib.sha256(json.dumps(row.values, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        after_digest = hashlib.sha256(json.dumps(cleaned, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        row.values = cleaned
        await self.runtime.decide(row.runtime_instance_id, task_id, decision, comment, cleaned)
        row.decision_checksums = {**row.decision_checksums, str(task_id): command_checksum}
        self.audit(row.id, "decision", task_id=str(task_id), decision=decision, changed_fields=changed, before_digest=before_digest, after_digest=after_digest)
        return await self.detail(submission_id)
