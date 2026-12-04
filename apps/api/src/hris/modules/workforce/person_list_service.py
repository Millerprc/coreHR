# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-LIST-20261201: page-scoped, effective-dated personnel list summary."""
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.workforce.extended_schemas import PersonListResponse
from hris.modules.workforce.models import (
    Employment, EmploymentAssignment, JobCatalog, JobCatalogVersion,
    OrganizationVersion, Person,
)
from hris.modules.workforce.organization_models import OrganizationEvent


async def summarize_person_page(session: AsyncSession, persons: list[Person], today: date) -> list[PersonListResponse]:
    if not persons:
        return []
    person_ids = [person.id for person in persons]
    start = func.coalesce(Employment.actual_start_date, Employment.planned_start_date)
    employments = await session.scalars(select(Employment).where(
        Employment.person_id.in_(person_ids), Employment.status != "withdrawn", start <= today,
        or_(Employment.end_date.is_(None), Employment.end_date >= today),
    ).order_by(start.desc(), Employment.created_at.desc(), Employment.id))
    current_employment = {}
    for employment in employments:
        current_employment.setdefault(employment.person_id, employment)
    current_assignment = {}
    if current_employment:
        assignments = await session.scalars(select(EmploymentAssignment).where(
            EmploymentAssignment.employment_id.in_([item.id for item in current_employment.values()]),
            EmploymentAssignment.relation_type == "primary", EmploymentAssignment.effective_from <= today,
            or_(EmploymentAssignment.effective_to.is_(None), EmploymentAssignment.effective_to >= today),
        ).order_by(EmploymentAssignment.effective_from.desc(), EmploymentAssignment.version.desc(), EmploymentAssignment.id))
        for assignment in assignments:
            current_assignment.setdefault(assignment.employment_id, assignment)
    organization_names = {}
    organization_versions = {}
    job_names = {}
    if current_assignment:
        organization_ids = {item.organization_id for item in current_assignment.values()}
        versions = await session.scalars(select(OrganizationVersion).where(
            OrganizationVersion.organization_id.in_(organization_ids), OrganizationVersion.effective_from <= today,
            or_(OrganizationVersion.effective_to.is_(None), OrganizationVersion.effective_to >= today),
        ).order_by(OrganizationVersion.effective_from.desc(), OrganizationVersion.version.desc()))
        for version in versions:
            organization_names.setdefault(version.organization_id, version.name)
            organization_versions.setdefault(version.organization_id, (version.version, version.effective_from))
        plans = await session.scalars(select(OrganizationEvent).where(
            OrganizationEvent.organization_id.in_(organization_ids),
            OrganizationEvent.event_type == "VERSION_CHANGE", OrganizationEvent.status == "planned",
            OrganizationEvent.effective_date <= today,
        ).order_by(OrganizationEvent.effective_date, OrganizationEvent.expected_version, OrganizationEvent.id))
        for plan in plans:
            current = organization_versions.get(plan.organization_id)
            if current is not None and plan.expected_version + 1 > current[0] and plan.effective_date >= current[1]:
                organization_names[plan.organization_id] = plan.payload["name"]
                organization_versions[plan.organization_id] = (plan.expected_version + 1, plan.effective_date)
        job_ids = {item.job_id for item in current_assignment.values() if item.job_id is not None}
        if job_ids:
            versions = await session.scalars(select(JobCatalogVersion).where(
                JobCatalogVersion.job_id.in_(job_ids), JobCatalogVersion.effective_from <= today,
                or_(JobCatalogVersion.effective_to.is_(None), JobCatalogVersion.effective_to >= today),
            ).order_by(JobCatalogVersion.effective_from.desc(), JobCatalogVersion.version.desc()))
            for version in versions:
                job_names.setdefault(version.job_id, version.name)
            # Only genuinely unversioned legacy jobs may use their original name.
            legacy = await session.scalars(select(JobCatalog).where(
                JobCatalog.id.in_(job_ids), JobCatalog.effective_from <= today,
                or_(JobCatalog.effective_to.is_(None), JobCatalog.effective_to >= today),
                ~select(JobCatalogVersion.id).where(JobCatalogVersion.job_id == JobCatalog.id).exists(),
            ))
            for job in legacy:
                job_names[job.id] = job.name
    result = []
    for person in persons:
        item = PersonListResponse.model_validate(person)
        employment = current_employment.get(person.id)
        if employment is not None:
            item.hire_date = employment.actual_start_date or employment.planned_start_date
            assignment = current_assignment.get(employment.id)
            if assignment is not None:
                item.primary_organization_name = organization_names.get(assignment.organization_id)
                item.primary_job_name = job_names.get(assignment.job_id)
        result.append(item)
    return result
