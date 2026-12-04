# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""招聘首页运营：草稿不公开；发布后须先下线再编辑，候选人按当日和所选栏目读取。"""
from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.routing import APIRoute
from sqlalchemy import and_, func, or_, select
from starlette.concurrency import run_in_threadpool

from hris.core.business_calendar import business_date
from hris.core.errors import ApiError
from hris.core.licensing.guard import require_licensed_write
from hris.modules.platform.models import DataDictionaryItem
from hris.modules.workflow.ats_campus import CampusWindow, active_batch_codes, batch_rows
from hris.modules.workflow.ats_home_model import HomeContent as H
from hris.modules.workflow.ats_home_schemas import ContentWrite, Detail, Feed, Page, Summary, sanitize_image
from hris.modules.workflow.ats_portal import Viewer, demo_only
from hris.modules.workflow.extended_api import AdminUser, DbSession
from hris.modules.workforce.models import AuditLog


class LimitedUploadRoute(APIRoute):
    """限制实际收到的 JSON 字节数，不信任 Content-Length，分块发送时也生效。"""
    async def handle(self, scope, receive, send):
        size = 0

        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > 768 * 1024:
                raise HTTPException(413, "运营内容过大，请压缩图片")
            return message

        await super().handle(scope, bounded_receive, send)


admin = APIRouter(prefix="/api/v1/ats/home-content", tags=["ATS 首页运营"], route_class=LimitedUploadRoute)
candidate = APIRouter(prefix="/api/v1/ats/portal", tags=["ats-candidate-demo"], dependencies=[Depends(demo_only)])
write_license = [Depends(require_licensed_write("lifecycle"))]
Revision = Annotated[int, Query(ge=1)]
order = (H.pinned.desc(), H.sort_order, H.id)


async def load(db, item_id, revision=None):
    query = select(H).where(H.id == item_id)
    if revision is not None:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await db.scalar(query)
    if row is None:
        raise ApiError(status_code=404, code="ATS_HOME_NOT_FOUND", message="未找到这条运营内容")
    if revision is not None and row.revision != revision:
        raise ApiError(status_code=409, code="ATS_HOME_STALE", message="内容已被其他人修改，请刷新后再操作")
    return row


async def check_batch(db, code, *, publishing=False, starts_on=None, ends_on=None):
    if code is None:
        return
    # 可以提前准备未来批次的素材；投放时再与批次的实际有效期取交集。
    window = await db.scalar(batch_rows(CampusWindow).where(
        DataDictionaryItem.code == code, DataDictionaryItem.is_active.is_(True)))
    if not window:
        raise ApiError(status_code=422, code="ATS_HOME_BATCH", message="请选择已启用且已设有效期的校招批次")
    if publishing and (window.valid_to < business_date() or
                       starts_on and starts_on > window.valid_to or ends_on and ends_on < window.valid_from):
        raise ApiError(status_code=422, code="ATS_HOME_BATCH_RANGE", message="批次已过期或与投放日期没有交集")


async def assign(db, row, payload):
    await check_batch(db, payload.campus_batch_code)
    for key, value in payload.model_dump().items():
        if key in ("desktop_image", "mobile_image") and value and getattr(row, key) != value:
            value = await run_in_threadpool(sanitize_image, value)
        setattr(row, key, value)


async def record(db, row, action, user, request, before=None):
    await db.flush()
    # 审计记操作/版本和投放条件；不把图片、长正文复制进日志。
    db.add(AuditLog(occurred_at=datetime.now(UTC), actor_id=user.id, trace_id=str(request.state.trace_id),
                    action="ats_home_" + action, object_type="ats_home_content", object_id=row.id,
                    before_payload=before or {}, after_payload=Summary.model_validate(row).model_dump(mode="json"),
                    source="api"))
    await db.flush()
    return row


@admin.get("", response_model=Page)
async def list_content(db: DbSession, user: AdminUser, offset: int = Query(0, ge=0),
                       limit: int = Query(30, ge=1, le=100)):
    cols = (getattr(H, name) for name in Summary.model_fields)
    rows = await db.execute(select(*cols).order_by(*order).offset(offset).limit(limit))
    return {"items": rows.mappings().all(), "total": await db.scalar(select(func.count()).select_from(H))}


@admin.get("/{item_id}", response_model=Detail)
async def preview(item_id: UUID, db: DbSession, user: AdminUser):
    return await load(db, item_id)


@admin.post("", response_model=Detail, status_code=201, dependencies=write_license)
async def create(payload: ContentWrite, request: Request, db: DbSession, user: AdminUser):
    row = H()
    await assign(db, row, payload)
    db.add(row)
    return await record(db, row, "create", user, request)


@admin.put("/{item_id}", response_model=Detail, dependencies=write_license)
async def edit(item_id: UUID, revision: Revision, payload: ContentWrite, request: Request, db: DbSession, user: AdminUser):
    row = await load(db, item_id, revision)
    if row.status != "draft":
        raise ApiError(status_code=409, code="ATS_HOME_READ_ONLY", message="已发布内容请先下线再编辑")
    before = Summary.model_validate(row).model_dump(mode="json")
    await assign(db, row, payload)
    row.revision += 1
    return await record(db, row, "edit", user, request, before)


@admin.post("/{item_id}/{action}", response_model=Detail, dependencies=write_license)
async def transition(item_id: UUID, action: Literal["publish", "offline"], revision: Revision,
                     request: Request, db: DbSession, user: AdminUser):
    row = await load(db, item_id, revision)
    if (action == "publish") != (row.status == "draft"):
        raise ApiError(status_code=409, code="ATS_HOME_STATE", message="当前状态不支持此操作，请刷新后再试")
    if action == "publish":
        await check_batch(db, row.campus_batch_code, publishing=True, starts_on=row.starts_on, ends_on=row.ends_on)
        if row.ends_on is not None and row.ends_on < business_date():
            raise ApiError(status_code=409, code="ATS_HOME_EXPIRED", message="投放日期已结束，请调整后再发布")
    before = Summary.model_validate(row).model_dump(mode="json")
    row.status = "published" if action == "publish" else "draft"
    row.revision += 1
    return await record(db, row, action, user, request, before)


@candidate.get("/home-content", response_model=Feed)
async def feed(channel: Literal["social", "campus"], db: DbSession, me: Viewer,
               campus_batch_code: str | None = Query(None, min_length=1, max_length=50)):
    day = business_date()
    scopes = [H.scope.in_(("all", channel))]
    if channel == "campus" and campus_batch_code:
        scopes.append(and_(H.scope == "batch", H.campus_batch_code == campus_batch_code,
                           H.campus_batch_code.in_(active_batch_codes(day))))
    # 先按分类截取轻量 ID，避免一个栏目占满首页或读取无上限的图片。
    ranked = select(H.id, H.kind, func.row_number().over(partition_by=H.kind, order_by=order).label("pos")).where(
        H.status == "published", or_(*scopes), or_(H.starts_on.is_(None), H.starts_on <= day),
        or_(H.ends_on.is_(None), H.ends_on >= day)).subquery()
    rows = await db.scalars(select(H).join(ranked, ranked.c.id == H.id).where(
        ranked.c.pos <= 20, or_(ranked.c.kind != "banner", ranked.c.pos <= 4)).order_by(*order))
    return {"items": rows.all()}


router = APIRouter()
router.include_router(admin)
router.include_router(candidate)
