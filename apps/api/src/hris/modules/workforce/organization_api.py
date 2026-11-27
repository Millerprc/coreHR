# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.concurrency import VersionCommand
from hris.core.database import get_db
from hris.core.errors import ApiError
from hris.modules.platform.dependencies import require_permission
from hris.modules.platform.models import UserAccount
from hris.modules.workforce.organization_schemas import (
    BpMembershipCreate,
    BpMembershipView,
    BpServiceScopeSet,
    CostAllocationSet,
    CostAllocationView,
    CostCenterCreate,
    CostCenterEdit,
    CostCenterView,
    OrganizationCreate,
    OrganizationEdit,
    OrganizationEventPage,
    OrganizationEventView,
    OrganizationLeaderSet,
    OrganizationLegalEntitySet,
    OrganizationRelationsView,
    OrganizationSiblingOrder,
    OrganizationTreeNode,
    OrganizationTypeCreate,
    OrganizationTypeUpdate,
    OrganizationTypeView,
    OrganizationVersionCreate,
    OrganizationView,
    RelationSetView,
    RevenueAggregationView,
    RevenueTargetSet,
    RevenueTargetView,
)
from hris.modules.workforce.organization_service import OrganizationService


router = APIRouter(tags=["phase-1-organization"])
DbSession = Annotated[AsyncSession, Depends(get_db)]
OrganizationViewer = Annotated[
    UserAccount,
    Depends(require_permission("ORGANIZATION_VIEW")),
]
OrganizationAdmin = Annotated[
    UserAccount,
    Depends(require_permission("ORGANIZATION_ADMIN")),
]
OrganizationEventOperator = Annotated[
    UserAccount,
    Depends(require_permission("ORGANIZATION_EVENT_APPLY")),
]


def service(
    db: AsyncSession,
    user: UserAccount,
    request: Request,
) -> OrganizationService:
    return OrganizationService(
        db,
        actor_id=user.id,
        trace_id=str(request.state.trace_id),
    )


@router.post(
    "/api/v1/organization-types",
    response_model=OrganizationTypeView,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization_type(
    payload: OrganizationTypeCreate,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> OrganizationTypeView:
    return await service(db, user, request).create_type(payload)


@router.get(
    "/api/v1/organization-types",
    response_model=list[OrganizationTypeView],
)
async def list_organization_types(
    request: Request,
    db: DbSession,
    user: OrganizationViewer,
    active_only: bool = Query(default=False),
) -> list[OrganizationTypeView]:
    return await service(db, user, request).list_types(active_only)


@router.patch(
    "/api/v1/organization-types/{type_id}",
    response_model=OrganizationTypeView,
)
async def update_organization_type(
    type_id: UUID,
    payload: OrganizationTypeUpdate,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> OrganizationTypeView:
    return await service(db, user, request).update_type(type_id, payload)


@router.post(
    "/api/v1/organizations",
    response_model=OrganizationView,
    status_code=status.HTTP_201_CREATED,
)
async def create_organization(
    payload: OrganizationCreate,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> OrganizationView:
    return await service(db, user, request).create(payload)


@router.get(
    "/api/v1/organizations/tree",
    response_model=list[OrganizationTreeNode],
)
async def current_organization_tree(
    request: Request,
    db: DbSession,
    user: OrganizationViewer,
    as_of: date | None = Query(default=None),
) -> list[OrganizationTreeNode]:
    if "effective_at" in request.query_params:
        # Requirement: D-103 — 组织树的时点查询统一使用 as_of；
        # effective_at 仍是组织详情专用的时点参数，在组织树上继续拒绝。
        raise ApiError(
            status_code=422,
            code="CURRENT_TREE_ONLY",
            message="组织树的时点查询请使用 as_of 参数，effective_at 仅用于组织详情",
        )
    organization_service = service(db, user, request)
    # Requirement: D-103 — 不传 as_of 时返回当前树，响应结构与既有调用方一致；
    # Requirement: D-013 — 组织树只允许查看当前与历史时点，未来时点一律拒绝；
    # Requirement: D-059 — 时点组织树内嵌在既有组织架构页与组织详情，不新建待生效事件页面。
    if as_of is not None and as_of > organization_service.business_date():
        raise ApiError(
            status_code=422,
            code="CURRENT_OR_HISTORY_TREE_ONLY",
            message="只支持查看当前与历史时点的组织架构",
        )
    return await organization_service.get_current_tree(as_of)


@router.put("/api/v1/organizations/sibling-order", response_model=list[OrganizationTreeNode])
async def reorder_organization_siblings(
    payload: OrganizationSiblingOrder,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> list[OrganizationTreeNode]:
    return await service(db, user, request).reorder_siblings(payload)


@router.get(
    "/api/v1/organizations/{organization_id}",
    response_model=OrganizationView,
)
async def get_organization(
    organization_id: UUID,
    request: Request,
    db: DbSession,
    user: OrganizationViewer,
    effective_at: date | None = Query(default=None),
) -> OrganizationView:
    organization_service = service(db, user, request)
    return await organization_service.get_as_of(
        organization_id,
        effective_at or organization_service.business_date(),
    )


@router.get(
    "/api/v1/organizations/{organization_id}/events",
    response_model=OrganizationEventPage,
)
async def list_organization_change_events(
    organization_id: UUID,
    request: Request,
    db: DbSession,
    user: OrganizationViewer,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> OrganizationEventPage:
    # Requirement: ORG-PROT-002 — 新标签页中的变更记录沿用组织查看权限。
    return await service(db, user, request).list_change_events(
        organization_id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/api/v1/organizations/{organization_id}/versions",
    response_model=OrganizationEventView,
    status_code=status.HTTP_201_CREATED,
)
async def schedule_organization_version(
    organization_id: UUID,
    payload: OrganizationVersionCreate,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> OrganizationEventView:
    return await service(db, user, request).schedule_version(
        organization_id,
        payload,
    )


@router.post(
    "/api/v1/organization-events/{event_id}/cancel",
    response_model=OrganizationEventView,
)
async def cancel_organization_event(
    event_id: UUID,
    command: VersionCommand,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> OrganizationEventView:
    return await service(db, user, request).cancel_event(event_id, command)


@router.post("/api/v1/organizations/{organization_id}/corrections", response_model=OrganizationView)
async def correct_organization(organization_id: UUID, payload: OrganizationEdit, request: Request, db: DbSession, user: OrganizationAdmin) -> OrganizationView:
    return await service(db, user, request).correct_current(organization_id, payload)


@router.patch("/api/v1/organization-events/{event_id}", response_model=OrganizationEventView)
async def edit_organization_event(event_id: UUID, payload: OrganizationEdit, request: Request, db: DbSession, user: OrganizationAdmin) -> OrganizationEventView:
    return await service(db, user, request).edit_planned(event_id, payload)


@router.post("/api/v1/organization-events/apply-due")
async def apply_due_organization_events(
    request: Request,
    db: DbSession,
    user: OrganizationEventOperator,
    business_date: date | None = Query(default=None),
) -> dict[str, object]:
    organization_service = service(db, user, request)
    effective_date = business_date or organization_service.business_date()
    applied_count = await organization_service.apply_due_events(effective_date)
    return {
        "business_date": effective_date.isoformat(),
        "applied_count": applied_count,
    }


@router.put(
    "/api/v1/organizations/{organization_id}/legal-entities",
    response_model=RelationSetView,
)
async def set_organization_legal_entities(
    organization_id: UUID,
    payload: OrganizationLegalEntitySet,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> RelationSetView:
    return await service(db, user, request).set_legal_entities(
        organization_id,
        payload,
    )


@router.put(
    "/api/v1/organizations/{organization_id}/leaders",
    response_model=RelationSetView,
)
async def set_organization_leaders(
    organization_id: UUID,
    payload: OrganizationLeaderSet,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> RelationSetView:
    return await service(db, user, request).set_leaders(
        organization_id,
        payload,
    )


@router.post(
    "/api/v1/bp-memberships",
    response_model=BpMembershipView,
    status_code=status.HTTP_201_CREATED,
)
async def create_bp_membership(
    payload: BpMembershipCreate,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> BpMembershipView:
    return await service(db, user, request).create_bp_membership(payload)


@router.put(
    "/api/v1/bp-memberships/{membership_id}/service-scopes",
    response_model=BpMembershipView,
)
async def set_bp_service_scopes(
    membership_id: UUID,
    payload: BpServiceScopeSet,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> BpMembershipView:
    return await service(db, user, request).set_bp_service_scopes(
        membership_id,
        payload,
    )


@router.get(
    "/api/v1/bp-memberships/{membership_id}",
    response_model=BpMembershipView,
)
async def get_bp_membership(
    membership_id: UUID,
    request: Request,
    db: DbSession,
    user: OrganizationViewer,
) -> BpMembershipView:
    return await service(db, user, request).get_bp_membership(membership_id)


@router.get(
    "/api/v1/organizations/{organization_id}/relations",
    response_model=OrganizationRelationsView,
)
async def get_organization_relations(
    organization_id: UUID,
    request: Request,
    db: DbSession,
    user: OrganizationViewer,
    effective_at: date | None = Query(default=None),
) -> OrganizationRelationsView:
    organization_service = service(db, user, request)
    return await organization_service.get_relations(
        organization_id,
        effective_at or organization_service.business_date(),
    )


@router.post(
    "/api/v1/cost-centers",
    response_model=CostCenterView,
    status_code=status.HTTP_201_CREATED,
)
async def create_cost_center(
    payload: CostCenterCreate,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> CostCenterView:
    return await service(db, user, request).create_cost_center(payload)


@router.patch("/api/v1/cost-centers/{center_id}", response_model=CostCenterView)
async def edit_cost_center(center_id: UUID, payload: CostCenterEdit, request: Request, db: DbSession, user: OrganizationAdmin) -> CostCenterView:
    return await service(db, user, request).edit_cost_center(center_id, payload)


@router.get(
    "/api/v1/cost-centers",
    response_model=list[CostCenterView],
)
async def list_cost_centers(
    request: Request,
    db: DbSession,
    user: OrganizationViewer,
) -> list[CostCenterView]:
    return await service(db, user, request).list_cost_centers()


@router.put(
    "/api/v1/organizations/{organization_id}/cost-allocation",
    response_model=CostAllocationView,
)
async def set_organization_cost_allocation(
    organization_id: UUID,
    payload: CostAllocationSet,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> CostAllocationView:
    return await service(db, user, request).set_cost_allocation(
        organization_id,
        payload,
    )


@router.get(
    "/api/v1/organizations/{organization_id}/cost-allocation",
    response_model=CostAllocationView,
)
async def get_organization_cost_allocation(
    organization_id: UUID,
    request: Request,
    db: DbSession,
    user: OrganizationViewer,
    effective_at: date | None = Query(default=None),
) -> CostAllocationView:
    organization_service = service(db, user, request)
    return await organization_service.get_cost_allocation_as_of(
        organization_id,
        effective_at or organization_service.business_date(),
    )


@router.put(
    "/api/v1/organizations/{organization_id}/revenue-targets/{year}/{currency_code}",
    response_model=RevenueTargetView,
)
async def set_organization_revenue_target(
    organization_id: UUID,
    year: int,
    currency_code: str,
    payload: RevenueTargetSet,
    request: Request,
    db: DbSession,
    user: OrganizationAdmin,
) -> RevenueTargetView:
    if payload.year != year or payload.currency_code != currency_code:
        raise ApiError(
            status_code=422,
            code="REVENUE_PATH_MISMATCH",
            message="路径中的年度和币种必须与请求体一致",
        )
    return await service(db, user, request).set_revenue_target(
        organization_id,
        payload,
    )


@router.get(
    "/api/v1/organizations/{organization_id}/revenue-targets",
    response_model=RevenueAggregationView,
)
async def get_organization_revenue_targets(
    organization_id: UUID,
    request: Request,
    db: DbSession,
    user: OrganizationViewer,
    year: int = Query(ge=2000, le=2200),
    include_descendants: bool = Query(default=False),
) -> RevenueAggregationView:
    return await service(db, user, request).aggregate_revenue_tree(
        organization_id,
        year,
        include_descendants=include_descendants,
    )
