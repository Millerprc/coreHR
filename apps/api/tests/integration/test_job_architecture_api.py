# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from hris.modules.workforce.models import JobCatalogVersion, JobDimensionVersion


pytestmark = pytest.mark.asyncio


async def test_position_taxonomy_ranges_and_atomic_import(business_client: AsyncClient, admin_token: str) -> None:
    """WFC-POSITION-R20261118: classify manually, preview safely, preserve multiple intervals."""
    client, headers = business_client, _auth(admin_token)
    base = {"effective_from": "2026-01-01", "change_reason": "synthetic architecture"}
    rows = [
        {"dimension_type": "FAMILY", "code": "GROUP", "name": "集团"},
        {"dimension_type": "CATEGORY", "code": "PRODUCT", "name": "产品", "parent_dimension_type": "FAMILY", "parent_dimension_code": "GROUP"},
        {"dimension_type": "SUBCATEGORY", "code": "PLATFORM", "name": "平台型", "parent_dimension_type": "CATEGORY", "parent_dimension_code": "PRODUCT"},
        {"dimension_type": "DUTY", "code": "EXPERT", "name": "专家"},
        *[{"dimension_type": "LEVEL", "code": code, "name": code} for code in ("P7", "P8")],
        *[{"dimension_type": "GRADE", "code": code, "name": name, "sort_order": rank} for code, name, rank in (("LOW", "低", 1), ("MID", "中", 2), ("HIGH", "高", 3))],
    ]
    rows = [{**base, **row} for row in rows]
    endpoint = "/api/v1/workforce/job-dimensions/import"
    preview = await client.post(endpoint, headers=headers, json={"rows": rows, "dry_run": True})
    assert preview.status_code == 200, preview.text
    assert preview.json() == {"total": 9, "valid": 9, "errors": [], "committed": False}
    empty = await client.get("/api/v1/workforce/job-dimensions?effective_at=2026-01-01", headers=headers)
    assert empty.json()["total"] == 0
    commit = await client.post(endpoint, headers=headers, json={"rows": rows, "dry_run": False})
    assert commit.json()["committed"] is True, commit.text
    bad = await client.post(endpoint, headers=headers, json={"rows": [
        {**base, "dimension_type": "DUTY", "code": "TEMP", "name": "临时"},
        {**base, "dimension_type": "CATEGORY", "code": "BAD", "name": "错误", "parent_dimension_type": "DUTY", "parent_dimension_code": "EXPERT"},
    ], "dry_run": False})
    assert bad.json()["committed"] is False
    assert bad.json()["errors"][0]["row"] == 2
    dimensions = (await client.get("/api/v1/workforce/job-dimensions?effective_at=2026-01-01", headers=headers)).json()["items"]
    assert not any(item["code"] == "TEMP" for item in dimensions)
    payload = {**base, "code": "HRIS", "name": "HRIS专家", "duty_code": "EXPERT", "subclass_code": "PLATFORM", "grade_ranges": [
        {"level_code": "P7", "grade_min_code": "MID", "grade_max_code": "HIGH"},
        {"level_code": "P8", "grade_min_code": "LOW", "grade_max_code": "MID"},
    ]}
    created = await client.post("/api/v1/workforce/jobs", headers=headers, json=payload)
    assert created.status_code == 201, created.text
    saved = created.json()
    assert saved["grade_ranges"] == payload["grade_ranges"]
    assert (saved["family_code"], saved["category_code"], saved["duty_code"]) == ("GROUP", "PRODUCT", "EXPERT")
    assert saved["sequence_code"] == ""
    listed = (await client.get("/api/v1/workforce/jobs?effective_at=2026-01-01", headers=headers)).json()["items"][0]
    assert listed["grade_ranges"] == saved["grade_ranges"]
    for ranges in ([{"level_code": "P7", "grade_min_code": "HIGH", "grade_max_code": "LOW"}], [payload["grade_ranges"][0], payload["grade_ranges"][0]]):
        rejected = await client.post("/api/v1/workforce/jobs", headers=headers, json={**payload, "code": "BAD_JOB", "grade_ranges": ranges})
        assert rejected.status_code == 422, rejected.text
    duty = next(item for item in dimensions if item["code"] == "EXPERT")
    disabled = await client.post(f"/api/v1/workforce/job-dimensions/{duty['id']}/versions", headers=headers, json={
        "name": "专家", "status": "inactive", "effective_from": "2026-02-01", "change_reason": "test disable",
    })
    assert disabled.status_code == 409, disabled.text
    assert disabled.json()["code"] == "JOB_DIMENSION_REFERENCED"
    shortened = await client.post(f"/api/v1/workforce/job-dimensions/{duty['id']}/versions", headers=headers, json={
        "name": "专家", "status": "active", "effective_from": "2026-02-01", "effective_to": "2026-02-28", "change_reason": "test shorten",
    })
    assert shortened.status_code == 409, shortened.text
    family = await client.post("/api/v1/workforce/job-dimensions", headers=headers, json={**base, "dimension_type": "FAMILY", "code": "BU", "name": "BU"})
    assert family.status_code == 201
    category = next(item for item in dimensions if item["code"] == "PRODUCT")
    moved = await client.post(f"/api/v1/workforce/job-dimensions/{category['id']}/versions", headers=headers, json={
        "name": "产品", "parent_dimension_type": "FAMILY", "parent_dimension_code": "BU", "effective_from": "2026-03-01", "change_reason": "test move",
    })
    assert moved.status_code == 201, moved.text
    historical = (await client.get("/api/v1/workforce/jobs?effective_at=2026-02-01", headers=headers)).json()["items"][0]
    future = (await client.get("/api/v1/workforce/jobs?effective_at=2026-03-01", headers=headers)).json()["items"][0]
    assert historical["family_code"] == "GROUP"
    assert future["family_code"] == "BU"
    unauthenticated = await client.post(endpoint, json={"rows": rows, "dry_run": False})
    assert unauthenticated.status_code == 401
    # Synthetic inactive intermediate grade: endpoints alone cannot validate a continuous interval.
    gap = await client.post("/api/v1/workforce/job-dimensions", headers=headers, json={
        **base, "dimension_type": "GRADE", "code": "GAP", "name": "禁用中间项", "sort_order": 2, "status": "inactive",
    })
    assert gap.status_code == 409, gap.text
    assert gap.json()["code"] == "JOB_GRADE_RANK_REFERENCED"
    legacy_batch = await client.post("/api/v1/governance/import-batches/validate", headers=headers, json={
        "entity_type": "job_dimension", "source_system": "synthetic", "source_table": "synthetic_grade",
        "idempotency_key": str(uuid4()), "rows": [{"source_record_id": "legacy-gap", "data": {
            "dimension_type": "GRADE", "dimension_code": "LEGACY_GAP", "dimension_name": "旧导入插入",
            "sort_order": 2, "effective_from": "2026-01-01", "status": "active",
        }}],
    })
    assert legacy_batch.status_code == 201, legacy_batch.text
    legacy_execute = await client.post(f"/api/v1/governance/import-batches/{legacy_batch.json()['id']}/execute", headers=headers, json={"reason": "synthetic legacy guard"})
    assert legacy_execute.status_code == 200, legacy_execute.text
    assert legacy_execute.json()["imported_rows"] == 0
    assert legacy_execute.json()["rejected_rows"] == 1
    for code, rank, state in (("EXTRA_LOW", 10, "active"), ("GAP", 20, "inactive"), ("EXTRA_HIGH", 30, "active")):
        extra = await client.post("/api/v1/workforce/job-dimensions", headers=headers, json={
            **base, "dimension_type": "GRADE", "code": code, "name": code, "sort_order": rank, "status": state,
        })
        assert extra.status_code == 201, extra.text
    moved_grade = await client.post(f"/api/v1/workforce/job-dimensions/{extra.json()['id']}/versions", headers=headers, json={
        "name": "EXTRA_HIGH", "sort_order": 2, "effective_from": "2026-02-01", "change_reason": "test move rank",
    })
    assert moved_grade.status_code == 409, moved_grade.text
    invalid_interval = await client.post("/api/v1/workforce/jobs", headers=headers, json={
        **payload, "code": "GAP_JOB", "grade_ranges": [{"level_code": "P7", "grade_min_code": "EXTRA_LOW", "grade_max_code": "EXTRA_HIGH"}],
    })
    assert invalid_interval.status_code == 422, invalid_interval.text
    assert invalid_interval.json()["code"] == "JOB_GRADE_RANGE_INVALID"


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_dimension(
    client: AsyncClient,
    token: str,
    *,
    dimension_type: str,
    code: str,
    name: str,
    parent_type: str | None = None,
    parent_code: str | None = None,
) -> dict[str, object]:
    response = await client.post(
        "/api/v1/workforce/job-dimensions",
        headers=_auth(token),
        json={
            "dimension_type": dimension_type,
            "code": code,
            "name": name,
            "parent_dimension_type": parent_type,
            "parent_dimension_code": parent_code,
            "sort_order": 10,
            "effective_from": "2026-01-01",
            "status": "active",
            "change_reason": "建立合成职务体系",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_job_dimensions_and_jobs_keep_effective_dated_versions(
    business_client: AsyncClient,
    admin_token: str,
    db_session: AsyncSession,
) -> None:
    sequence = await _create_dimension(
        business_client,
        admin_token,
        dimension_type="SEQUENCE",
        code="TECH",
        name="技术",
    )
    await _create_dimension(
        business_client,
        admin_token,
        dimension_type="CLASS",
        code="CLASS_02",
        name="二级职类",
        parent_type="SEQUENCE",
        parent_code="TECH",
    )
    await _create_dimension(
        business_client,
        admin_token,
        dimension_type="GRADE",
        code="GRADE_02",
        name="二等",
        parent_type="CLASS",
        parent_code="CLASS_02",
    )
    await _create_dimension(
        business_client,
        admin_token,
        dimension_type="LEVEL",
        code="LEVEL_06",
        name="六级",
        parent_type="GRADE",
        parent_code="GRADE_02",
    )

    job = await business_client.post(
        "/api/v1/workforce/jobs",
        headers=_auth(admin_token),
        json={
            "code": "JOB_LABOR_PRODUCT_GM",
            "name": "劳动者产品部总经理",
            "level_code": "LEVEL_06",
            "grade_code": "GRADE_02",
            "class_code": "CLASS_02",
            "sequence_code": "TECH",
            "effective_from": "2026-01-01",
            "status": "active",
            "change_reason": "建立合成职务",
        },
    )
    assert job.status_code == 201, job.text
    assert job.json()["version"] == 1

    version = await business_client.post(
        f"/api/v1/workforce/jobs/{job.json()['id']}/versions",
        headers=_auth(admin_token),
        json={
            "name": "劳动者产品部总经理（新版）",
            "level_code": "LEVEL_06",
            "grade_code": "GRADE_02",
            "class_code": "CLASS_02",
            "sequence_code": "TECH",
            "effective_from": "2027-01-01",
            "status": "active",
            "change_reason": "年度职务版本调整",
        },
    )
    assert version.status_code == 201, version.text
    assert version.json()["version"] == 2

    old_view = await business_client.get(
        "/api/v1/workforce/jobs?effective_at=2026-06-30&limit=200&offset=0",
        headers=_auth(admin_token),
    )
    new_view = await business_client.get(
        "/api/v1/workforce/jobs?effective_at=2027-01-01&limit=200&offset=0",
        headers=_auth(admin_token),
    )
    assert old_view.status_code == 200, old_view.text
    assert new_view.status_code == 200, new_view.text
    assert old_view.json()["items"][0]["name"] == "劳动者产品部总经理"
    assert new_view.json()["items"][0]["name"] == "劳动者产品部总经理（新版）"

    versions = list(
        (
            await db_session.scalars(
                select(JobCatalogVersion)
                .where(JobCatalogVersion.job_id == UUID(job.json()["id"]))
                .order_by(JobCatalogVersion.version)
            )
        ).all()
    )
    assert versions[0].effective_to == date(2026, 12, 31)
    assert not versions[0].is_current
    assert versions[1].is_current

    dimension_version = await business_client.post(
        f"/api/v1/workforce/job-dimensions/{sequence['id']}/versions",
        headers=_auth(admin_token),
        json={
            "name": "技术序列",
            "sort_order": 20,
            "effective_from": "2027-01-01",
            "status": "active",
            "change_reason": "规范序列名称",
        },
    )
    assert dimension_version.status_code == 201, dimension_version.text
    stored_dimension_versions = list(
        (
            await db_session.scalars(
                select(JobDimensionVersion)
                .where(JobDimensionVersion.dimension_id == UUID(str(sequence["id"])))
                .order_by(JobDimensionVersion.version)
            )
        ).all()
    )
    assert stored_dimension_versions[0].effective_to == date(2026, 12, 31)


async def test_job_creation_rejects_unknown_or_inactive_dimensions(
    business_client: AsyncClient,
    admin_token: str,
) -> None:
    rejected = await business_client.post(
        "/api/v1/workforce/jobs",
        headers=_auth(admin_token),
        json={
            "code": "JOB_INVALID_DIMENSIONS",
            "name": "无效维度职务",
            "level_code": "UNKNOWN_LEVEL",
            "grade_code": "UNKNOWN_GRADE",
            "class_code": "UNKNOWN_CLASS",
            "sequence_code": "UNKNOWN_SEQUENCE",
            "effective_from": "2026-01-01",
            "status": "active",
            "change_reason": "验证无效维度拒绝",
        },
    )
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()["code"] == "JOB_DIMENSION_NOT_EFFECTIVE"
