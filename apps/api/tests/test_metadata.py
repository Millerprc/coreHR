# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from hris.shared.db.base import Base
from hris.shared.db import models as registered_models
from hris.shared.db import business_models as registered_business_models


def test_phase_one_to_three_tables_are_registered() -> None:
    assert registered_models
    assert registered_business_models
    expected_tables = {
        "organizations",
        "organization_versions",
        "persons",
        "employments",
        "headcount_plans",
        "job_dimensions",
        "job_dimension_versions",
        "job_catalog_versions",
        "recruitment_requests",
        "bpms_submissions",
        "ats_portal_messages",
        "ats_profile_parts",
        "hr_events",
        "workflow_definitions",
        "workflow_instances",
        "attendance_rule_sets",
        "attendance_punches",
        "leave_requests",
        "attendance_daily_results",
        "attendance_monthly_results",
        "data_dictionaries",
        "data_dictionary_items",
        "external_record_links",
        "person_labels",
        "organization_events",
        "organization_leaders",
        "person_bp_memberships",
        "bp_service_scopes",
        "revenue_target_months",
        "outbox_events",
    }

    assert expected_tables <= set(Base.metadata.tables)


def test_recruitment_submission_constraints_match_deployed_names() -> None:
    from sqlalchemy import UniqueConstraint

    names = {tuple(c.columns.keys()): c.name for c in Base.metadata.tables["recruitment_requests"].constraints
             if isinstance(c, UniqueConstraint)}
    assert names[("bpms_submission_id",)] == "uq_ats_request_submission"
    assert names[("pending_change_submission_id",)] == "uq_ats_pending_change"


def test_external_record_links_do_not_store_raw_source_payloads() -> None:
    columns = set(Base.metadata.tables["external_record_links"].columns.keys())

    assert "raw_payload" not in columns
    assert "source_record_id" in columns
    assert "source_checksum" in columns


def test_revenue_months_are_normalized() -> None:
    target_columns = set(Base.metadata.tables["revenue_targets"].columns.keys())
    month_columns = set(Base.metadata.tables["revenue_target_months"].columns.keys())

    assert "monthly_amounts" not in target_columns
    assert {"revenue_target_id", "month", "amount"} <= month_columns
