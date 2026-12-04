# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""PEOPLE-ORG-VIEW-20261201: organization roster requires both view permissions."""
from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.database import get_db
from hris.core.errors import ApiError
from hris.modules.platform.dependencies import require_permission
from hris.modules.platform.models import UserAccount
from hris.modules.workforce.organization_service import OrganizationService
from hris.modules.workforce.people_organization_roster_service import organization_roster

router = APIRouter(prefix="/api/v1/workforce", tags=["people-organization-roster"],
                   dependencies=[Depends(require_permission("ORGANIZATION_VIEW"))])


class OrganizationRosterRow(BaseModel):
    id: str
    person_id: UUID
    employee_number: str | None
    display_name: str | None
    organization_id: UUID
    organization_name: str
    job_id: UUID | None
    job_name: str | None
    relation_type: Literal["primary", "concurrent"]
    # PEOPLE-ORG-DIRECTORY-20261201: compatibility name is_hrbp reads canonical HRG.
    is_leader: bool
    is_hrbp: bool
    effective_from: date
    effective_to: date | None


class OrganizationRosterPage(BaseModel):
    as_of: date
    items: list[OrganizationRosterRow]
    total: int
    limit: int
    offset: int


@router.get("/people/organization-roster", response_model=OrganizationRosterPage)
async def get_organization_roster(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[UserAccount, Depends(require_permission("PERSON_VIEW"))],
    organization_id: UUID = Query(), as_of: date | None = Query(default=None),
    include_descendants: bool = Query(default=False), search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=20, ge=1, le=200), offset: int = Query(default=0, ge=0),
) -> OrganizationRosterPage:
    service = OrganizationService(db, actor_id=user.id, trace_id=getattr(request.state, "trace_id", ""))
    day = as_of or service.business_date()
    if day > service.business_date():
        raise ApiError(status_code=422, code="ORGANIZATION_FUTURE_VIEW_UNSUPPORTED", message="组织架构只支持当前与历史日期")
    items, total = await organization_roster(db, organization_service=service, organization_id=organization_id,
        as_of=day, include_descendants=include_descendants, search=search, limit=limit, offset=offset)
    return OrganizationRosterPage(as_of=day, items=[OrganizationRosterRow(**item) for item in items], total=total, limit=limit, offset=offset)
