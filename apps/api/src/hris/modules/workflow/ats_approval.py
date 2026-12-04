# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS：单据提报是唯一启动入口，流程完成只回写审批结果，不发布职位。"""
from uuid import UUID

from sqlalchemy import select

from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
from hris.modules.bpms.service import fail
from hris.modules.workforce.models import RecruitmentChange, RecruitmentRequest
from hris.modules.workflow.ats_requests import check_change_allowed, snapshot, validate_references
from hris.modules.workflow.ats_request_contacts import CONTACT_FIELDS, keep_omitted, validate_contacts
from hris.modules.workflow.extended_schemas import ATSRecruitmentRequestWrite
from hris.modules.workflow.bpms_scenarios import SCENARIOS


def bound_values(request, number, extra):
    standard = {}
    for field in SCENARIOS["recruitment_request"][3]:
        value = number if field.key == "request_number" else getattr(request, field.key)
        standard[field.key] = (float(value) if field.key in {"salary_min", "salary_max"} else
                               value if field.type == "number" or value is None else str(value))
    if extra.keys() & standard.keys():
        fail("需求单字段由服务器带入，不允许在审批表覆写")
    return {**standard, **extra}


async def submit_request(bpms, request_id: UUID, version_id: UUID, extra: dict, key: UUID):
    request = await bpms.session.scalar(select(RecruitmentRequest).where(
        RecruitmentRequest.id == request_id).with_for_update())
    if request is None or not request.recruitment_type_code:
        fail("ATS 招聘需求不存在", 404)
    values = bound_values(request, request.request_number, extra)
    previous = await bpms.session.scalar(select(BPMSSubmission).where(
        BPMSSubmission.created_by == bpms.actor_id, BPMSSubmission.idempotency_key == key))
    if previous is not None and previous.id != request.bpms_submission_id:
        fail("此提交标识已经使用，请重新发起", 409)
    if previous is None:
        if request.status not in {"draft", "rejected"}:
            fail("只有草稿或已驳回需求可提交审批", 409)
        await validate_references(bpms.session, request)
    submission = await bpms.submit(version_id, values, key, bound_adapter="recruitment_request")
    if previous is None:
        request.bpms_submission_id = submission.id
        request.workflow_instance_id = submission.runtime_instance_id
        request.status = "submitted"
        bpms.audit(request.id, "ats_submit", submission_id=str(submission.id))
    return submission


async def change_version(db, request_id):
    # 已发布需求再次走原流程；同一模板若发布了新版，采用最新已发布版本。
    original_code = (select(BPMSVersion.code).join(BPMSSubmission, BPMSSubmission.version_id == BPMSVersion.id)
        .join(RecruitmentRequest, RecruitmentRequest.bpms_submission_id == BPMSSubmission.id)
        .where(RecruitmentRequest.id == request_id, RecruitmentRequest.status == "published")
        .correlate(None).scalar_subquery())
    version = await db.scalar(select(BPMSVersion).where(BPMSVersion.code == original_code,
        BPMSVersion.status == "published", BPMSVersion.definition["adapter"].as_string() == "recruitment_request")
        .order_by(BPMSVersion.version.desc()).limit(1))
    if version is None:
        fail("原招聘需求审批流程没有可用的已发布版本", 409)
    return version


async def submit_change(bpms, request_id, payload):
    request = await bpms.session.get(RecruitmentRequest, request_id, with_for_update=True)
    if not request:
        fail("招聘需求不存在", 404)
    previous = await bpms.session.scalar(select(BPMSSubmission).where(
        BPMSSubmission.created_by == bpms.actor_id, BPMSSubmission.idempotency_key == payload.idempotency_key))
    proposal = keep_omitted(payload.proposed, request)
    proposed = proposal.model_dump(mode="json")
    if previous:
        change = await bpms.session.get(RecruitmentChange, previous.id)
        original = dict(change.proposed) if change else {}
        for key in CONTACT_FIELDS:
            original.setdefault(key, [])
        if not change or (change.request_id, change.base_revision, change.reason, original) != (
                request_id, payload.expected_revision, payload.change_reason, proposed):
            fail("此提交标识已用于其他招聘变更", 409)
        version = await bpms.get(previous.version_id)
    else:
        check_change_allowed(request, payload.expected_revision, payload.proposed)
        version = await change_version(bpms.session, request_id)
        await validate_contacts(bpms.session, proposal, request)
        await validate_references(bpms.session, payload.proposed)
    if version.id != payload.version_id:
        fail("原审批模板版本已更新，请刷新后重试", 409)
    # 可选模板字段与提案同名时是同一个事实，客户端的自定义表单不得覆盖它。
    fields = {field["key"] for field in version.definition["fields"]}
    defaults = {key: proposed[key] for key in ("target_month", "campus_batch_code") if key in fields}
    if any(payload.values[key] != value for key, value in defaults.items() if key in payload.values):
        fail("目标月份及校招批次由招聘变更提案带入，不允许在审批表覆写")
    extra = {key: value for key, value in payload.values.items() if key not in defaults}
    submission = await bpms.submit(payload.version_id, bound_values(payload.proposed, request.request_number, extra),
                                   payload.idempotency_key, bound_adapter="recruitment_request", server_defaults=defaults)
    if not previous:
        bpms.session.add(RecruitmentChange(submission_id=submission.id, request_id=request.id,
            base_revision=request.revision, reason=payload.change_reason, proposed=proposed))
        request.pending_change_submission_id = submission.id
        bpms.audit(request.id, "ats_change_submit", submission_id=str(submission.id), revision=request.revision)
    return submission


async def finish_approval(runtime, instance, approved: bool):
    change = await runtime.session.get(RecruitmentChange, instance.business_object_id)
    if change:
        request = await runtime.session.get(RecruitmentRequest, change.request_id, with_for_update=True)
        submission = await runtime.session.get(BPMSSubmission, change.submission_id)
        if (submission.runtime_instance_id != instance.id or request.pending_change_submission_id != change.submission_id
                or request.status != "published" or request.revision != change.base_revision):
            fail("招聘需求变更与当前版本不匹配，无法回写", 409)
        before = snapshot(request)
        if approved:
            proposed = keep_omitted(ATSRecruitmentRequestWrite.model_validate(change.proposed), request)
            await validate_contacts(runtime.session, proposed, request)
            await validate_references(runtime.session, proposed, publishing=True)
            for field, value in proposed.model_dump().items():
                setattr(request, field, value)
            request.revision += 1
        request.pending_change_submission_id = None
        runtime.lifecycle._audit(action="change_approved" if approved else "change_rejected",
            object_type="recruitment_request", object_id=request.id, reason=change.reason,
            before=before, after={"submission_id": str(submission.id), "revision": request.revision, **snapshot(request)})
        return
    # 使用双方持久化的关联，而非表单中可输入的单号或可伪造的上下文。
    request = await runtime.session.scalar(select(RecruitmentRequest).where(
        RecruitmentRequest.bpms_submission_id == instance.business_object_id,
        RecruitmentRequest.workflow_instance_id == instance.id,
        RecruitmentRequest.status == "submitted",
    ).with_for_update())
    if request is None:
        fail("审批实例不属于当前招聘需求，无法回写", 409)
    if approved:
        await validate_references(runtime.session, request)
    request.status = "approved" if approved else "rejected"
    runtime.audit(request.id, "ats_decision", {"submission_id": str(instance.business_object_id), "status": request.status})
