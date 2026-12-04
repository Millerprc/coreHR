# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS requests: validate master data at the recruitment opening, never gate on headcount."""
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.config import get_settings
from hris.core.errors import ApiError
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workforce.models import JobCatalog, JobCatalogVersion, Organization, OrganizationVersion, RecruitmentRequest
from hris.modules.workflow.extended_schemas import ATSRecruitmentRequestWrite
from hris.modules.workflow.ats_campus import validate_batch
from hris.modules.platform.work_locations import validate_work_locations


def check_change_allowed(row: RecruitmentRequest, revision: int | None, proposed: ATSRecruitmentRequestWrite) -> None:
    if row.status != "published" or not row.recruitment_type_code or row.pending_change_submission_id or row.revision != revision:
        raise ApiError(status_code=409, code="ATS_CHANGE_CONFLICT", message="需求未发布、正在变更审批或版本已更新，请刷新后重试")
    # 已发布需求保留原职位归属，允许修改对外展示名称。
    if row.job_id != proposed.job_id:
        raise ApiError(status_code=409, code="ATS_CHANGE_POSITION", message="已发布需求不能更换关联职位，可修改职位展示名称")


def snapshot(row: RecruitmentRequest) -> dict:
    return ATSRecruitmentRequestWrite.model_validate(row, from_attributes=True).model_dump(mode="json")


async def request_options(db, kind, day, limit, offset):
    # 招聘提报只需有效身份、编码和显示名，不能因此获得组织/职位管理权限或完整档案。
    entity, version, fk = (Organization, OrganizationVersion, OrganizationVersion.organization_id) if kind == "organizations" else (
        JobCatalog, JobCatalogVersion, JobCatalogVersion.job_id)
    ranked = select(entity.id, entity.code, version.name, version.status,
        func.row_number().over(partition_by=entity.id, order_by=(version.effective_from.desc(), version.version.desc())).label("rank")
        ).join(version, fk == entity.id).where(version.effective_from <= day,
            or_(version.effective_to.is_(None), version.effective_to >= day)).subquery()
    options = select(ranked.c.id, ranked.c.code, ranked.c.name).where(ranked.c.rank == 1, ranked.c.status == "active")
    if kind == "jobs":
        options = options.union_all(select(JobCatalog.id, JobCatalog.code, JobCatalog.name).where(
            ~select(JobCatalogVersion.id).where(JobCatalogVersion.job_id == JobCatalog.id).exists(),
            JobCatalog.status == "active", JobCatalog.effective_from <= day,
            or_(JobCatalog.effective_to.is_(None), JobCatalog.effective_to >= day)))
    source = options.subquery()
    total = await db.scalar(select(func.count()).select_from(source))
    rows = (await db.execute(select(source).order_by(source.c.code, source.c.id).offset(offset).limit(limit))).mappings().all()
    return {"items": rows, "total": total, "limit": limit, "offset": offset}


async def validate_references(db: AsyncSession, request: RecruitmentRequest | ATSRecruitmentRequestWrite, *, publishing=False) -> None:
    today = datetime.now(ZoneInfo(get_settings().business_timezone)).date()
    if not request.valid_to or not request.valid_from or request.valid_to < today:
        raise ApiError(status_code=422, code="ATS_REQUEST_EXPIRED", message="招聘需求已截止或有效期缺失")
    day = max(today, request.valid_from)
    # Same lock as ConfigurationService: do not accept a type concurrently being disabled.
    await db.execute(text("LOCK TABLE data_dictionaries, data_dictionary_items IN SHARE ROW EXCLUSIVE MODE"))
    await validate_work_locations(db, request.work_location_codes)
    enabled = await db.scalar(select(DataDictionaryItem.id).join(DataDictionary).where(
        DataDictionary.code == "RECRUITMENT_TYPE", DataDictionary.is_active.is_(True),
        DataDictionaryItem.code == request.recruitment_type_code, DataDictionaryItem.is_active.is_(True)))
    if not enabled:
        raise ApiError(status_code=422, code="ATS_TYPE_DISABLED", message="请选择已启用的招聘类型")
    # 校招批次是 HR 可维护的基础资料；写入、提交审批及发布都使用同一项校验。
    if request.recruitment_type_code == "CAMPUS":
        await validate_batch(db, request, today, publishing=publishing)
    elif request.campus_batch_code is not None:
        raise ApiError(status_code=422, code="ATS_BATCH_NOT_APPLICABLE", message="非校招需求不能填写校招批次")
    org = await db.scalar(select(OrganizationVersion.status).where(
        OrganizationVersion.organization_id == request.organization_id, OrganizationVersion.effective_from <= day,
        or_(OrganizationVersion.effective_to.is_(None), OrganizationVersion.effective_to >= day))
        .order_by(OrganizationVersion.effective_from.desc(), OrganizationVersion.version.desc()).limit(1))
    if org != "active":
        raise ApiError(status_code=422, code="ATS_ORG_INACTIVE", message="所选部门在招聘时点未启用")
    version = await db.scalar(select(JobCatalogVersion.status).where(
        JobCatalogVersion.job_id == request.job_id, JobCatalogVersion.effective_from <= day,
        or_(JobCatalogVersion.effective_to.is_(None), JobCatalogVersion.effective_to >= day))
        .order_by(JobCatalogVersion.effective_from.desc(), JobCatalogVersion.version.desc()).limit(1))
    if version is None and not await db.scalar(select(JobCatalogVersion.id).where(JobCatalogVersion.job_id == request.job_id).limit(1)):
        # Unversioned legacy positions still use the effective interval on their identity record.
        version = await db.scalar(select(JobCatalog.status).where(JobCatalog.id == request.job_id,
            JobCatalog.effective_from <= day, or_(JobCatalog.effective_to.is_(None), JobCatalog.effective_to >= day)))
    if version != "active":
        raise ApiError(status_code=422, code="ATS_JOB_INACTIVE", message="所选职位在招聘时点未启用")
