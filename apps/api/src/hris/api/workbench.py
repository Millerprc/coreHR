# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""工作台只读收件箱。审批及标记已读仍走各来源的原接口。"""
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import DateTime, String, Uuid, and_, case, func, literal, or_, select, true, union_all

from hris.contracts.workflow import WORKFLOW_INSTANCE_STATUS_LABELS
from hris.modules.bpms.models import BPMSSubmission, BPMSVersion
from hris.modules.messaging.categories import message_category_label
from hris.modules.messaging.models import Message
from hris.modules.platform.dependencies import CurrentSession, DbSession, granted_permission_codes
from hris.modules.platform.models import Role, UserRole
from hris.modules.workflow.legacy_access import bpms_instance_filter
from hris.modules.workflow.models import WorkflowDefinition, WorkflowInstance, WorkflowTask, WorkflowVersion

router = APIRouter(prefix="/api/v1/workbench", tags=["workbench"])
View = Literal["all", "tasks", "unread", "applications"]


class InboxItem(BaseModel):
    id: str
    kind: Literal["bpms", "legacy", "message", "application"]
    title: str
    subtitle: str
    received_at: datetime
    task_id: UUID | None
    submission_id: UUID | None
    message_id: UUID | None
    read_at: datetime | None
    body: str | None


class InboxPage(BaseModel):
    items: list[InboxItem]
    total: int
    task_count: int
    unread_count: int
    limit: int
    offset: int


def _sources(user_id: UUID, include_legacy: bool, include_applications: bool):
    task = WorkflowTask
    assigned = and_(task.assignee_type == "user", task.assignee_ref == str(user_id))
    no_uuid = literal(None, Uuid)
    task_fields = (
        task.node_code.label("subtitle"), task.created_at.label("received_at"),
        literal(None, DateTime(timezone=True)).label("read_at"), literal(None, String).label("body"),
    )
    bpms_title = func.coalesce(BPMSVersion.definition["name"].as_string(), BPMSVersion.code)
    bpms = select(
        task.id.label("row_id"), literal("bpms").label("kind"),
        bpms_title.label("title"),
        *task_fields, BPMSSubmission.id.label("submission_id"),
    ).select_from(task).join(
        BPMSSubmission, BPMSSubmission.runtime_instance_id == task.workflow_instance_id,
    ).join(BPMSVersion, BPMSVersion.id == BPMSSubmission.version_id).where(
        task.status == "pending", assigned,
    )
    # 工作台 V2：通知的业务引用不是任务外键，不按标题或相似 UUID 合并独立消息。
    messages = select(
        Message.id, literal("message"), Message.title, Message.category, Message.created_at,
        Message.read_at, Message.body, no_uuid,
    ).where(Message.recipient_user_id == user_id)
    sources = [bpms, messages]
    if include_applications:
        # 「我的申请」独立于「全部工作项」；申请人不等于办理人，不能用任务归属代替。
        state = case(WORKFLOW_INSTANCE_STATUS_LABELS, value=WorkflowInstance.status,
                     else_=func.coalesce(WorkflowInstance.status, "暂无流程状态"))
        sources.append(select(
            BPMSSubmission.id, literal("application"), bpms_title,
            func.concat_ws(" · ", state, WorkflowInstance.instance_number), BPMSSubmission.created_at,
            literal(None, DateTime(timezone=True)), literal(None, String), BPMSSubmission.id,
        ).select_from(BPMSSubmission).join(BPMSVersion, BPMSVersion.id == BPMSSubmission.version_id).outerjoin(
            WorkflowInstance, WorkflowInstance.id == BPMSSubmission.runtime_instance_id,
        ).where(BPMSSubmission.created_by == user_id))
    if include_legacy:
        roles = select(Role.code).join(UserRole, UserRole.role_id == Role.id).where(
            UserRole.user_id == user_id, Role.is_active.is_(True),
        )
        # 旧流程管理权限不是全员待办旁路；只收本人/本人活动角色的待办，排除 BPMS 运行实例。
        sources.append(select(
            task.id, literal("legacy"), WorkflowDefinition.name, *task_fields, no_uuid,
        ).select_from(task).join(
            WorkflowInstance, WorkflowInstance.id == task.workflow_instance_id,
        ).join(WorkflowVersion, WorkflowVersion.id == WorkflowInstance.workflow_version_id).join(
            WorkflowDefinition, WorkflowDefinition.id == WorkflowVersion.workflow_definition_id,
        ).where(
            task.status == "pending", ~bpms_instance_filter(),
            or_(assigned, and_(task.assignee_type == "role", task.assignee_ref.in_(roles))),
        ))
    return union_all(*sources).subquery()


@router.get("/inbox", response_model=InboxPage)
async def inbox(
    current: CurrentSession, db: DbSession, view: View = "all",
    limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
) -> InboxPage:
    user, _ = current
    grants = await granted_permission_codes(user, db)
    source = _sources(user.id, bool(grants & {"*", "LIFECYCLE_ADMIN"}), view == "applications")
    task = source.c.kind.in_(("bpms", "legacy"))
    unread = and_(source.c.kind == "message", source.c.read_at.is_(None))
    selected = {"all": true(), "tasks": task, "unread": unread,
                "applications": source.c.kind == "application"}[view]
    # 在同一数据库快照中统计、排序、分页。超出尾页也返回全量计数。
    counts = select(
        func.count().filter(selected).label("total"),
        func.count().filter(task).label("task_count"),
        func.count().filter(unread).label("unread_count"),
    ).select_from(source).subquery()
    page = select(source).where(selected).order_by(
        source.c.received_at.desc(), source.c.kind, source.c.row_id,
    ).limit(limit).offset(offset).subquery()
    rows = (await db.execute(select(counts, page).select_from(counts.outerjoin(page, true())).order_by(
        page.c.received_at.desc(), page.c.kind, page.c.row_id,
    ))).mappings().all()
    items = []
    for row in rows:
        if row["row_id"] is None:
            continue
        key, kind = row["row_id"], row["kind"]
        is_message = kind == "message"
        items.append(InboxItem(
            id=f"{kind}:{key}", kind=kind, title=row["title"],
            subtitle=message_category_label(row["subtitle"]) if is_message else row["subtitle"],
            received_at=row["received_at"], task_id=key if kind in ("legacy", "bpms") else None,
            submission_id=row["submission_id"], message_id=key if is_message else None,
            read_at=row["read_at"], body=row["body"],
        ))
    return InboxPage(items=items, total=rows[0]["total"], task_count=rows[0]["task_count"],
                     unread_count=rows[0]["unread_count"], limit=limit, offset=offset)
