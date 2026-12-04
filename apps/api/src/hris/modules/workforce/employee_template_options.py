# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""EXCEL-OPTIONS-20261201: minimum current reference data for employee imports."""
from datetime import datetime
from zoneinfo import ZoneInfo
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.core.config import get_settings
from hris.modules.platform.models import DataDictionary, DataDictionaryItem
from hris.modules.workforce.models import (
    JobCatalog, JobCatalogVersion, JobDimension, JobDimensionVersion,
    LegalEntity,
)
from hris.modules.workforce.organization_service import OrganizationService
from hris.modules.workforce.employee_import_codec import HEADERS
from hris.shared.excel_templates import MAX_OPTIONS
from hris.core.errors import ApiError


async def employee_template_options(db: AsyncSession, actor_id: UUID) -> tuple[dict[int, list[str]], dict[int, dict[str, str]]]:
    today = datetime.now(ZoneInfo(get_settings().business_timezone)).date()
    values = {"employment_status": ["待入职", "在职", "离职"], "is_primary": ["是"],
              "operation": ["员工初始化"], "change_type": ["员工初始化"], "gender_code": ["男", "女", "未知"]}
    labels = {"organization": await OrganizationService(db, actor_id=actor_id,
        trace_id="employee-template").template_organization_options()}
    values["organization"] = list(labels["organization"])
    queries = {}
    for key, model, version, foreign_key in [
        ("job", JobCatalog, JobCatalogVersion, JobCatalogVersion.job_id),
        ("level", JobDimension, JobDimensionVersion, JobDimensionVersion.dimension_id),
        ("grade", JobDimension, JobDimensionVersion, JobDimensionVersion.dimension_id),
    ]:
        query = select(model.code, version.name).join(version, foreign_key == model.id).where(
            version.status == "active", version.effective_from <= today,
            or_(version.effective_to.is_(None), version.effective_to >= today))
        if key in {"level", "grade"}:
            query = query.where(model.dimension_type == key.upper())
        queries[key] = query.order_by(model.code)
    queries["legal_entity"] = select(LegalEntity.code, LegalEntity.name).where(
        LegalEntity.status == "active", LegalEntity.effective_from <= today,
        or_(LegalEntity.effective_to.is_(None), LegalEntity.effective_to >= today)).order_by(LegalEntity.code)
    queries["employee_type"] = select(DataDictionaryItem.code, DataDictionaryItem.name).join(
        DataDictionary, DataDictionaryItem.dictionary_id == DataDictionary.id).where(
        DataDictionary.code == "EMPLOYEE_TYPE", DataDictionary.is_active.is_(True),
        DataDictionaryItem.is_active.is_(True)).order_by(DataDictionaryItem.code)
    for key, query in queries.items():
        rows = (await db.execute(query.limit(MAX_OPTIONS + 1))).all()
        if len(rows) > MAX_OPTIONS:
            raise ApiError(status_code=422, code="EXCEL_OPTIONS_LIMIT", message="模板选项超过10000条，请缩小资料范围")
        labels[key] = dict(rows)
        values[key] = list(labels[key])
    columns = {key: index for index, (_, key) in enumerate(HEADERS, 1)}
    return ({columns[key]: value for key, value in values.items()},
            {columns[key]: value for key, value in labels.items()})
