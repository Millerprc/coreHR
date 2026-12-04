# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""PEOPLE-ORG-VIEW-20261201: read-only, paged primary/concurrent organization roster."""
from datetime import date
from uuid import UUID

from sqlalchemy import String, Uuid, cast, func, literal, or_, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.errors import ApiError
from hris.core.search import like_pattern
from hris.modules.workforce.concurrent_positions_service import ConcurrentPositionService
from hris.modules.workforce.historical_roster_service import HistoricalRosterService
from hris.modules.workforce.models import (
    Employment, EmploymentAssignment, JobCatalog, JobCatalogVersion,
    OrganizationPersonRelation, Person,
)
from hris.modules.workforce.organization_service import OrganizationService
from hris.modules.workforce.organization_models import OrganizationEvent, OrganizationHrg, OrganizationLeader


async def _annotate_roles(session: AsyncSession, items: list[dict], as_of: date) -> None:
    # PEOPLE-ORG-DIRECTORY-20261201: identity is (row department, person), never a
    # name match or the selected root. Enrich existing rows only; no role-only rows.
    # Three bounded batch queries mirror OrganizationService's relation projection.
    organization_ids = {item["organization_id"] for item in items}
    if not organization_ids:
        return
    roles: dict[str, dict[UUID, set[UUID]]] = {}
    for field, model in (("leader_person_ids", OrganizationLeader), ("hrg_person_ids", OrganizationHrg)):
        by_organization = {organization_id: set() for organization_id in organization_ids}
        rows = (await session.execute(select(model.organization_id, model.person_id).where(
            model.organization_id.in_(organization_ids), model.effective_from <= as_of,
            or_(model.effective_to.is_(None), model.effective_to >= as_of),
        ))).all()
        for organization_id, person_id in rows:
            by_organization[organization_id].add(person_id)
        roles[field] = by_organization
    plans = (await session.scalars(select(OrganizationEvent).where(
        OrganizationEvent.organization_id.in_(organization_ids),
        OrganizationEvent.event_type == "VERSION_CHANGE", OrganizationEvent.status == "planned",
        OrganizationEvent.effective_date <= as_of,
    ).order_by(OrganizationEvent.effective_date, OrganizationEvent.expected_version))).all()
    for plan in plans:
        for field, by_organization in roles.items():
            if plan.payload.get(field) is not None:
                by_organization[plan.organization_id] = {UUID(value) for value in plan.payload[field]}
    for item in items:
        item["is_leader"] = item["person_id"] in roles["leader_person_ids"][item["organization_id"]]
        item["is_hrbp"] = item["person_id"] in roles["hrg_person_ids"][item["organization_id"]]


async def organization_roster(session: AsyncSession, *, organization_service: OrganizationService,
                              organization_id: UUID, as_of: date, include_descendants: bool,
                              search: str | None, limit: int, offset: int) -> tuple[list[dict], int]:
    tree = await organization_service.get_current_tree(as_of)
    nodes = {}
    def collect(items):
        for node in items:
            nodes[node.id] = node
            collect(node.children)
    collect(tree)
    if organization_id not in nodes:
        raise ApiError(status_code=404, code="ORGANIZATION_NOT_FOUND", message="该日期不存在有效部门")
    selected = {organization_id}
    def descendants(node):
        for child in node.children:
            selected.add(child.id)
            descendants(child)
    if include_descendants:
        descendants(nodes[organization_id])

    # Select the effective latest employment BEFORE filtering organizations, so a
    # previous employment cannot leak back in merely because its department matches.
    start = func.coalesce(Employment.actual_start_date, Employment.planned_start_date)
    employed = select(Employment.id, Employment.person_id, func.row_number().over(
        partition_by=Employment.person_id,
        order_by=(start.desc(), Employment.created_at.desc(), Employment.id),
    ).label("rank")).where(start <= as_of, Employment.status != "withdrawn",
                          or_(Employment.end_date.is_(None), Employment.end_date >= as_of)).subquery()
    assignments = select(EmploymentAssignment.id, employed.c.person_id,
        EmploymentAssignment.organization_id, EmploymentAssignment.job_id,
        EmploymentAssignment.effective_from, EmploymentAssignment.effective_to,
        func.row_number().over(partition_by=employed.c.person_id,
            order_by=(EmploymentAssignment.effective_from.desc(), EmploymentAssignment.version.desc(), EmploymentAssignment.id)).label("rank"),
    ).join(employed, employed.c.id == EmploymentAssignment.employment_id).where(
        employed.c.rank == 1, EmploymentAssignment.relation_type == "primary",
        EmploymentAssignment.effective_from <= as_of,
        or_(EmploymentAssignment.effective_to.is_(None), EmploymentAssignment.effective_to >= as_of),
    ).subquery()
    primary = select(assignments.c.id, assignments.c.person_id, assignments.c.organization_id,
        assignments.c.job_id, assignments.c.effective_from, assignments.c.effective_to,
        literal("primary").label("relation_type"), cast(literal(None), String).label("note"),
    ).where(assignments.c.rank == 1, assignments.c.organization_id.in_(selected))
    # D-104: concurrent relations use the person-level source and exclusive end date.
    concurrent = select(OrganizationPersonRelation.id, OrganizationPersonRelation.person_id,
        OrganizationPersonRelation.organization_id, cast(literal(None), Uuid).label("job_id"),
        OrganizationPersonRelation.effective_from, OrganizationPersonRelation.effective_to,
        literal("concurrent").label("relation_type"), OrganizationPersonRelation.note,
    ).where(OrganizationPersonRelation.relation_type == "concurrent",
        OrganizationPersonRelation.organization_id.in_(selected),
        OrganizationPersonRelation.effective_from <= as_of,
        or_(OrganizationPersonRelation.effective_to.is_(None), OrganizationPersonRelation.effective_to > as_of))
    relations = union_all(primary, concurrent).subquery()
    name = HistoricalRosterService(session)._time_point_display_name(as_of)
    query = select(relations, Person.employee_number, name.label("display_name")).join(Person, Person.id == relations.c.person_id)
    if search and search.strip():
        pattern = like_pattern(search.strip())
        query = query.where(or_(name.ilike(pattern, escape="\\"), Person.employee_number.ilike(pattern, escape="\\")))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(Person.employee_number.nulls_last(), Person.id,
        relations.c.organization_id, relations.c.relation_type, relations.c.id).limit(limit).offset(offset))).mappings().all()
    items = []
    for row in rows:
        job_id = row["job_id"]
        if row["relation_type"] == "concurrent":
            raw = ConcurrentPositionService._decode_note(row["note"]).get("job_id")
            try:
                job_id = UUID(str(raw)) if raw else None
            except (ValueError, TypeError):
                job_id = None
        items.append({key: row[key] for key in ("person_id", "employee_number", "display_name",
            "organization_id", "relation_type", "effective_from", "effective_to")} | {
            "id": f'{row["relation_type"]}:{row["id"]}', "job_id": job_id,
            "organization_name": nodes[row["organization_id"]].name, "job_name": None})
    job_ids = {item["job_id"] for item in items if item["job_id"]}
    names = {}
    if job_ids:
        versions = await session.scalars(select(JobCatalogVersion).where(JobCatalogVersion.job_id.in_(job_ids),
            JobCatalogVersion.effective_from <= as_of,
            or_(JobCatalogVersion.effective_to.is_(None), JobCatalogVersion.effective_to >= as_of),
        ).order_by(JobCatalogVersion.effective_from.desc(), JobCatalogVersion.version.desc()))
        for version in versions:
            names.setdefault(version.job_id, version.name)
        legacy = await session.scalars(select(JobCatalog).where(JobCatalog.id.in_(job_ids),
            JobCatalog.effective_from <= as_of, or_(JobCatalog.effective_to.is_(None), JobCatalog.effective_to >= as_of),
            ~select(JobCatalogVersion.id).where(JobCatalogVersion.job_id == JobCatalog.id).exists()))
        for job in legacy:
            names[job.id] = job.name
    for item in items:
        item["job_name"] = names.get(item["job_id"])
    await _annotate_roles(session, items, as_of)
    return items, int(total or 0)
