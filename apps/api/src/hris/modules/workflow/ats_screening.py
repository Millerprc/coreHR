# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS 简历筛选按应聘与实际评估人隔离；不复用面试反馈，也不推进应聘。"""
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, func, or_, select

from hris.core.business_calendar import business_date
from hris.core.errors import ApiError
from hris.core.licensing.guard import require_licensed_write
from hris.modules.platform.dependencies import CurrentSession, ensure_permissions
from hris.modules.workflow.ats_profile import HEADERS
from hris.modules.workflow.ats_submitted_resume import read_snapshot, snapshot_download
from hris.modules.workflow.extended_api import DbSession
from hris.modules.workflow.extended_service import LifecycleService
from hris.modules.workflow.models import Candidate, JobApplication as App, SubmittedResume, Screening
from hris.modules.workforce.models import (
    AuditLog, JobCatalog, JobDimension, JobDimensionVersion, OrganizationVersion, Person, RecruitmentRequest as Req,
)

router = APIRouter(prefix="/api/v1/lifecycle/resume-screenings", tags=["内部简历筛选"])
write = [Depends(require_licensed_write("lifecycle"))]


Score = Annotated[int, Field(strict=True, ge=1, le=5)]
Salary = Annotated[float, Field(ge=0, le=999999.99, multiple_of=0.01, allow_inf_nan=False, strict=True)]
Notes = Annotated[str, Field(max_length=3000)]


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    skill_score: Score | None = None
    skill_notes: Notes | None = None
    management_score: Score | None = None
    management_notes: Notes | None = None
    salary_min_k: Salary | None = None
    salary_max_k: Salary | None = None
    level_code: Annotated[str, Field(min_length=1, max_length=50)] | None = None
    remarks: Notes | None = None
    match_result: Literal["matched", "unmatched", "undecided"] | None = None

    @model_validator(mode="after")
    def order(self):
        if self.salary_min_k is not None and self.salary_max_k is not None and self.salary_min_k > self.salary_max_k:
            raise ValueError("薪资建议下限不能高于上限")
        return self


class Review(Fields):
    status: Literal["draft", "submitted"]


class TaskItem(BaseModel):
    application_id: UUID
    candidate_name: str
    job_title: str
    applied_at: datetime
    application_status: str
    review_status: Literal["pending", "draft", "submitted"]


class Tasks(BaseModel):
    items: list[TaskItem]
    total: int


class Reviewer(BaseModel):
    person_id: UUID
    name: str
    is_self: bool
    roles: list[Literal["leader", "hrg"]]
    status: Literal["pending", "draft", "submitted"]


class SnapshotView(BaseModel):
    kind: Literal["online", "file", "missing"]
    name: str | None
    online: dict | None


class LevelOption(BaseModel):
    code: str
    name: str


class ScreeningDetail(TaskItem):
    attempt_no: int
    request_number: str
    organization_name: str | None
    can_edit: bool
    resume: SnapshotView
    own_review: Review | None
    reviewers: list[Reviewer]
    levels: list[LevelOption]


def blocked(message):
    raise ApiError(status_code=409, code="SCREENING_READ_ONLY", message=message)


def reviewable(app):
    return app.status in ("active", "screening")


def roles(req, person):
    return [key for key, ids in (("leader", req.leader_person_ids), ("hrg", req.hrg_person_ids)) if person in ids]


async def context(db, app_id, user, *, writing=False):
    # 锁顺序与应聘流转一致：应聘 → 候选人 → 需求，防止暂停或撤销分派与提交交错。
    query = select(App, Req).join(Req, Req.id == App.recruitment_request_id).where(App.id == app_id)
    if writing:
        query = query.with_for_update(of=App).execution_options(populate_existing=True)
    row = (await db.execute(query)).one_or_none()
    if row is None:
        raise ApiError(status_code=404, code="SCREENING_NOT_FOUND", message="未找到应聘记录")
    app, req = row
    if writing:
        await db.scalar(select(Candidate.id).where(Candidate.id == app.candidate_id).with_for_update())
        await db.refresh(req, with_for_update={"read": True})
    if not roles(req, user.person_id):
        if writing:
            raise ApiError(status_code=403, code="SCREENING_NOT_ASSIGNED", message="仅该需求指定的上级领导或 HRG 可以评估")
        await ensure_permissions(user, db, "LIFECYCLE_ADMIN")
    return app, req


async def paused(db, app):
    return bool(await db.scalar(select(App.id).where(App.candidate_id == app.candidate_id, App.id != app.id,
                                    LifecycleService._interview_owner_predicate()).limit(1)))


def level_query():
    day = business_date()
    return (select(JobDimension.code, JobDimensionVersion.name)
            .join(JobDimensionVersion, JobDimensionVersion.dimension_id == JobDimension.id)
            .where(JobDimension.dimension_type == "LEVEL", JobDimensionVersion.status == "active",
                   JobDimensionVersion.effective_from <= day,
                   or_(JobDimensionVersion.effective_to.is_(None), JobDimensionVersion.effective_to >= day))
            .order_by(JobDimensionVersion.sort_order, JobDimension.code))


@router.get("/mine", response_model=Tasks)
async def mine(db: DbSession, current: CurrentSession, response: Response, offset: int = Query(0, ge=0),
               limit: int = Query(20, ge=1, le=100)):
    response.headers.update(HEADERS)
    person = current[0].person_id
    if not person:
        return {"items": [], "total": 0}
    query = (select(App.id.label("application_id"), Candidate.display_name.label("candidate_name"),
                    func.coalesce(Req.position_title, JobCatalog.name).label("job_title"),
                    App.created_at.label("applied_at"), App.status.label("application_status"),
                    func.coalesce(Screening.status, "pending").label("review_status"))
             .select_from(App).join(Req, Req.id == App.recruitment_request_id)
             .join(Candidate, Candidate.id == App.candidate_id).join(JobCatalog, JobCatalog.id == Req.job_id)
             .outerjoin(Screening, and_(Screening.application_id == App.id, Screening.person_id == person))
             .where(or_(Req.leader_person_ids.any(person), Req.hrg_person_ids.any(person)),
                    or_(App.status.in_(("active", "screening")), Screening.status.is_not(None))))
    rows = await db.execute(query.order_by(App.created_at.desc(), App.id).offset(offset).limit(limit))
    return {"items": rows.mappings().all(), "total": await db.scalar(select(func.count()).select_from(query.subquery()))}


@router.get("/{application_id}", response_model=ScreeningDetail)
async def detail(application_id: UUID, db: DbSession, current: CurrentSession, response: Response):
    response.headers.update(HEADERS)
    user = current[0]
    app, req = await context(db, application_id, user)
    snapshot = await db.get(SubmittedResume, app.resume_snapshot_id) if app.resume_snapshot_id else None
    data = read_snapshot(snapshot) if snapshot else {}
    online = data.get("online") or {}
    basic = online.get("basic") or {}
    candidate_name = basic.get("display_name") or basic.get("legal_name") or online.get("name")
    ids = list(dict.fromkeys(req.leader_person_ids + req.hrg_person_ids))
    names = dict((await db.execute(select(Person.id, Person.legal_name).where(Person.id.in_(ids)))).all())
    reviews = {r.person_id: r for r in (await db.scalars(select(Screening).where(Screening.application_id == app.id))).all()}
    own = reviews.get(user.person_id)
    day = business_date(app.created_at)
    org = await db.scalar(select(OrganizationVersion.name).where(OrganizationVersion.organization_id == req.organization_id,
        OrganizationVersion.effective_from <= day, or_(OrganizationVersion.effective_to.is_(None),
        OrganizationVersion.effective_to >= day)).order_by(OrganizationVersion.version.desc()).limit(1))
    return dict(application_id=app.id, attempt_no=app.attempt_no, application_status=app.status,
        review_status=own.status if own else "pending", applied_at=app.created_at,
        candidate_name=candidate_name or await db.scalar(select(Candidate.display_name).where(Candidate.id == app.candidate_id)),
        job_title=req.position_title or await db.scalar(select(JobCatalog.name).where(JobCatalog.id == req.job_id)),
        request_number=req.request_number, organization_name=org,
        can_edit=bool(user.person_id in ids and reviewable(app) and not (own and own.status == "submitted")
                      and not await paused(db, app)),
        resume={"kind": "online" if "online" in data else "file" if snapshot else "missing",
                "name": data.get("name"), "online": data.get("online")},
        own_review=Review(**own.fields, status=own.status) if own else None,
        reviewers=[{"person_id": pid, "is_self": user.person_id == pid, "name": names.get(pid, "未找到人员"),
                    "roles": roles(req, pid), "status": reviews[pid].status if pid in reviews else "pending"} for pid in ids],
        levels=(await db.execute(level_query())).mappings().all())


@router.get("/{application_id}/resume")
async def resume(application_id: UUID, db: DbSession, current: CurrentSession):
    app, _ = await context(db, application_id, current[0])
    row = await db.get(SubmittedResume, app.resume_snapshot_id) if app.resume_snapshot_id else None
    if not row:
        raise ApiError(status_code=404, code="SCREENING_NO_RESUME", message="本次投递无简历快照")
    return snapshot_download(read_snapshot(row))


async def save(db, user, app_id, payload, request, submit):
    app, _ = await context(db, app_id, user, writing=True)
    if not reviewable(app) or await paused(db, app):
        blocked("应聘已暂停或已离开简历筛选阶段")
    record = await db.get(Screening, (app.id, user.person_id))
    if record and record.status == "submitted":
        blocked("你的评估已经提交，不可修改")
    if payload.level_code and not await db.scalar(level_query().where(JobDimension.code == payload.level_code)):
        blocked("建议职级未启用或尚未生效，请重新选择")
    if submit and (None in (payload.skill_score, payload.management_score, payload.match_result) or
                   (payload.salary_min_k is None) != (payload.salary_max_k is None)):
        raise ApiError(status_code=422, code="SCREENING_INCOMPLETE", message="请完成两项评分和匹配情况；如填写薪资，请填写完整区间")
    if record is None:
        record = Screening(application_id=app.id, person_id=user.person_id)
        db.add(record)
    record.fields = payload.model_dump()
    record.status = "submitted" if submit else "draft"
    # 不将评估正文、薪资建议或简历写入通用日志/候选人消息。
    db.add(AuditLog(occurred_at=datetime.now(UTC), actor_id=user.id, trace_id=str(request.state.trace_id),
        action="resume_screening_" + record.status, object_type="job_application", object_id=app.id,
        before_payload={}, after_payload={"reviewer_person_id": str(user.person_id), "status": record.status}, source="api"))
    await db.flush()
    return Review(**record.fields, status=record.status)


@router.put("/{application_id}/draft", response_model=Review, dependencies=write)
async def draft(application_id: UUID, payload: Fields, request: Request, db: DbSession, current: CurrentSession):
    return await save(db, current[0], application_id, payload, request, False)


@router.post("/{application_id}/submit", response_model=Review, dependencies=write)
async def submit(application_id: UUID, payload: Fields, request: Request, db: DbSession, current: CurrentSession):
    return await save(db, current[0], application_id, payload, request, True)
