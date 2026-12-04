# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from starlette.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from hris.core.database import get_db
from hris.core.business_calendar import business_date
from hris.modules.platform.dependencies import require_permission, require_permissions
from hris.modules.platform.models import UserAccount
from hris.modules.workforce.extended_schemas import (
    AgreementRelationshipCreate,
    AgreementRelationshipResponse,
    EmployeeNumberResponse,
    EmploymentAssignmentCreate,
    EmploymentAssignmentResponse,
    EmploymentCreate,
    EmploymentLegalEntityRelationCreate,
    EmploymentLegalEntityRelationResponse,
    EmploymentResponse,
    HeadcountFreezeClose,
    HeadcountFreezeCreate,
    HeadcountFreezeResponse,
    HeadcountPlanCreate,
    HeadcountPlanResponse,
    HeadcountResultLine,
    HeadcountResultResponse,
    HeadcountSnapshotBatchResponse,
    HeadcountSnapshotGenerate,
    SnapshotHistoryBatch,
    SnapshotHistoryPage,
    SnapshotHistoryLinePage,
    JobCreate,
    JobEdit,
    JobImportRequest,
    JobDimensionCreate,
    JobDimensionEdit,
    JobDimensionResponse,
    JobDimensionType,
    JobDimensionVersionCreate,
    JobResponse,
    JobVersionCreate,
    LegalEntityCreate,
    LegalEntityEdit,
    LegalEntityStatusChange,
    LegalEntityResponse,
    OccupancyRuleCreate,
    OccupancyRuleResponse,
    PageResponse,
    PersonArchiveResponse,
    PersonCreate,
    PersonResponse,
    PersonUpdate,
)
from hris.modules.workforce.extended_service import ExtendedWorkforceService
from hris.modules.workforce.legal_entity_service import edit_legal_entity, change_legal_entity_status
from hris.modules.workforce.models import (
    HeadcountFreeze,
    HeadcountPlan,
    JobDimension,
    LegalEntity,
    OccupancyRule,
)
from hris.modules.workforce.person_corrections_service import PersonCorrectionService
from hris.modules.workforce.person_list_service import summarize_person_page
from hris.modules.workforce.assignment_work_locations import LocationWrite, panel as locations_panel, set_location


router = APIRouter(prefix="/api/v1/workforce", tags=["phase-1-workforce-admin"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
AdminUser = Annotated[UserAccount, Depends(require_permission("WORKFORCE_ADMIN"))]
PersonViewer = Annotated[
    UserAccount,
    Depends(require_permissions("PERSON_VIEW", "PERSON_SENSITIVE_VIEW")),
]
PersonEditor = Annotated[
    UserAccount,
    Depends(
        require_permissions(
            "PERSON_VIEW",
            "PERSON_EDIT_BASIC",
            "PERSON_SENSITIVE_VIEW",
        )
    ),
]


def service(db: AsyncSession, user: UserAccount, request: Request) -> ExtendedWorkforceService:
    return ExtendedWorkforceService(
        db,
        actor_id=user.id,
        trace_id=str(request.state.trace_id),
    )


# WFC-POSITION-R20261118: preview and commit use identical validation, one atomic batch.
# EXCEL-OPTIONS-20261201: download live options; parsing is read-only and preserves JSON import validation.
@router.get("/position-excel/template")
async def position_excel_template(db: DbSession, user: AdminUser, kind: str,
                                  dimension_type: str | None = None, effective_at: date | None = None) -> Response:
    from hris.modules.workforce.position_excel import template_options, template_bytes
    rows = await template_options(db, effective_at or business_date())
    content = await run_in_threadpool(template_bytes, kind, dimension_type, rows)
    return Response(content, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="position-template.xlsx"', "Cache-Control": "no-store"})


@router.post("/position-excel/parse")
async def parse_position_excel(request: Request, user: AdminUser) -> dict[str, str]:
    from hris.modules.workforce.position_excel import xlsx_to_csv
    from hris.modules.workforce.organization_excel_codec import invalid
    content = bytearray()
    async for chunk in request.stream():
        if len(content) + len(chunk) > 2 * 1024 * 1024:
            raise invalid("文件不能超过2MiB")
        content.extend(chunk)
    return {"csv": await run_in_threadpool(xlsx_to_csv, bytes(content))}


@router.post("/job-dimensions/import")
async def import_job_dimensions(payload: JobImportRequest, request: Request, db: DbSession, user: AdminUser) -> dict:
    return await service(db, user, request).import_job_rows(payload.rows, dimensions=True, dry_run=payload.dry_run)


@router.patch("/job-dimensions/{dimension_id}", response_model=JobDimensionResponse)
async def edit_job_dimension(dimension_id: UUID, payload: JobDimensionEdit, request: Request, db: DbSession, user: AdminUser) -> JobDimensionResponse:
    return await service(db, user, request).edit_job_dimension(dimension_id, payload)


@router.post("/jobs/import")
async def import_jobs(payload: JobImportRequest, request: Request, db: DbSession, user: AdminUser) -> dict:
    return await service(db, user, request).import_job_rows(payload.rows, dimensions=False, dry_run=payload.dry_run)


@router.patch("/jobs/{job_id}", response_model=JobResponse)
async def edit_job(job_id: UUID, payload: JobEdit, request: Request, db: DbSession, user: AdminUser) -> JobResponse:
    return await service(db, user, request).edit_job(job_id, payload)


@router.post("/legal-entities", response_model=LegalEntityResponse, status_code=201)
async def create_legal_entity(
    payload: LegalEntityCreate, request: Request, db: DbSession, user: AdminUser
) -> LegalEntityResponse:
    return LegalEntityResponse.model_validate(
        await service(db, user, request).create_legal_entity(payload)
    )


@router.patch("/legal-entities/{entity_id}", response_model=LegalEntityResponse)
async def update_legal_entity(entity_id: UUID, payload: LegalEntityEdit, request: Request,
                              db: DbSession, user: AdminUser) -> LegalEntityResponse:
    return LegalEntityResponse.model_validate(await edit_legal_entity(
        db, entity_id, payload, actor_id=user.id, trace_id=str(request.state.trace_id)))


@router.post("/legal-entities/{entity_id}/status", response_model=LegalEntityResponse)
async def set_legal_entity_status(entity_id: UUID, payload: LegalEntityStatusChange, request: Request,
                                  db: DbSession, user: AdminUser) -> LegalEntityResponse:
    return LegalEntityResponse.model_validate(await change_legal_entity_status(
        db, entity_id, payload.status, actor_id=user.id, trace_id=str(request.state.trace_id)))


@router.get("/legal-entities", response_model=PageResponse)
async def list_legal_entities(
    request: Request,
    db: DbSession,
    user: AdminUser,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PageResponse:
    items, total = await service(db, user, request).list_models(
        LegalEntity, limit=limit, offset=offset, order_by=LegalEntity.code
    )
    return PageResponse(
        items=[LegalEntityResponse.model_validate(item).model_dump() for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/jobs", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    payload: JobCreate, request: Request, db: DbSession, user: AdminUser
) -> JobResponse:
    return await service(db, user, request).create_job(payload)


@router.post(
    "/jobs/{job_id}/versions",
    response_model=JobResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_job_version(
    job_id: UUID,
    payload: JobVersionCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> JobResponse:
    return await service(db, user, request).create_job_version(job_id, payload)


@router.get("/jobs", response_model=PageResponse)
async def list_jobs(
    request: Request,
    db: DbSession,
    user: AdminUser,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    effective_at: date | None = Query(default=None),
) -> PageResponse:
    items, total = await service(db, user, request).list_jobs(
        effective_at=effective_at or business_date(),
        limit=limit,
        offset=offset,
    )
    return PageResponse(
        items=[item.model_dump() for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/job-dimensions",
    response_model=JobDimensionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_job_dimension(
    payload: JobDimensionCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> JobDimensionResponse:
    return await service(db, user, request).create_job_dimension(payload)


@router.post(
    "/job-dimensions/{dimension_id}/versions",
    response_model=JobDimensionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_job_dimension_version(
    dimension_id: UUID,
    payload: JobDimensionVersionCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> JobDimensionResponse:
    return await service(db, user, request).create_job_dimension_version(
        dimension_id,
        payload,
    )


@router.get("/job-dimensions", response_model=PageResponse)
async def list_job_dimensions(
    request: Request,
    db: DbSession,
    user: AdminUser,
    dimension_type: JobDimensionType | None = Query(default=None),
    effective_at: date | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> PageResponse:
    items, total = await service(db, user, request).list_job_dimensions(
        dimension_type=dimension_type,
        effective_at=effective_at or business_date(),
        limit=limit,
        offset=offset,
    )
    return PageResponse(
        items=[item.model_dump() for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/persons", response_model=PersonResponse, status_code=status.HTTP_201_CREATED)
async def create_person(
    payload: PersonCreate, request: Request, db: DbSession, user: PersonEditor
) -> PersonResponse:
    return PersonResponse.model_validate(await service(db, user, request).create_person(payload))


@router.get("/persons", response_model=PageResponse)
async def list_persons(
    request: Request,
    db: DbSession,
    user: PersonViewer,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    search: str | None = Query(default=None, max_length=200),
    person_status: str | None = Query(default=None, alias="status", max_length=30),
) -> PageResponse:
    items, total = await service(db, user, request).list_persons(
        search=search,
        status=person_status,
        limit=limit,
        offset=offset,
    )
    return PageResponse(
        items=[item.model_dump() for item in await summarize_person_page(db, items, business_date())],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/persons/{person_id}", response_model=PersonArchiveResponse)
async def get_person_archive(
    person_id: UUID,
    request: Request,
    db: DbSession,
    user: PersonViewer,
    effective_at: date | None = Query(default=None),
) -> PersonArchiveResponse:
    """读取人员档案。

    Requirement: D-095 — effective_at 缺省取业务当天；person 返回「当前生效结果」
    （主档登记值 + 生效日期 ≤ effective_at 的最后一条修正），registered_person
    返回主档登记值，corrections 返回该员工的修正记录。
    """
    person, employments, legal_entity_relations, assignments, agreements = await service(
        db, user, request
    ).person_archive(person_id)
    query_date = effective_at or business_date()
    correction_service = PersonCorrectionService(
        db,
        actor_id=user.id,
        trace_id=str(request.state.trace_id),
    )
    versions = await correction_service.list_field_versions(person_id)
    registered = PersonResponse.model_validate(person)
    effective = registered
    overrides = correction_service.effective_overrides(versions, query_date)
    if overrides:
        merged = registered.model_dump()
        merged.update(overrides)
        effective = PersonResponse.model_validate(merged)
    # EMP-IMPORT-20261130: resolve imported grade codes in one query, without lazy loads.
    dimension_ids = {value for item in assignments for value in (item.level_id, item.grade_id) if value}
    codes = dict((await db.execute(select(JobDimension.id, JobDimension.code).where(JobDimension.id.in_(dimension_ids)))).all()) if dimension_ids else {}
    return PersonArchiveResponse(
        person=effective,
        registered_person=registered,
        employments=[EmploymentResponse.model_validate(item) for item in employments],
        legal_entity_relations=[
            EmploymentLegalEntityRelationResponse.model_validate(item)
            for item in legal_entity_relations
        ],
        assignments=[
            EmploymentAssignmentResponse.model_validate(item).model_copy(update={"level_code": codes.get(item.level_id), "grade_code": codes.get(item.grade_id)}) for item in assignments
        ],
        agreements=[
            AgreementRelationshipResponse.model_validate(item) for item in agreements
        ],
        corrections=[
            PersonCorrectionService.to_response(record, actor_name)
            for record, actor_name in versions
        ],
        effective_at=query_date,
    )


@router.get("/persons/{person_id}/assignment-work-locations")
async def assignment_locations(person_id: UUID, db: DbSession, user: PersonViewer, effective_at: date | None = None):
    return await locations_panel(db, person_id, effective_at or business_date())


@router.put("/persons/{person_id}/assignment-work-locations", status_code=204)
async def save_assignment_location(person_id: UUID, payload: LocationWrite, request: Request, db: DbSession, user: AdminUser):
    await set_location(db, service(db,user,request), person_id, payload)


@router.patch("/persons/{person_id}", response_model=PersonResponse)
async def update_person(
    person_id: UUID,
    payload: PersonUpdate,
    request: Request,
    db: DbSession,
    user: PersonEditor,
) -> PersonResponse:
    return PersonResponse.model_validate(
        await service(db, user, request).update_person(person_id, payload)
    )


@router.post("/persons/{person_id}/reserve-number", response_model=EmployeeNumberResponse)
async def reserve_employee_number(
    person_id: UUID, request: Request, db: DbSession, user: PersonEditor
) -> EmployeeNumberResponse:
    number = await service(db, user, request).reserve_employee_number(person_id)
    return EmployeeNumberResponse(person_id=person_id, employee_number=number)


@router.post("/employments", response_model=EmploymentResponse, status_code=201)
async def create_employment(
    payload: EmploymentCreate, request: Request, db: DbSession, user: AdminUser
) -> EmploymentResponse:
    return EmploymentResponse.model_validate(
        await service(db, user, request).create_employment(payload)
    )


@router.get(
    "/employments/{employment_id}/legal-entity-relations",
    response_model=list[EmploymentLegalEntityRelationResponse],
)
async def list_employment_legal_entity_relations(
    employment_id: UUID,
    request: Request,
    db: DbSession,
    user: AdminUser,
    effective_at: date | None = Query(default=None),
) -> list[EmploymentLegalEntityRelationResponse]:
    items = await service(db, user, request).list_employment_legal_entity_relations(
        employment_id,
        effective_at=effective_at or business_date(),
    )
    return [EmploymentLegalEntityRelationResponse.model_validate(item) for item in items]


@router.post(
    "/employments/{employment_id}/legal-entity-relations",
    response_model=EmploymentLegalEntityRelationResponse,
    status_code=201,
)
async def create_employment_legal_entity_relation_version(
    employment_id: UUID,
    payload: EmploymentLegalEntityRelationCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> EmploymentLegalEntityRelationResponse:
    return EmploymentLegalEntityRelationResponse.model_validate(
        await service(db, user, request).create_employment_legal_entity_relation_version(
            employment_id,
            payload,
        )
    )


@router.post(
    "/employment-assignments",
    response_model=EmploymentAssignmentResponse,
    status_code=201,
)
async def create_employment_assignment(
    payload: EmploymentAssignmentCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> EmploymentAssignmentResponse:
    return EmploymentAssignmentResponse.model_validate(
        await service(db, user, request).create_assignment(payload)
    )


@router.post(
    "/agreement-relationships",
    response_model=AgreementRelationshipResponse,
    status_code=201,
)
async def create_agreement_relationship(
    payload: AgreementRelationshipCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> AgreementRelationshipResponse:
    return AgreementRelationshipResponse.model_validate(
        await service(db, user, request).create_agreement_relationship(payload)
    )


@router.post("/headcount-plans", response_model=HeadcountPlanResponse, status_code=201)
async def create_headcount_plan(
    payload: HeadcountPlanCreate, request: Request, db: DbSession, user: AdminUser
) -> HeadcountPlanResponse:
    return HeadcountPlanResponse.model_validate(
        await service(db, user, request).create_headcount_plan(payload)
    )


@router.get("/headcount-plans", response_model=PageResponse)
async def list_headcount_plans(
    request: Request,
    db: DbSession,
    user: AdminUser,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PageResponse:
    items, total = await service(db, user, request).list_models(
        HeadcountPlan, limit=limit, offset=offset, order_by=HeadcountPlan.period_month
    )
    return PageResponse(
        items=[HeadcountPlanResponse.model_validate(item).model_dump() for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/occupancy-rules", response_model=OccupancyRuleResponse, status_code=201)
async def create_occupancy_rule(
    payload: OccupancyRuleCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> OccupancyRuleResponse:
    return OccupancyRuleResponse.model_validate(
        await service(db, user, request).create_occupancy_rule(payload)
    )


@router.get("/occupancy-rules", response_model=PageResponse)
async def list_occupancy_rules(
    request: Request,
    db: DbSession,
    user: AdminUser,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PageResponse:
    items, total = await service(db, user, request).list_models(
        OccupancyRule,
        limit=limit,
        offset=offset,
        order_by=OccupancyRule.employee_type_code,
    )
    return PageResponse(
        items=[OccupancyRuleResponse.model_validate(item).model_dump() for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/headcount-freezes", response_model=HeadcountFreezeResponse, status_code=201)
async def create_headcount_freeze(
    payload: HeadcountFreezeCreate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> HeadcountFreezeResponse:
    return HeadcountFreezeResponse.model_validate(
        await service(db, user, request).create_headcount_freeze(payload)
    )


@router.get("/headcount-freezes", response_model=PageResponse)
async def list_headcount_freezes(
    request: Request,
    db: DbSession,
    user: AdminUser,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> PageResponse:
    items, total = await service(db, user, request).list_models(
        HeadcountFreeze,
        limit=limit,
        offset=offset,
        order_by=HeadcountFreeze.starts_at.desc(),
    )
    return PageResponse(
        items=[HeadcountFreezeResponse.model_validate(item).model_dump() for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/headcount-freezes/{freeze_id}/close", response_model=HeadcountFreezeResponse)
async def close_headcount_freeze(
    freeze_id: UUID,
    payload: HeadcountFreezeClose,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> HeadcountFreezeResponse:
    return HeadcountFreezeResponse.model_validate(
        await service(db, user, request).close_headcount_freeze(freeze_id, payload.reason)
    )


@router.post(
    "/headcount-snapshots",
    response_model=HeadcountSnapshotBatchResponse,
    status_code=201,
)
async def generate_headcount_snapshot(
    payload: HeadcountSnapshotGenerate,
    request: Request,
    db: DbSession,
    user: AdminUser,
) -> HeadcountSnapshotBatchResponse:
    return HeadcountSnapshotBatchResponse.model_validate(
        await service(db, user, request).generate_headcount_snapshot(payload)
    )


@router.get("/headcount-snapshots", response_model=SnapshotHistoryPage)
async def headcount_snapshot_history(
    request: Request, db: DbSession, user: AdminUser, period_month: date,
    limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0),
) -> SnapshotHistoryPage:
    rows, total = await service(db, user, request).snapshot_history(period_month, limit, offset)
    return SnapshotHistoryPage(items=[
        SnapshotHistoryBatch(**HeadcountSnapshotBatchResponse.model_validate(batch).model_dump(),
                             created_at=batch.created_at, row_count=count)
        for batch, count in rows
    ], total=total, limit=limit, offset=offset)


@router.get("/headcount-snapshots/{batch_id}/lines", response_model=SnapshotHistoryLinePage)
async def headcount_snapshot_lines(
    batch_id: UUID, request: Request, db: DbSession, user: AdminUser,
    organization_id: UUID | None = None, job_id: UUID | None = None,
    limit: int = Query(20, ge=1, le=200), offset: int = Query(0, ge=0),
) -> SnapshotHistoryLinePage:
    rows, total = await service(db, user, request).snapshot_lines(batch_id, organization_id, job_id, limit, offset)
    return SnapshotHistoryLinePage(items=rows, total=total, limit=limit, offset=offset)


@router.get("/headcount-results", response_model=HeadcountResultResponse)
async def get_headcount_results(
    request: Request,
    db: DbSession,
    user: AdminUser,
    period_month: date = Query(),
    as_of: date | None = Query(default=None),
    organization_id: UUID | None = Query(default=None),
    job_id: UUID | None = Query(default=None),
) -> HeadcountResultResponse:
    query_date = as_of or business_date()
    items = await service(db, user, request).headcount_results(
        period_month=period_month,
        as_of=query_date,
        organization_id=organization_id,
        job_id=job_id,
    )
    return HeadcountResultResponse(
        period_month=period_month,
        as_of=query_date,
        items=[HeadcountResultLine.model_validate(item) for item in items],
    )
