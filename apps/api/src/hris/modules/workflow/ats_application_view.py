# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from sqlalchemy import Date, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.config import get_settings
from hris.modules.workflow.ats_candidate_view import current_resume_names
from hris.modules.workflow.extended_schemas import JobApplicationListItem, JobApplicationResponse
from hris.modules.workflow.models import Candidate, JobApplication
from hris.modules.workforce.models import JobCatalog, JobCatalogVersion, OrganizationVersion, RecruitmentRequest


async def application_views(db: AsyncSession, items: list[JobApplication]) -> list[JobApplicationListItem]:
    if not items:
        return []
    # 投递时间取记录创建时间；旧单无发布名时按投递业务日查职位、部门，不读首屏下拉目录。
    day = func.timezone(get_settings().business_timezone, JobApplication.created_at).cast(Date)

    def name_on_day(version, match):
        return (select(version.name).where(match, version.effective_from <= day,
                    or_(version.effective_to.is_(None), version.effective_to >= day))
                .order_by(version.effective_from.desc(), version.version.desc()).limit(1)
                .correlate(RecruitmentRequest, JobApplication).scalar_subquery())

    req = RecruitmentRequest
    job = name_on_day(JobCatalogVersion, JobCatalogVersion.job_id == req.job_id)
    org = name_on_day(OrganizationVersion, OrganizationVersion.organization_id == req.organization_id)
    rows = await db.execute(
        select(JobApplication.id, Candidate.display_name, req.request_number, req.recruitment_type_code,
               func.coalesce(req.position_title, job, JobCatalog.name), org)
        .select_from(JobApplication).join(Candidate, Candidate.id == JobApplication.candidate_id)
        .join(req, req.id == JobApplication.recruitment_request_id).join(JobCatalog, JobCatalog.id == req.job_id)
        .where(JobApplication.id.in_([item.id for item in items]))
    )
    fields = {app_id: (name, number, kind, title, org_name) for app_id, name, number, kind, title, org_name in rows}
    names = await current_resume_names(db, {item.candidate_id for item in items})
    result = []
    for item in items:
        name, number, kind, title, org_name = fields[item.id]
        result.append(JobApplicationListItem(
            **JobApplicationResponse.model_validate(item).model_dump(), candidate_name=names.get(item.candidate_id) or name,
            job_title=title, organization_name=org_name, request_number=number,
            applied_at=item.created_at, is_legacy_request=kind is None))
    return result
