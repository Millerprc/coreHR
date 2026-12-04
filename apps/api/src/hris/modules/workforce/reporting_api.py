# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.database import get_db
from hris.modules.platform.dependencies import granted_permission_codes, require_any_permission, require_permission
from hris.modules.platform.models import UserAccount
from hris.modules.workforce.reporting_service import (
    RelationStatus,
    RelationStatusFilter,
    ReportingRelationService,
)
from hris.modules.workforce.reporting_import_codec import MAX_FILE, invalid, read_rows, template_bytes
from hris.modules.workforce.reporting_import_service import ImportResult, import_rows
from hris.modules.workforce.models import Person
from hris.shared.excel_templates import MAX_OPTIONS


router = APIRouter(prefix="/api/v1/workforce", tags=["phase-1-workforce-reporting"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
# Requirement: P-14 — 写端点（新增汇报关系、结束汇报关系）权限一个字都不放宽，仍要求 WORKFORCE_ADMIN。
AdminUser = Annotated[UserAccount, Depends(require_permission("WORKFORCE_ADMIN"))]
# Requirement: P-14 — 读端点放宽到 ORGANIZATION_VIEW，符合「读宽写窄」。
# 并集语义：持有 WORKFORCE_ADMIN 的角色（编制管理员、SSC 管理员）不会因为放宽而失去读取能力。
ViewerUser = Annotated[
    UserAccount,
    Depends(require_any_permission("ORGANIZATION_VIEW", "WORKFORCE_ADMIN")),
]


class ReportingRelationCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    manager_person_id: UUID
    subordinate_person_id: UUID
    relation_type: str = Field(min_length=1, max_length=20)
    effective_from: date
    effective_to: date | None = None


class ReportingRelationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    manager_person_id: UUID
    manager_name: str | None
    subordinate_person_id: UUID
    subordinate_name: str | None
    relation_type: str
    effective_from: date
    effective_to: date | None
    status: RelationStatus
    # REPORTING-GRAPH-A-20261201: optional personnel-list summaries, never broaden reader permissions.
    manager_employee_number: str | None = None
    subordinate_employee_number: str | None = None
    manager_job_name: str | None = None
    subordinate_job_name: str | None = None
    # REPORTING-DEPARTMENT-20261201: same permission gate as job/employee-number summaries.
    manager_organization_name: str | None = None
    subordinate_organization_name: str | None = None


class ReportingRelationPage(BaseModel):
    items: list[ReportingRelationResponse]
    total: int
    page: int
    page_size: int


def service(db: AsyncSession, user: UserAccount, request: Request) -> ReportingRelationService:
    return ReportingRelationService(
        db,
        actor_id=user.id,
        trace_id=str(request.state.trace_id),
    )


# REPORTING-IMPORT-20261201: import inherits workforce write permissions; preview also sees personnel.
@router.get('/reporting-relations/import-template')
async def reporting_import_template(db: DbSession, user: AdminUser) -> Response:
    # EXCEL-OPTIONS-20261201: template download must not grant workforce admins personnel read access.
    granted = await granted_permission_codes(user, db)
    people: dict[str, str] = {}
    if '*' in granted or {'PERSON_VIEW', 'PERSON_SENSITIVE_VIEW'}.issubset(granted):
        rows = (await db.execute(select(Person.employee_number, Person.display_name)
            .where(Person.employee_number.is_not(None), Person.status == 'active')
            .order_by(Person.employee_number).limit(MAX_OPTIONS + 1))).all()
        people = dict(rows)
    content = await run_in_threadpool(template_bytes, people)
    return Response(content, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': 'attachment; filename="reporting-template.xlsx"', 'Cache-Control': 'no-store'})


async def _import_file(filename: str, request: Request, db: AsyncSession, user: UserAccount,
                       dry_run: bool) -> ImportResult:
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > MAX_FILE:
            raise invalid('文件不能超过4MiB')
        content.extend(chunk)
    rows = await run_in_threadpool(read_rows, bytes(content), filename)
    return await import_rows(rows, db, actor_id=user.id, trace_id=str(request.state.trace_id), dry_run=dry_run)


@router.post('/reporting-relations/import-preview', response_model=ImportResult)
async def preview_reporting_import(request: Request, db: DbSession, user: AdminUser,
                                   filename: str = Query(max_length=255)) -> ImportResult:
    return await _import_file(filename, request, db, user, True)


@router.post('/reporting-relations/import-confirm', response_model=ImportResult)
async def confirm_reporting_import(request: Request, db: DbSession, user: AdminUser,
                                   filename: str = Query(max_length=255)) -> ImportResult:
    return await _import_file(filename, request, db, user, False)


@router.post(
    "/reporting-relations",
    response_model=ReportingRelationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_reporting_relation(
    payload: ReportingRelationCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> ReportingRelationResponse:
    record = await service(db, user, request).create_relation(
        manager_person_id=payload.manager_person_id,
        subordinate_person_id=payload.subordinate_person_id,
        relation_type=payload.relation_type,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
    )
    return ReportingRelationResponse.model_validate(record)


@router.get("/reporting-relations", response_model=ReportingRelationPage)
async def list_reporting_relations(
    request: Request,
    db: DbSession,
    user: ViewerUser,
    effective_at: date | None = Query(default=None),
    status: RelationStatusFilter | None = Query(default=None),
    manager_person_id: UUID | None = Query(default=None),
    subordinate_person_id: UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=200),
) -> ReportingRelationPage:
    granted = await granted_permission_codes(user, db)
    can_summarize = '*' in granted or {'PERSON_VIEW', 'PERSON_SENSITIVE_VIEW'}.issubset(granted)
    items, total = await service(db, user, request).list_relations(
        effective_at=effective_at,
        status=status,
        manager_person_id=manager_person_id,
        subordinate_person_id=subordinate_person_id,
        page=page,
        page_size=page_size,
        include_person_summary=can_summarize,
    )
    return ReportingRelationPage(
        items=[ReportingRelationResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.delete(
    "/reporting-relations/{relation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def end_reporting_relation(
    relation_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> Response:
    await service(db, user, request).end_relation(relation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
