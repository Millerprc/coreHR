# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from hris.contracts.workflow import workflow_action_label
from hris.core.database import get_db
from hris.modules.platform.dependencies import (
    CurrentSession,
    ensure_permissions,
    require_permission,
)
from hris.modules.platform.models import UserAccount
from hris.modules.workflow.ats_candidate_view import candidate_views
from hris.modules.workflow.ats_request_contacts import person_options, request_views
from hris.modules.workflow.ats_application_view import application_views
from hris.modules.workflow.catalog import action_catalog, status_catalog
from hris.modules.workflow.extended_schemas import (
    ATSRecruitmentRequestWrite,
    ApplicationGroup,
    ApplicationHireConversionResponse,
    ApplicationHireCreate,
    CandidateCreate,
    CandidatePage,
    CandidateResponse,
    CandidateUpdate,
    ContractActionCreate,
    ContractCreate,
    ContractExpiryAlert,
    ContractExpiryAlertPage,
    ContractPage,
    ContractResponse,
    ContractStatusProcessRequest,
    ContractStatusProcessResponse,
    ContractUpdate,
    HrEventCreate,
    HrEventPage,
    HrEventProcessRequest,
    HrEventProcessResponse,
    HrEventResponse,
    HrEventRollbackCreate,
    JobApplicationCreate,
    JobApplicationPage,
    JobApplicationResponse,
    JobApplicationUpdate,
    RecruitmentRequestCreate,
    RecruitmentRequestPage,
    RecruitmentRequestResponse,
    RecruitmentRequestUpdate,
    WorkflowActionCatalogItem,
    WorkflowActionCatalogResponse,
    WorkflowInstanceCreate,
    WorkflowInstanceDetailResponse,
    WorkflowInstancePage,
    WorkflowInstanceResponse,
    WorkflowNodeDwellItem,
    WorkflowNodeDwellResponse,
    WorkflowPublishResponse,
    WorkflowStatusCatalogItem,
    WorkflowTaskActionRequest,
    WorkflowTaskAssigneeRequest,
    WorkflowTaskDecision,
    WorkflowTaskPage,
    WorkflowTaskResponse,
    WorkflowTransitionPage,
    WorkflowTransitionResponse,
)
from hris.modules.workflow.extended_service import LifecycleService
from hris.modules.workflow.lifecycle_sections import LifecycleSection


router = APIRouter(prefix="/api/v1/lifecycle", tags=["phase-2-lifecycle-admin"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
AdminUser = Annotated[UserAccount, Depends(require_permission("LIFECYCLE_ADMIN"))]
ONBOARDING_INITIATE_PERMISSION = "ONBOARDING_INITIATE"


def service(db: AsyncSession, user: UserAccount, request: Request) -> LifecycleService:
    """本模块的服务入口。

    Requirement: D-108 — 流程的读与写都经 `LifecycleService.engine`
    （由 `resolve_engine()` 解析）：装上私有包走商业引擎，
    没装走公开壳（读直通数据库、写统一返回 LICENSE_REQUIRED）。
    """

    return LifecycleService(db, actor_id=user.id, trace_id=str(request.state.trace_id))


@router.post("/candidates", response_model=CandidateResponse, status_code=201)
async def create_candidate(
    payload: CandidateCreate, request: Request, db: DbSession, user: AdminUser
) -> CandidateResponse:
    candidate = await service(db, user, request).create_candidate(payload)
    return (await candidate_views(db, [candidate]))[0]


@router.get("/candidates", response_model=CandidatePage)
async def list_candidates(
    request: Request,
    db: DbSession,
    user: AdminUser,
    candidate_status: str | None = Query(default=None, alias="status", max_length=30),
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> CandidatePage:
    items, total = await service(db, user, request).list_candidates(
        status=candidate_status,
        search=search,
        limit=limit,
        offset=offset,
    )
    return CandidatePage(
        items=await candidate_views(db, items),
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/candidates/{candidate_id}", response_model=CandidateResponse)
async def get_candidate(
    candidate_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> CandidateResponse:
    candidate = await service(db, user, request).get_candidate(candidate_id)
    return (await candidate_views(db, [candidate]))[0]


@router.patch("/candidates/{candidate_id}", response_model=CandidateResponse)
async def update_candidate(
    candidate_id: UUID,
    payload: CandidateUpdate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> CandidateResponse:
    candidate = await service(db, user, request).update_candidate(candidate_id, payload)
    return (await candidate_views(db, [candidate]))[0]


@router.post(
    "/recruitment-requests",
    response_model=RecruitmentRequestResponse,
    status_code=201,
)
async def create_recruitment_request(
    payload: RecruitmentRequestCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> RecruitmentRequestResponse:
    return RecruitmentRequestResponse.model_validate(
        await service(db, user, request).create_recruitment_request(payload)
    )


@router.post("/ats-recruitment-requests", response_model=RecruitmentRequestResponse, status_code=201)
async def create_ats_request(payload: ATSRecruitmentRequestWrite, request: Request, db: DbSession, user: AdminUser):
    row = await service(db, user, request).write_ats_request(payload)
    return (await request_views(db, [row]))[0]


@router.get("/ats-options/{kind}")
async def ats_options(kind: Literal["organizations", "jobs", "persons"], db: DbSession, user: AdminUser,
                      effective_at: date | None = None, limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0),
                      q: str | None = Query(None, max_length=200)):
    from hris.modules.workflow.ats_requests import request_options
    if kind == "persons":
        return await person_options(db, q, limit, offset)
    today = LifecycleService._business_today()
    return await request_options(db, kind, max(today, effective_at or today), limit, offset)


@router.get("/ats-recruitment-requests/{request_id}/headcount-reference")
async def ats_headcount_reference(request_id: UUID, request: Request, db: DbSession, user: AdminUser):
    from hris.modules.workforce.extended_schemas import HeadcountResultResponse
    from hris.modules.workforce.extended_service import ExtendedWorkforceService
    row = await service(db, user, request).get_recruitment_request(request_id)
    today = LifecycleService._business_today()
    month = row.target_month or today.replace(day=1)
    workforce = ExtendedWorkforceService(db, actor_id=user.id, trace_id=str(request.state.trace_id))
    # Only the specific requisition's org/job, not a general workforce reporting endpoint.
    lines = await workforce.headcount_results(period_month=month, as_of=today,
                                             organization_id=row.organization_id, job_id=row.job_id)
    return HeadcountResultResponse(period_month=month, as_of=today, items=lines)


@router.put("/ats-recruitment-requests/{request_id}", response_model=RecruitmentRequestResponse)
async def edit_ats_request(request_id: UUID, payload: ATSRecruitmentRequestWrite, request: Request, db: DbSession, user: AdminUser,
                           expected_revision: int | None = Query(None, ge=1)):
    row = await service(db, user, request).write_ats_request(payload, request_id, expected_revision)
    return (await request_views(db, [row]))[0]


@router.post("/ats-recruitment-requests/{request_id}/publish", response_model=RecruitmentRequestResponse)
async def publish_ats_request(request_id: UUID, request: Request, db: DbSession, user: AdminUser):
    row = await service(db, user, request).publish_ats_request(request_id)
    return (await request_views(db, [row]))[0]


@router.get("/recruitment-requests", response_model=RecruitmentRequestPage)
async def list_recruitment_requests(
    request: Request,
    db: DbSession,
    user: AdminUser,
    request_status: str | None = Query(default=None, alias="status", max_length=30),
    organization_id: UUID | None = Query(default=None),
    job_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> RecruitmentRequestPage:
    items, total = await service(db, user, request).list_recruitment_requests(
        status=request_status,
        organization_id=organization_id,
        job_id=job_id,
        limit=limit,
        offset=offset,
    )
    return RecruitmentRequestPage(
        items=await request_views(db, items),
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/recruitment-requests/{request_id}", response_model=RecruitmentRequestResponse)
async def get_recruitment_request(
    request_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> RecruitmentRequestResponse:
    row = await service(db, user, request).get_recruitment_request(request_id)
    return (await request_views(db, [row]))[0]


@router.patch("/recruitment-requests/{request_id}", response_model=RecruitmentRequestResponse)
async def update_recruitment_request(
    request_id: UUID,
    payload: RecruitmentRequestUpdate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> RecruitmentRequestResponse:
    return RecruitmentRequestResponse.model_validate(
        await service(db, user, request).update_recruitment_request(request_id, payload)
    )


# HR 只可代交候选人向 HR 提供的材料，不得因能登记应聘而取得私人简历库的读取权。
class RegisteredApplication(JobApplicationCreate):
    resume_id: str = Field(min_length=1,max_length=12)


@router.get("/candidates/{candidate_id}/received-resumes")
async def received_resumes(candidate_id: UUID, db: DbSession, user: AdminUser):
    from hris.modules.workflow.ats_resume_files import manifest
    return {"items":[{"id":r["id"], "name":r["name"], "updated_at":r["updated_at"]}
                     for r in await manifest(db,candidate_id) if r.get("source")=="hr"]}


@router.post("/candidates/{candidate_id}/received-resumes", status_code=201)
async def receive_resume(candidate_id: UUID, request: Request, db: DbSession, user: AdminUser,
                         name: str=Query(min_length=1,max_length=150)):
    from hris.modules.workflow.ats_resume_files import store_upload
    from hris.modules.workflow.models import Candidate
    from hris.modules.workflow.ats_portal import reject
    from hris.modules.platform.audit_service import record_audit_event
    candidate = await db.get(Candidate,candidate_id)
    if candidate is None or candidate.status != "active":
        reject("候选人不存在或未启用",409)
    item = await store_upload(request,db,candidate_id,name,source="hr")
    await record_audit_event(db,actor_id=user.id,trace_id=str(request.state.trace_id),
                             action="receive_resume",object_type="candidate",object_id=candidate_id,
                             after_payload={"resume_id":item["id"]})
    return item


@router.delete("/candidates/{candidate_id}/received-resumes/{resume_id}",status_code=204)
async def remove_received_resume(candidate_id: UUID, resume_id: str, request: Request, db: DbSession, user: AdminUser):
    from hris.modules.workflow.ats_resume_files import manifest, persist
    from hris.modules.workflow.ats_portal_models import ProfilePart
    from hris.modules.workflow.ats_portal import reject
    from hris.modules.platform.audit_service import record_audit_event
    items = await manifest(db,candidate_id,write=True)
    if not any(r["id"]==resume_id and r.get("source")=="hr" for r in items):
        reject("已接收的简历不存在",404)
    # 只释放代收区的文件名额，不触碰已经投出的不可变材料。
    original = await db.get(ProfilePart,(candidate_id,resume_id))
    if original:
        await db.delete(original)
    await persist(db,candidate_id,[r for r in items if r["id"]!=resume_id])
    await record_audit_event(db,actor_id=user.id,trace_id=str(request.state.trace_id),
                             action="remove_received_resume",object_type="candidate",object_id=candidate_id,
                             after_payload={"resume_id":resume_id})


@router.post("/applications", response_model=JobApplicationResponse, status_code=201)
async def create_application(
    payload: RegisteredApplication, request: Request, db: DbSession, user: AdminUser
) -> JobApplicationResponse:
    from hris.modules.workflow.ats_portal import reject
    from hris.modules.workflow.ats_resume_files import manifest
    from hris.modules.workflow.ats_submitted_resume import attach_selected
    if not any(r["id"]==payload.resume_id and r.get("source")=="hr"
               for r in await manifest(db,payload.candidate_id,write=True)):
        reject("请选择该候选人已交给 HR 的简历，或上传新版本",422)
    application = await service(db,user,request).create_application(
        JobApplicationCreate.model_validate(payload.model_dump(exclude={"resume_id"})))
    await attach_selected(db,payload.candidate_id,[application],{payload.recruitment_request_id:payload.resume_id})
    return JobApplicationResponse.model_validate(application)


@router.get("/applications", response_model=JobApplicationPage)
async def list_applications(
    request: Request,
    db: DbSession,
    user: AdminUser,
    application_status: str | None = Query(default=None, alias="status", max_length=30),
    stage_group: ApplicationGroup = "all",
    candidate_id: UUID | None = Query(default=None),
    recruitment_request_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> JobApplicationPage:
    items, counts = await service(db, user, request).list_applications(
        status=application_status,
        stage_group=stage_group,
        candidate_id=candidate_id,
        recruitment_request_id=recruitment_request_id,
        limit=limit,
        offset=offset,
    )
    return JobApplicationPage(
        items=await application_views(db, items),
        stage_counts=counts,
        total=counts[stage_group],
        limit=limit,
        offset=offset,
    )


@router.get("/applications/{application_id}", response_model=JobApplicationResponse)
async def get_application(
    application_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> JobApplicationResponse:
    return JobApplicationResponse.model_validate(
        await service(db, user, request).get_application(application_id)
    )


@router.patch("/applications/{application_id}", response_model=JobApplicationResponse)
async def update_application(
    application_id: UUID,
    payload: JobApplicationUpdate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> JobApplicationResponse:
    return JobApplicationResponse.model_validate(
        await service(db, user, request).update_application(application_id, payload)
    )


@router.post(
    "/applications/{application_id}/hire",
    response_model=ApplicationHireConversionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def hire_application(
    application_id: UUID,
    payload: ApplicationHireCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> ApplicationHireConversionResponse:
    return ApplicationHireConversionResponse.model_validate(
        await service(db, user, request).hire_application(application_id, payload)
    )


@router.post("/contracts", response_model=ContractResponse, status_code=201)
async def create_contract(
    payload: ContractCreate, request: Request, db: DbSession, user: AdminUser
) -> ContractResponse:
    return ContractResponse.model_validate(
        await service(db, user, request).create_contract(payload)
    )


@router.get("/contracts", response_model=ContractPage)
async def list_contracts(
    request: Request,
    db: DbSession,
    user: AdminUser,
    contract_status: str | None = Query(default=None, alias="status", max_length=30),
    person_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> ContractPage:
    items, total = await service(db, user, request).list_contracts(
        status=contract_status,
        person_id=person_id,
        limit=limit,
        offset=offset,
    )
    return ContractPage(
        items=[ContractResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/contracts/expiry-alerts", response_model=ContractExpiryAlertPage)
async def list_contract_expiry_alerts(
    request: Request,
    db: DbSession,
    user: AdminUser,
    as_of: date | None = Query(default=None),
    days_ahead: int = Query(default=90, ge=0, le=3650),
) -> ContractExpiryAlertPage:
    items, alert_date = await service(db, user, request).list_contract_expiry_alerts(
        as_of=as_of,
        days_ahead=days_ahead,
    )
    return ContractExpiryAlertPage(
        items=[ContractExpiryAlert.model_validate(item) for item in items],
        total=len(items),
        as_of=alert_date,
        days_ahead=days_ahead,
    )


@router.post(
    "/contracts/process-statuses",
    response_model=ContractStatusProcessResponse,
)
async def process_contract_statuses(
    payload: ContractStatusProcessRequest,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> ContractStatusProcessResponse:
    processed = await service(db, user, request).process_contract_statuses(payload.as_of)
    return ContractStatusProcessResponse(processed_ids=processed)


@router.post(
    "/contracts/{contract_id}/actions",
    response_model=HrEventResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_contract_action(
    contract_id: UUID,
    payload: ContractActionCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> HrEventResponse:
    return HrEventResponse.model_validate(
        await service(db, user, request).create_contract_action(contract_id, payload)
    )


@router.get("/contracts/{contract_id}", response_model=ContractResponse)
async def get_contract(
    contract_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> ContractResponse:
    return ContractResponse.model_validate(
        await service(db, user, request).get_contract(contract_id)
    )


@router.patch("/contracts/{contract_id}", response_model=ContractResponse)
async def update_contract(
    contract_id: UUID,
    payload: ContractUpdate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> ContractResponse:
    return ContractResponse.model_validate(
        await service(db, user, request).update_contract(contract_id, payload)
    )


@router.post(
    "/workflows/{definition_id}/publish",
    response_model=WorkflowPublishResponse,
)
async def publish_workflow(
    definition_id: UUID, request: Request, db: DbSession, user: AdminUser
) -> WorkflowPublishResponse:
    version, workflow_status = await service(db, user, request).publish_workflow(definition_id)
    return WorkflowPublishResponse(
        definition_id=definition_id,
        version=version,
        status=workflow_status,
    )


@router.post(
    "/workflow-instances",
    response_model=WorkflowInstanceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def start_workflow(
    payload: WorkflowInstanceCreate, request: Request, db: DbSession, user: AdminUser
) -> WorkflowInstanceResponse:
    return WorkflowInstanceResponse.model_validate(
        await service(db, user, request).start_workflow(payload)
    )


@router.get("/workflow-instances", response_model=WorkflowInstancePage)
async def list_workflow_instances(
    request: Request,
    db: DbSession,
    user: AdminUser,
    instance_status: str | None = Query(default=None, alias="status", max_length=30),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> WorkflowInstancePage:
    items, total = await service(db, user, request).list_workflow_instances(
        status=instance_status,
        limit=limit,
        offset=offset,
    )
    return WorkflowInstancePage(
        items=[WorkflowInstanceResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/workflow-instances/{instance_id}",
    response_model=WorkflowInstanceDetailResponse,
)
async def get_workflow_instance(
    instance_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowInstanceDetailResponse:
    instance, tasks = await service(db, user, request).workflow_instance_detail(instance_id)
    return WorkflowInstanceDetailResponse(
        instance=WorkflowInstanceResponse.model_validate(instance),
        tasks=[WorkflowTaskResponse.model_validate(task) for task in tasks],
    )


@router.post("/workflow-tasks/{task_id}/decision", response_model=WorkflowTaskResponse)
async def decide_workflow_task(
    task_id: UUID,
    payload: WorkflowTaskDecision,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowTaskResponse:
    """兼容入口：同意 / 驳回。

    Requirement: D-095 — 撤销与退回不共用本入口，各自有独立接口。
    """

    return WorkflowTaskResponse.model_validate(
        await service(db, user, request).decide_workflow_task(task_id, payload)
    )


@router.get("/workflow-actions", response_model=WorkflowActionCatalogResponse)
async def list_workflow_actions(
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowActionCatalogResponse:
    """审批动作目录：动作取值、中文标签与语义（前端直接消费，不在前端另写一套）。"""

    del request, db, user
    return WorkflowActionCatalogResponse(
        actions=[
            WorkflowActionCatalogItem(
                action=item.action,
                label=item.label,
                semantics=item.semantics,
                terminal=item.terminal,
                system=item.system,
                node_movement=item.node_movement,
                task_status=item.task_status,
                instance_status=item.instance_status,
            )
            for item in action_catalog()
        ],
        statuses=[
            WorkflowStatusCatalogItem(status=item.status, label=item.label)
            for item in status_catalog()
        ],
    )


@router.post("/workflow-tasks/{task_id}/approve", response_model=WorkflowTaskResponse)
async def approve_workflow_task(
    task_id: UUID,
    payload: WorkflowTaskActionRequest,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowTaskResponse:
    return WorkflowTaskResponse.model_validate(
        await service(db, user, request).approve_workflow_task(task_id, payload.comment)
    )


@router.post("/workflow-tasks/{task_id}/reject", response_model=WorkflowTaskResponse)
async def reject_workflow_task(
    task_id: UUID,
    payload: WorkflowTaskActionRequest,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowTaskResponse:
    """驳回：终止流程，实例落到「已驳回」。"""

    return WorkflowTaskResponse.model_validate(
        await service(db, user, request).reject_workflow_task(task_id, payload.comment)
    )


@router.post("/workflow-tasks/{task_id}/rollback", response_model=WorkflowTaskResponse)
async def rollback_workflow_task(
    task_id: UUID,
    payload: WorkflowTaskActionRequest,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowTaskResponse:
    """撤销：终止流程，实例落到「已撤销」，与驳回不是同一个终态。"""

    return WorkflowTaskResponse.model_validate(
        await service(db, user, request).rollback_workflow_task(task_id, payload.comment)
    )


@router.post("/workflow-tasks/{task_id}/cancel", response_model=WorkflowTaskResponse)
async def cancel_workflow_task(
    task_id: UUID,
    payload: WorkflowTaskActionRequest,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowTaskResponse:
    """取消：终止流程，实例落到「已取消」。"""

    return WorkflowTaskResponse.model_validate(
        await service(db, user, request).cancel_workflow_task(task_id, payload.comment)
    )


@router.post("/workflow-tasks/{task_id}/transfer", response_model=WorkflowTaskResponse)
async def transfer_workflow_task(
    task_id: UUID,
    payload: WorkflowTaskAssigneeRequest,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowTaskResponse:
    """转办：把当前任务改派给其他办理人，节点不变。"""

    return WorkflowTaskResponse.model_validate(
        await service(db, user, request).transfer_workflow_task(
            task_id,
            assignee_type=payload.assignee_type,
            assignee_ref=payload.assignee_ref,
            comment=payload.comment,
        )
    )


@router.post("/workflow-tasks/{task_id}/add-sign", response_model=WorkflowTaskResponse)
async def add_sign_workflow_task(
    task_id: UUID,
    payload: WorkflowTaskAssigneeRequest,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowTaskResponse:
    """加签：在当前节点追加审批人，节点不变。"""

    return WorkflowTaskResponse.model_validate(
        await service(db, user, request).add_sign_workflow_task(
            task_id,
            assignee_type=payload.assignee_type,
            assignee_ref=payload.assignee_ref,
            comment=payload.comment,
        )
    )


@router.post("/workflow-tasks/{task_id}/return", response_model=WorkflowTaskResponse)
async def return_workflow_task(
    task_id: UUID,
    payload: WorkflowTaskActionRequest,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> WorkflowTaskResponse:
    """退回：回到上一个审批节点，实例落到「已退回」。"""

    return WorkflowTaskResponse.model_validate(
        await service(db, user, request).return_workflow_task(task_id, payload.comment)
    )


@router.get(
    "/workflow-instances/{instance_id}/transitions",
    response_model=WorkflowTransitionPage,
)
async def list_workflow_transitions(
    instance_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> WorkflowTransitionPage:
    items, total = await service(db, user, request).list_workflow_transitions(
        instance_id,
        limit=limit,
        offset=offset,
    )
    return WorkflowTransitionPage(
        items=[
            WorkflowTransitionResponse(
                id=item.id,
                instance_id=item.instance_id,
                from_node_code=item.from_node_code,
                to_node_code=item.to_node_code,
                action=item.action,
                action_label=workflow_action_label(item.action),
                from_status=item.from_status,
                to_status=item.to_status,
                actor_id=item.actor_id,
                comment=item.comment,
                created_at=item.created_at,
            )
            for item in items
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/workflow-instances/{instance_id}/node-dwell",
    response_model=WorkflowNodeDwellResponse,
)
async def get_workflow_node_dwell(
    instance_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
    node_code: str | None = Query(default=None, max_length=80),
) -> WorkflowNodeDwellResponse:
    instance, stats = await service(db, user, request).workflow_node_dwell(
        instance_id,
        node_code=node_code,
    )
    return WorkflowNodeDwellResponse(
        instance_id=instance.id,
        items=[
            WorkflowNodeDwellItem(
                node_code=item.node_code,
                visit_count=item.visit_count,
                total_duration_seconds=item.total_duration_seconds,
                average_duration_seconds=item.average_duration_seconds,
                max_duration_seconds=item.max_duration_seconds,
                current=item.current,
            )
            for item in stats
        ],
    )


@router.get("/workflow-tasks", response_model=WorkflowTaskPage)
async def list_workflow_tasks(
    request: Request,
    db: DbSession,
    user: AdminUser,
    task_status: str | None = Query(default=None, alias="status", max_length=30),
    assignee_ref: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> WorkflowTaskPage:
    items, total = await service(db, user, request).list_workflow_tasks(
        status=task_status,
        assignee_ref=assignee_ref,
        limit=limit,
        offset=offset,
    )
    return WorkflowTaskPage(
        items=[WorkflowTaskResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/hr-events", response_model=HrEventResponse, status_code=201)
async def create_hr_event(
    payload: HrEventCreate,
    request: Request,
    db: DbSession,
    current: CurrentSession,
) -> HrEventResponse:
    user, _ = current
    if payload.event_type == "ONBOARDING":
        await ensure_permissions(user, db, ONBOARDING_INITIATE_PERMISSION)
    else:
        await ensure_permissions(user, db, "LIFECYCLE_ADMIN")
    return HrEventResponse.model_validate(
        await service(db, user, request).create_hr_event(payload)
    )


@router.get("/hr-events", response_model=HrEventPage)
async def list_hr_events(
    request: Request,
    db: DbSession,
    user: AdminUser,
    event_status: str | None = Query(default=None, alias="status", max_length=30),
    object_type: str | None = Query(default=None, max_length=50),
    object_id: UUID | None = Query(default=None),
    section: LifecycleSection | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> HrEventPage:
    items, total = await service(db, user, request).list_hr_events(
        status=event_status,
        object_type=object_type,
        object_id=object_id,
        section=section,
        limit=limit,
        offset=offset,
    )
    return HrEventPage(
        items=[HrEventResponse.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/hr-events/{event_id}", response_model=HrEventResponse)
async def get_hr_event(
    event_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> HrEventResponse:
    return HrEventResponse.model_validate(
        await service(db, user, request).get_hr_event(event_id)
    )


@router.post("/hr-events/process", response_model=HrEventProcessResponse)
async def process_hr_events(
    payload: HrEventProcessRequest,
    request: Request,
    db: DbSession,
    user: AdminUser,
    section: LifecycleSection | None = None,
) -> HrEventProcessResponse:
    processed, failed = await service(db, user, request).process_due_hr_events(payload.as_of, section=section)
    return HrEventProcessResponse(processed_ids=processed, failed=failed)


@router.post("/hr-events/{event_id}/rollback", response_model=HrEventResponse, status_code=201)
async def rollback_hr_event(
    event_id: UUID,
    payload: HrEventRollbackCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> HrEventResponse:
    return HrEventResponse.model_validate(
        await service(db, user, request).rollback_hr_event(event_id, payload)
    )
