# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ORG-HRG-UNIFIED-20261201: one partner type across both canonical stores."""

from datetime import date, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.errors import ApiError
from hris.modules.workforce.organization_models import (
    OrganizationEvent, OrganizationHrg, PersonBpMembership,
)


async def assert_partner_types_exclusive(session: AsyncSession) -> None:
    """Validate the resulting timeline under the shared hierarchy transaction lock.

    Call after flush, before commit. Planned replacements follow get_relations:
    omitted HRG preserves, [] clears, latest due replacement wins per organization.
    No sensitive personnel data is loaded.
    """
    memberships = (await session.scalars(select(PersonBpMembership).where(
        PersonBpMembership.status == "active",
    ))).all()
    if not memberships:
        return
    rows = (await session.scalars(select(OrganizationHrg))).all()
    plans = (await session.scalars(select(OrganizationEvent).where(
        OrganizationEvent.event_type == "VERSION_CHANGE",
        OrganizationEvent.status == "planned",
    ).order_by(OrganizationEvent.effective_date, OrganizationEvent.expected_version))).all()
    replacements = [event for event in plans if event.payload.get("hrg_person_ids") is not None]
    # Between these dates neither the stored relationship nor its projection changes.
    cuts = {row.effective_from for row in rows} | {event.effective_date for event in replacements}
    cuts.update(row.effective_to + timedelta(days=1) for row in rows
                if row.effective_to is not None and row.effective_to < date.max)
    cuts.update(member.effective_from for member in memberships)
    for at in sorted(cuts):
        active_bp = {member.person_id for member in memberships
                     if member.effective_from <= at
                     and (member.effective_to is None or member.effective_to >= at)}
        if not active_bp:
            continue
        by_organization: dict[UUID, set[UUID]] = {}
        for row in rows:
            if row.effective_from <= at and (row.effective_to is None or row.effective_to >= at):
                by_organization.setdefault(row.organization_id, set()).add(row.person_id)
        for event in replacements:
            if event.effective_date > at:
                break
            by_organization[event.organization_id] = {
                UUID(value) for value in event.payload["hrg_person_ids"]
            }
        if any(active_bp.intersection(ids) for ids in by_organization.values()):
            raise ApiError(status_code=409, code="BP_TYPE_OVERLAP",
                           message="同一人员同一有效期间只能兼任一类伙伴，HRG不能与EBP、TBP、FBP重叠")
