# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""候选人演示门户：独立身份与字段白名单，不向外部用户暴露内部人才库接口。"""
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import json
import secrets
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.config import get_settings
from hris.core.database import get_db
from hris.core.errors import ApiError
from hris.core.licensing.guard import ensure_write_allowed
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workflow.ats_portal_models import PortalIdentity, PortalReceipt
from hris.modules.workflow.ats_message_model import PortalMessage
from hris.modules.workflow.ats_campus import CampusWindow, active_batch_codes, batch_rows
from hris.modules.platform.work_locations import location_options
from hris.modules.workflow.ats_discovery import categories, search_filters
from hris.modules.workflow.extended_schemas import JobApplicationCreate, JobApplicationUpdate
from hris.modules.workflow.extended_service import LifecycleService
from hris.modules.workflow.models import Candidate, JobApplication
from hris.modules.workforce.models import Employment, OrganizationVersion, Person, RecruitmentRequest

DB = Annotated[AsyncSession, Depends(get_db)]
EXTERNAL = ("CAMPUS", "SOCIAL", "REFERRAL")
LABELS = {"active": "已投递", "screening": "简历评估中", "interview": "安排面试", "offer": "Offer 环节",
          "hired": "待入职", "withdrawn": "已撤回", "rejected": "本次应聘已结束", "offer_declined": "已拒绝 Offer"}


def reject(message, status=409):
    raise ApiError(status_code=status, code="ATS_PORTAL", message=message)


def demo_only():
    settings = get_settings()
    if not settings.ats_demo_enabled or settings.app_env.lower() not in {"development", "test"}:
        reject("候选人演示门户未启用", 404)


router = APIRouter(prefix="/api/v1/ats/portal", tags=["ats-candidate-demo"], dependencies=[Depends(demo_only)])


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # 局域网演示可使用配置的手机号和六位码；仍只验证独立演示白名单，不查真实员工手机号。
    phone: str = Field(pattern=r"^(000[0-9]{8}|1[3-9][0-9]{9})$")
    code: str = Field(pattern=r"^([0-9]{6}|[!-~]{16,128})$")


class Apply(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_ids: list[UUID] = Field(min_length=1, max_length=20)
    resume_choices: dict[UUID, Annotated[str, Field(min_length=1, max_length=12)]] = Field(default_factory=dict, max_length=20)
    idempotency_key: UUID
    referrer_number: str | None = Field(default=None, pattern=r"^[0-9]{6}$")


def digest(value: str):
    return sha256(value.encode()).hexdigest()


def today():
    return datetime.now(ZoneInfo(get_settings().business_timezone)).date()


@router.post("/login")
async def login(payload: Login, db: DB, response: Response):
    accounts = get_settings().ats_demo_accounts
    secret = accounts.get(payload.phone)
    if not secret or not secrets.compare_digest(digest(secret), digest(payload.code)) or list(accounts.values()).count(secret) != 1:
        reject("演示手机号或验证码不正确", 401)
    await ensure_write_allowed("lifecycle", session=db)
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": "ats_demo:" + payload.phone})
    identity = await db.get(PortalIdentity, payload.phone, with_for_update=True)
    if identity is None:
        # 即使电话号码或名字看似匹配，也绝不认领任何 HR 录入的候选人。
        candidate = Candidate(candidate_number="DEMO-" + uuid4().hex, display_name="演示候选人" + payload.phone[-4:],
                              contact_payload={}, status="active")
        from hris.modules.workflow.ats_contact_service import assign_contacts
        await assign_contacts(db, candidate, {}, phone=payload.phone, public=True)
        db.add(candidate)
        await db.flush()
        identity = PortalIdentity(phone=payload.phone, candidate_id=candidate.id)
        db.add(identity)
    elif (await db.get(Candidate, identity.candidate_id)).status == "inactive":
        reject("演示账号已停用", 403)
    token = "ats_demo_" + secrets.token_urlsafe(32)
    identity.token_hash = digest(token)
    identity.expires_at = datetime.now(UTC) + timedelta(hours=1)
    await db.flush()
    response.headers["Cache-Control"] = "no-store"
    return {"token": token, "expires_at": identity.expires_at}


async def authenticate(db: DB, response: Response,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]):
    if not credentials or not credentials.credentials.startswith("ats_demo_"):
        reject("请登录候选人门户", 401)
    row = await db.scalar(select(PortalIdentity).join(Candidate).where(
        PortalIdentity.token_hash == digest(credentials.credentials), PortalIdentity.expires_at > datetime.now(UTC),
        Candidate.status != "inactive"))
    if row is None or row.phone not in get_settings().ats_demo_accounts:
        reject("候选人登录已过期，请重新登录", 401)
    response.headers["Cache-Control"] = "no-store"
    return row.candidate_id


Me = Annotated[UUID, Depends(authenticate)]


async def viewer(request: Request, db: DB, response: Response,
                 credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]):
    # 匿名访客只用公开投影；过期会话不能静默降级成访客或访问私人资料。
    response.headers["Cache-Control"] = "no-store"
    if not request.headers.get("Authorization"):
        return None
    return await authenticate(db, response, credentials)


Viewer = Annotated[UUID | None, Depends(viewer)]


@router.post("/logout", status_code=204)
async def logout(db: DB, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]):
    # 退出立即令提交的会话失效；按 token 而不是手机号更新，避免旧设备登出挤掉新会话。
    if credentials and credentials.credentials.startswith("ats_demo_"):
        await db.execute(update(PortalIdentity).where(PortalIdentity.token_hash == digest(credentials.credentials))
                         .values(expires_at=datetime.now(UTC)))


@router.get("/messages")
async def messages(db: DB, me: Me, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    # 候选人会话决定收件人，调用方不能传入别人 ID。旧需求无职位标题时用需求编号。
    m, a, r = PortalMessage, JobApplication, RecruitmentRequest
    total, unread = (await db.execute(select(func.count(), func.count().filter(m.read_at.is_(None)))
        .select_from(m).where(m.candidate_id == me))).one()
    rows = (await db.execute(select(m.id, m.title, func.coalesce(r.position_title, r.request_number).label("position_title"),
        m.body, m.created_at, m.read_at).join(a, m.application_id == a.id).join(r, r.id == a.recruitment_request_id)
        .where(m.candidate_id == me).order_by(m.created_at.desc(), m.id.desc()).offset(offset).limit(limit))).mappings()
    return {"items": [dict(row) for row in rows], "total": total, "unread_count": unread}


@router.post("/messages/read-all", status_code=204)
async def read_all_messages(db: DB, me: Me):
    await db.execute(update(PortalMessage).where(PortalMessage.candidate_id == me, PortalMessage.read_at.is_(None))
                     .values(read_at=datetime.now(UTC)))


@router.post("/messages/{message_id}/read", status_code=204)
async def read_message(message_id: UUID, db: DB, me: Me):
    found = await db.scalar(update(PortalMessage).where(PortalMessage.candidate_id == me, PortalMessage.id == message_id)
            .values(read_at=func.coalesce(PortalMessage.read_at, datetime.now(UTC))).returning(PortalMessage.id))
    if found is None:
        reject("消息不存在", 404)


def open_jobs(day):
    r = RecruitmentRequest
    return [r.status == "published", r.recruitment_type_code.in_(EXTERNAL), r.valid_from <= day, r.valid_to >= day,
            or_(r.recruitment_type_code != "CAMPUS", r.campus_batch_code.in_(active_batch_codes(day)))]


def public_department(day):
    org=OrganizationVersion
    return select(org.name).where(org.organization_id==RecruitmentRequest.organization_id,
        org.effective_from<=day,or_(org.effective_to.is_(None),org.effective_to>=day)
        ).order_by(org.effective_from.desc(),org.version.desc()).limit(1).correlate(RecruitmentRequest).scalar_subquery()


@router.get("/jobs")
async def jobs(db: DB, me: Viewer, q: str = Query("", max_length=100), type_code: str | None = None,
               search_mode: Literal["natural","keyword"] = "keyword", category: str | None = None,
               sort: Literal["latest","salary"] = "latest",
               campus_batch_code: str | None = Query(None, min_length=1, max_length=50),
               work_location_code: str | None = None,
               limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    r, a, day = RecruitmentRequest, JobApplication, today()
    busy = me is not None and await db.scalar(select(a.id).where(a.candidate_id == me, LifecycleService._interview_owner_predicate()).limit(1))
    if busy:
        return {"items": [], "total": 0, "limit": limit, "offset": offset, "interview_busy": True}
    # 一个职位档案可对应多张招聘单；仅隐藏候选人已投且不可重投的那张单。
    blocked = select(a.recruitment_request_id).where(a.candidate_id == me).group_by(a.recruitment_request_id).having(
        or_(func.count(a.id) >= 3, func.bool_or(a.status != "withdrawn"))).correlate(None)
    filters = list(open_jobs(day))
    if me is not None:
        filters.append(r.id.not_in(blocked))
    if category:
        cats=categories(day)
        filters.append(r.job_id.in_(select(cats.c.job_id).where(cats.c.code==category)))
    if type_code == "SOCIAL_CHANNEL":
        filters.append(r.recruitment_type_code.in_(("SOCIAL", "REFERRAL")))
    elif type_code:
        filters.append(r.recruitment_type_code == type_code)
    if campus_batch_code:
        filters.extend([r.recruitment_type_code == "CAMPUS", r.campus_batch_code == campus_batch_code])
    if work_location_code:
        filters.append(r.work_location_codes.any(work_location_code))
    if q:
        terms=(await db.execute(location_options())).all()
        filters.extend(search_filters(q, search_mode=="natural", terms))
    total = await db.scalar(select(func.count(r.id)).where(*filters))
    dept = public_department(day)
    batch = batch_rows(DataDictionaryItem.code, DataDictionaryItem.name, CampusWindow.valid_to).subquery()
    # HR 后续缩短批次时，C 端展示实际可投截止日，不改写已审批的职位截止日。
    deadline = func.least(r.valid_to, func.coalesce(batch.c.valid_to, r.valid_to)).label("valid_to")
    rows = await db.execute(select(r.id, r.position_title, r.recruitment_type_code, r.jd, r.salary_min,
        r.campus_batch_code, batch.c.name.label("campus_batch_name"), r.published_at, r.work_location_codes, r.requested_count,
        r.salary_max, r.currency, r.salary_period, deadline, dept.label("department"))
        .outerjoin(batch, (r.recruitment_type_code == "CAMPUS") & (batch.c.code == r.campus_batch_code)).where(*filters)
        .order_by(*([r.salary_max.desc().nullslast()] if sort=="salary" else []),r.published_at.desc(), r.id).offset(offset).limit(limit))
    items = [dict(row) for row in rows.mappings()]
    codes = {code for item in items for code in item["work_location_codes"]}
    names = dict((await db.execute(location_options(False).where(DataDictionaryItem.code.in_(codes)))).all()) if codes else {}
    for item in items:
        item["work_locations"] = [{"code": code, "name": names.get(code, code)} for code in item.pop("work_location_codes")]
    return {"items": items, "total": total, "limit": limit, "offset": offset, "interview_busy": False}


@router.get("/campus-batches")
async def campus_batches(db: DB, me: Viewer):
    # 只投影门户需要的编号/名称，不开放管理员字典接口。
    from hris.modules.platform.work_locations import location_options
    day=today()
    r=RecruitmentRequest
    rows = (await db.execute(batch_rows(DataDictionaryItem.code,DataDictionaryItem.name,CampusWindow.season,
        CampusWindow.valid_from,CampusWindow.valid_to).where(DataDictionaryItem.code.in_(active_batch_codes(day)))
        .order_by(DataDictionaryItem.sort_order,DataDictionaryItem.code))).mappings().all()
    counts=dict((await db.execute(select(r.campus_batch_code,func.count(r.id)).where(*open_jobs(day),
        r.recruitment_type_code=="CAMPUS").group_by(r.campus_batch_code))).all())
    places=location_options(active_only=False).subquery()
    city_map={}
    for code,name in await db.execute(select(r.campus_batch_code,places.c.name).select_from(r)
            .join(places,r.work_location_codes.any(places.c.code)).where(*open_jobs(day),r.recruitment_type_code=="CAMPUS")
            .distinct().order_by(places.c.name)):
        city_map.setdefault(code,[]).append(name)
    return {"items":[dict(b,open_jobs=counts.get(b.code,0),city_names=city_map.get(b.code,[])) for b in rows]}


@router.get("/discovery")
async def discovery(db: DB, me: Viewer):
    from hris.modules.platform.work_locations import location_options
    day=today()
    r=RecruitmentRequest
    scope=open_jobs(day)
    start=datetime.combine(day.replace(day=1),datetime.min.time(),ZoneInfo(get_settings().business_timezone))
    total,new=(await db.execute(select(func.count(r.id),func.count(r.id).filter(r.published_at>=start)).where(*scope))).one()
    cats=categories(day)
    groups=(await db.execute(select(cats.c.code,cats.c.name).distinct().join(r,r.job_id==cats.c.job_id)
        .where(*scope).order_by(cats.c.name))).mappings().all()
    places=location_options(active_only=False).subquery()
    cities=(await db.execute(select(places.c.code,places.c.name).distinct().join(r,r.work_location_codes.any(places.c.code))
        .where(*scope).order_by(places.c.name))).mappings().all()
    public=select(public_department(day).label("name")).select_from(r).where(*scope).subquery()
    count=func.count().label("open_jobs")
    teams=(await db.execute(select(public.c.name,count).where(public.c.name.is_not(None)).group_by(public.c.name)
        .order_by(count.desc(),public.c.name).limit(4))).mappings().all()
    return {"open_jobs":total,"new_this_month":new,"cities":len(cities),"locations":cities,"categories":groups,"teams":teams}


@router.get("/resume-options")
async def resume_options(db: DB, me: Me):
    from hris.modules.workflow.ats_submitted_resume import options
    return {"items": await options(db, me)}


@router.post("/applications")
async def apply(payload: Apply, request: Request, db: DB, me: Me):
    await ensure_write_allowed("lifecycle", session=db)
    if len(set(payload.request_ids)) != len(payload.request_ids):
        reject("选择中包含重复职位", 422)
    await db.get(Candidate, me, with_for_update=True)
    if payload.resume_choices.keys() - set(payload.request_ids):
        reject("简历选择包含本次投递以外的职位", 422)
    # 没指定简历时沿用旧摘要，升级后重试不会改变已完成的旧投递。
    content = payload.model_dump(mode="json", exclude={"idempotency_key"})
    if not payload.resume_choices:
        content.pop("resume_choices")
    checksum = digest(json.dumps(content, sort_keys=True))
    previous = await db.get(PortalReceipt, (me, payload.idempotency_key))
    if previous:
        if previous.checksum != checksum:
            reject("相同的提交标识不能更换职位或简历")
        return {"items": previous.items}
    service = LifecycleService(db, actor_id=me, trace_id=request.state.trace_id)
    # 相同批次内无需占编。锁定需求按 ID 排序，避免与 HR 下架或其它批次并发时读到旧状态。
    visible = {row.id: row for row in await db.scalars(select(RecruitmentRequest).where(*open_jobs(today()),
        RecruitmentRequest.id.in_(payload.request_ids)).order_by(RecruitmentRequest.id).with_for_update(read=True))}
    referrer = None
    if payload.referrer_number and any(r.recruitment_type_code == "REFERRAL" for r in visible.values()):
        referrer = await db.scalar(select(Person.id).join(Employment).where(Person.employee_number == payload.referrer_number,
            Employment.status == "active", func.coalesce(Employment.actual_start_date, Employment.planned_start_date) <= today(),
            or_(Employment.end_date.is_(None), Employment.end_date >= today())).limit(1))
    items = []
    applied = []
    from hris.modules.workflow.ats_submitted_resume import options, select_choice, attach_selected
    available = await options(db, me) if visible else []
    selected = {}
    for rid in payload.request_ids:
        row = visible.get(rid)
        try:
            if row is None:
                reject("此职位已不可投递")
            if row.recruitment_type_code == "REFERRAL" and referrer is None:
                reject("内推需要有效的推荐员工工号", 422)
            selected[rid] = select_choice(available, payload.resume_choices.get(rid))
            application = await service.create_application(JobApplicationCreate(candidate_id=me, recruitment_request_id=rid))
            if row.recruitment_type_code == "REFERRAL":
                application.referrer_person_id = referrer
            success, message = True, "投递成功"
            applied.append(application)
        except ApiError as error:
            success, message = False, error.message
        items.append({"request_id": str(rid), "success": success, "message": message})
    # 每个成功职位只冻结实际选择；同次批投选择相同材料时可共用不可变快照。
    if applied:
        await attach_selected(db, me, applied, selected)
    db.add(PortalReceipt(candidate_id=me, key=payload.idempotency_key, checksum=checksum, items=items))
    await db.flush()
    return {"items": items}


@router.get("/applications")
async def applications(request: Request, db: DB, me: Me, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                       group: Literal["active","interview","passed","ended"] | None = None):
    a, r = JobApplication, RecruitmentRequest
    groups={"active":("active","screening"),"interview":("interview",),"passed":("offer","hired")}
    raw=dict((await db.execute(select(a.status,func.count(a.id)).where(a.candidate_id==me).group_by(a.status))).all())
    counts={k:sum(raw.get(s,0) for s in states) for k,states in groups.items()}
    counts["ended"]=sum(raw.values())-sum(counts.values())
    counts["total"]=sum(raw.values())
    filters=[a.candidate_id==me]
    if group=="ended":
        filters.append(a.status.not_in(tuple(s for states in groups.values() for s in states)))
    elif group:
        filters.append(a.status.in_(groups[group]))
    rows = (await db.execute(select(a, r.position_title).join(r, r.id == a.recruitment_request_id).where(*filters)
        .order_by(a.created_at.desc(), a.attempt_no.desc(), a.id).offset(offset).limit(limit))).all()
    await LifecycleService(db, actor_id=me, trace_id=request.state.trace_id)._mark_paused([app for app, _ in rows])
    return {"items": [{"id": app.id, "request_id": app.recruitment_request_id, "position_title": title,
        "status": app.status, "status_label": app.stage_label or LABELS.get(app.status, "处理中"), "attempt_no": app.attempt_no,
        "paused": app.paused, "created_at": app.created_at} for app, title in rows],
        "total": counts[group or "total"], "counts": counts, "limit": limit, "offset": offset}


@router.post("/applications/{application_id}/withdraw", status_code=204)
async def withdraw(application_id: UUID, request: Request, db: DB, me: Me):
    await ensure_write_allowed("lifecycle", session=db)
    owned = await db.scalar(select(JobApplication.id).where(JobApplication.id == application_id, JobApplication.candidate_id == me))
    if not owned:
        reject("应聘不存在", 404)
    await LifecycleService(db, actor_id=me, trace_id=request.state.trace_id).update_application(application_id,
        JobApplicationUpdate(status="withdrawn", current_stage="withdrawn", change_reason="候选人本人撤回"))
