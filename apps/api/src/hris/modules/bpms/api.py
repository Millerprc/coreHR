# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: authenticated, licensed API composition root."""
from typing import Annotated, Any, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from hris.core.database import get_db
from hris.core.errors import ApiError
from hris.core.licensing.guard import require_licensed_write
from hris.modules.platform.dependencies import require_permission, CurrentSession
from hris.modules.platform.models import UserAccount
from hris.modules.bpms.models import BPMSVersion, BPMSSubmission
from hris.modules.bpms.schemas import BPMSDefinition
from hris.modules.bpms.service import BPMSService
from hris.modules.workflow.bpms_adapter import HRWorkflowRuntime
from hris.modules.workflow.bpms_scenarios import scenario_catalog
from hris.modules.workflow.extended_schemas import ATSRecruitmentRequestWrite

router = APIRouter(prefix="/api/v1/bpms", tags=["bpms"], dependencies=[Depends(require_licensed_write("workflow"))])
DB = Annotated[AsyncSession, Depends(get_db)]
Admin = Annotated[UserAccount, Depends(require_permission("LIFECYCLE_ADMIN"))]

class Revision(BaseModel):
    revision: int = Field(ge=1)

class Save(Revision):
    definition: BPMSDefinition

class Submit(BaseModel):
    values: dict[str, Any]
    idempotency_key: UUID

class RequestSubmit(Submit):
    model_config = ConfigDict(extra="forbid")
    version_id: UUID

class RequestChange(RequestSubmit):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    proposed: ATSRecruitmentRequestWrite
    change_reason: str = Field(min_length=1, max_length=500)
    expected_revision: int = Field(ge=1)

class Decide(BaseModel):
    task_id: UUID
    decision: Literal["approve", "reject"]
    comment: str | None = Field(default=None, max_length=2000)
    values: dict[str, Any] = Field(default_factory=dict)

class VersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    code: str
    version: int
    revision: int
    status: str
    definition: BPMSDefinition

def service(db, user, request):
    return BPMSService(db, user.id, HRWorkflowRuntime(db, user.id, getattr(request.state, "trace_id", "")))

async def checked(command):
    try:
        return await command
    except ValueError as error:
        raise ApiError(status_code=422, code="BPMS_VALIDATION", message=str(error)) from error

@router.get("/scenarios", response_model=dict[str, list[dict[str, Any]]])
async def scenarios(user: Admin):
    # BPMS-SCENARIOS-20261201: only implemented scenarios are offered, no fake payroll adapters.
    return {"items": scenario_catalog()}

@router.get("/versions", response_model=dict[str, list[VersionResponse]])
async def versions(db: DB, user: Admin, limit: int = Query(100, ge=1, le=200), offset: int = Query(0, ge=0),
                   adapter: str | None = Query(None, max_length=50), status: Literal["draft", "published"] | None = None):
    query = select(BPMSVersion)
    if adapter:
        query = query.where(BPMSVersion.definition["adapter"].as_string() == adapter)
    if status:
        query = query.where(BPMSVersion.status == status)
    return {"items": list((await db.scalars(query.order_by(BPMSVersion.created_at.desc(), BPMSVersion.id).offset(offset).limit(limit))).all())}

@router.post("/versions", response_model=VersionResponse, status_code=201)
async def create(payload: BPMSDefinition, db: DB, user: Admin, request: Request):
    return await checked(service(db, user, request).save(payload))

@router.put("/versions/{version_id}", response_model=VersionResponse)
async def save(version_id: UUID, payload: Save, db: DB, user: Admin, request: Request):
    return await checked(service(db, user, request).save(payload.definition, version_id, payload.revision))

@router.post("/versions/{version_id}/publish", response_model=VersionResponse)
async def publish(version_id: UUID, payload: Revision, db: DB, user: Admin, request: Request):
    return await checked(service(db, user, request).publish(version_id, payload.revision))

@router.post("/versions/{version_id}/submissions", response_model=dict[str, UUID], status_code=201)
async def submit(version_id: UUID, payload: Submit, db: DB, user: Admin, request: Request):
    row = await checked(service(db, user, request).submit(version_id, payload.values, payload.idempotency_key))
    return {"id": row.id, "version_id": row.version_id}

@router.get("/submissions", response_model=dict[str, list[dict[str, UUID]]])
async def submissions(db: DB, current: CurrentSession):
    rows = (await db.scalars(select(BPMSSubmission).where(BPMSSubmission.created_by == current[0].id).order_by(BPMSSubmission.created_at.desc()).limit(100))).all()
    return {"items": [{"id": r.id, "version_id": r.version_id} for r in rows]}

@router.post("/recruitment-requests/{request_id}/submit", response_model=dict[str, UUID])
async def submit_recruitment_request(request_id: UUID, payload: RequestSubmit, db: DB, user: Admin, request: Request):
    from hris.modules.workflow.ats_approval import submit_request
    row = await checked(submit_request(service(db, user, request), request_id, payload.version_id,
                                       payload.values, payload.idempotency_key))
    return {"id": row.id, "version_id": row.version_id}

@router.get("/recruitment-requests/{request_id}/approval-version", response_model=VersionResponse)
async def recruitment_change_version(request_id: UUID, db: DB, user: Admin):
    from hris.modules.workflow.ats_approval import change_version
    return await change_version(db, request_id)

@router.post("/recruitment-requests/{request_id}/changes", response_model=dict[str, UUID])
async def submit_recruitment_change(request_id: UUID, payload: RequestChange, db: DB, user: Admin, request: Request):
    from hris.modules.workflow.ats_approval import submit_change
    row = await checked(submit_change(service(db, user, request), request_id, payload))
    return {"id": row.id, "version_id": row.version_id}

@router.get("/submissions/{submission_id}", response_model=dict[str, Any])
async def detail(submission_id: UUID, db: DB, current: CurrentSession, request: Request):
    return await checked(service(db, current[0], request).detail(submission_id))

@router.post("/submissions/{submission_id}/decisions", response_model=dict[str, Any])
async def decide(submission_id: UUID, payload: Decide, db: DB, current: CurrentSession, request: Request):
    return await checked(service(db, current[0], request).decide(submission_id, payload.task_id, payload.decision, payload.comment, payload.values))

@router.get("/tasks", response_model=dict[str, list[dict[str, str]]])
async def tasks(db: DB, current: CurrentSession, request: Request):
    return {"items": await service(db, current[0], request).runtime.tasks()}

@router.get("/options/{kind}", response_model=dict[str, list[dict[str, str]]])
async def options(kind: Literal["person", "department", "position", "legal_entity", "user", "employment", "agreement", "contract", "employee_type"], db: DB, user: Admin, request: Request, q: str = Query("", max_length=100), person_id: UUID | None = None):
    return {"items": await service(db, user, request).runtime.options(kind, q, person_id)}

@router.get("/people/{person_id}/snapshot", response_model=dict[str, str])
async def snapshot(person_id: UUID, db: DB, user: Admin, request: Request):
    return await checked(service(db, user, request).runtime.snapshot(person_id))
