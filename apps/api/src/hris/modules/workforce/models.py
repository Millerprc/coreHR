# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from hris.shared.db.base import Base, TimestampMixin, UuidPrimaryKeyMixin


class OrganizationType(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "organization_types"

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Organization(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "organizations"

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    # ORG-SORT-20261119: shared display order is immediate, independent of effective versions.
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class OrganizationVersion(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "organization_versions"
    __table_args__ = (
        UniqueConstraint("organization_id", "version"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    organization_type_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organization_types.id"),
        nullable=False,
    )
    parent_organization_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
    )
    country_code: Mapped[str | None] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    change_reason: Mapped[str | None] = mapped_column(String(500))


class LegalEntity(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "legal_entities"
    __table_args__ = (
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    registered_name: Mapped[str | None] = mapped_column(String(300))
    country_code: Mapped[str] = mapped_column(String(3), nullable=False)
    registration_number: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)


class OrganizationLegalEntity(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "organization_legal_entities"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "legal_entity_id",
            "effective_from",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    legal_entity_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("legal_entities.id"),
        nullable=False,
        index=True,
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class JobCatalog(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_catalog"
    __table_args__ = (
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    level_code: Mapped[str | None] = mapped_column(String(50))
    grade_code: Mapped[str | None] = mapped_column(String(50))
    class_code: Mapped[str | None] = mapped_column(String(50))
    sequence_code: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class JobDimension(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_dimensions"
    __table_args__ = (
        UniqueConstraint("dimension_type", "code"),
    )

    dimension_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)


class JobDimensionVersion(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_dimension_versions"
    __table_args__ = (
        UniqueConstraint("dimension_id", "version"),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    dimension_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("job_dimensions.id"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    parent_dimension_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("job_dimensions.id"),
        index=True,
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notes: Mapped[str | None] = mapped_column(String(1000))
    change_reason: Mapped[str] = mapped_column(String(500), nullable=False)


class JobCatalogVersion(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_catalog_versions"
    # WFC-POSITION-R20261118: preserve legacy columns; new references belong to each version.
    duty_dimension_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("job_dimensions.id"))
    subclass_dimension_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("job_dimensions.id"))
    grade_ranges: Mapped[list[dict[str, str]]] = mapped_column(JSON, nullable=False, default=list)
    __table_args__ = (
        UniqueConstraint("job_id", "version"),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    job_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("job_catalog.id"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    level_dimension_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("job_dimensions.id"),
        index=True,
    )
    grade_dimension_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("job_dimensions.id"),
        index=True,
    )
    class_dimension_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("job_dimensions.id"),
        index=True,
    )
    sequence_dimension_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("job_dimensions.id"),
        index=True,
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_job_id: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(String(1000))
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    change_reason: Mapped[str] = mapped_column(String(500), nullable=False)


class CostCenter(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "cost_centers"
    __table_args__ = (
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    country_code: Mapped[str | None] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class OrganizationCostAllocation(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "organization_cost_allocations"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "cost_center_id",
            "effective_from",
            "version",
        ),
        CheckConstraint(
            "allocation_percent > 0 AND allocation_percent <= 100",
            name="allocation_percent_range",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    cost_center_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("cost_centers.id"),
        nullable=False,
    )
    allocation_percent: Mapped[Decimal] = mapped_column(
        Numeric(7, 4),
        nullable=False,
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class RevenueTarget(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "revenue_targets"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "year",
            "currency_code",
            "version",
        ),
        CheckConstraint("annual_amount >= 0", name="annual_amount_nonnegative"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    annual_amount: Mapped[Decimal] = mapped_column(Numeric(20, 4), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    change_reason: Mapped[str] = mapped_column(String(500), nullable=False)


class Person(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "persons"
    # EMP-IMPORT-20261130: preserve initialization fields independently of display name.
    nickname: Mapped[str | None] = mapped_column(String(200))
    first_work_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(String(1000))
    __table_args__ = (
        CheckConstraint(
            "employee_number IS NULL OR employee_number ~ '^[0-9]{6}$'",
            name="employee_number_format",
        ),
    )

    employee_number: Mapped[str | None] = mapped_column(
        String(6),
        unique=True,
        index=True,
    )
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    former_name: Mapped[str | None] = mapped_column(String(200))
    gender_code: Mapped[str | None] = mapped_column(String(30))
    birth_date: Mapped[date | None] = mapped_column(Date)
    ethnicity_code: Mapped[str | None] = mapped_column(String(50))
    nationality_code: Mapped[str | None] = mapped_column(String(3))
    country_code: Mapped[str | None] = mapped_column(String(3))
    marital_status_code: Mapped[str | None] = mapped_column(String(50))
    political_status_code: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")


class PersonFieldVersion(UuidPrimaryKeyMixin, TimestampMixin, Base):
    """人员基础信息的字段级生效日期版本（更正记录）。

    Requirement: D-095 — 基础信息的「编辑」与「修正」是两个语义不同的写操作：
    「编辑」直接覆盖主档、立即生效；「修正」不覆盖主档，而是把
    「从某一天起正确的值」登记成一条带生效日期的版本记录。

    语义来源：docs/01-foundation/08-人事数据与事件规范.md §2 的分层模型
    「业务事件 / 更正记录 → 当前有效结果 + 有效期历史」。生效日期切片按
    「人 + 字段」维度维护，形态对齐 EmploymentLegalEntityRelation：
    同一字段的相邻版本首尾相接（上一条的 effective_to 等于下一条
    effective_from 的前一天），因此当前结果 = 主档登记值 + 生效日期 ≤
    查询日期的最后一条修正。
    """

    __tablename__ = "person_field_versions"
    __table_args__ = (
        UniqueConstraint(
            "person_id",
            "field_code",
            "version",
            name="uq_person_field_versions_person_field_version",
        ),
        # 同一字段的同一生效日期只允许一条修正，否则两条记录会在同一天互相矛盾。
        UniqueConstraint(
            "person_id",
            "field_code",
            "effective_from",
            name="uq_person_field_versions_person_field_effective_from",
        ),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    field_code: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 修正后的登记值；NULL 表示把该字段清空。日期型字段存 ISO 日期字符串。
    new_value: Mapped[str | None] = mapped_column(String(200))
    change_reason: Mapped[str | None] = mapped_column(String(500))
    created_by: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)


class PersonLabel(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "person_labels"
    __table_args__ = (
        UniqueConstraint(
            "person_id",
            "label_type",
            "label_name",
            "effective_from",
            "source",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    label_name: Mapped[str] = mapped_column(String(255), nullable=False)
    label_type: Mapped[str] = mapped_column(String(100), nullable=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class PersonDocument(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "person_documents"
    __table_args__ = (
        UniqueConstraint(
            "person_id",
            "document_type_code",
            "issuing_country_code",
            "document_number_digest",
            name="uq_person_documents_identity_digest",
        ),
        CheckConstraint(
            "expiry_date IS NULL OR issue_date IS NULL OR expiry_date >= issue_date",
            name="document_date_order",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    document_type_code: Mapped[str] = mapped_column(String(50), nullable=False)
    issuing_country_code: Mapped[str] = mapped_column(String(3), nullable=False)
    issue_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verification_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="unverified"
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    document_number_key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    document_number_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    document_number_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    masked_document_number: Mapped[str] = mapped_column(String(255), nullable=False)
    document_number_digest: Mapped[str] = mapped_column(String(64), nullable=False, index=True)


class PersonContact(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "person_contacts"
    __table_args__ = (
        UniqueConstraint(
            "person_id",
            "contact_type",
            "contact_value_digest",
            "effective_from",
            name="uq_person_contacts_value_effective",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    contact_type: Mapped[str] = mapped_column(String(30), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    contact_value_key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    contact_value_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    contact_value_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    masked_contact_value: Mapped[str] = mapped_column(String(320), nullable=False)
    contact_value_digest: Mapped[str] = mapped_column(String(64), nullable=False, index=True)


class PersonAddress(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "person_addresses"
    __table_args__ = (
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    address_type: Mapped[str] = mapped_column(String(30), nullable=False)
    country_code: Mapped[str] = mapped_column(String(3), nullable=False)
    region_code: Mapped[str | None] = mapped_column(String(50))
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    address_detail_key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    address_detail_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    address_detail_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    masked_address_detail: Mapped[str] = mapped_column(String(500), nullable=False)


class EmergencyContact(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "emergency_contacts"
    __table_args__ = (
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    relationship_code: Mapped[str] = mapped_column(String(50), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    name_key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    name_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    masked_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone_key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    phone_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    phone_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    masked_phone: Mapped[str] = mapped_column(String(50), nullable=False)
    phone_digest: Mapped[str] = mapped_column(String(64), nullable=False, index=True)


class EducationRecord(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "education_records"
    __table_args__ = (
        CheckConstraint(
            "study_end_date IS NULL OR study_end_date >= study_start_date",
            name="study_period_order",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    education_level_code: Mapped[str] = mapped_column(String(50), nullable=False)
    study_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    study_end_date: Mapped[date | None] = mapped_column(Date)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    institution_name_key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    institution_name_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    institution_name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    masked_institution_name: Mapped[str] = mapped_column(String(300), nullable=False)
    major_name_key_version: Mapped[str | None] = mapped_column(String(50))
    major_name_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    major_name_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    masked_major_name: Mapped[str | None] = mapped_column(String(200))
    # PEOPLE-RESUME-20261201: nullable encrypted additions preserve old records.
    education_description_key_version: Mapped[str | None] = mapped_column(String(50))
    education_description_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    education_description_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    masked_education_description: Mapped[str | None] = mapped_column(String(300))


class WorkExperience(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "work_experiences"
    __table_args__ = (
        CheckConstraint(
            "work_end_date IS NULL OR work_end_date >= work_start_date",
            name="work_period_order",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    work_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    work_end_date: Mapped[date | None] = mapped_column(Date)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    employer_name_key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    employer_name_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    employer_name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    masked_employer_name: Mapped[str] = mapped_column(String(300), nullable=False)
    job_title_key_version: Mapped[str | None] = mapped_column(String(50))
    job_title_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    job_title_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    masked_job_title: Mapped[str | None] = mapped_column(String(200))
    job_description_key_version: Mapped[str | None] = mapped_column(String(50))
    job_description_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    job_description_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    masked_job_description: Mapped[str | None] = mapped_column(String(300))


class ProjectExperience(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "project_experiences"
    __table_args__ = (
        CheckConstraint("project_end_date IS NULL OR project_end_date >= project_start_date", name="project_period_order"),
        CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="effective_period_order"),
    )
    person_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("persons.id"), nullable=False, index=True)
    project_start_date: Mapped[date] = mapped_column(Date)
    project_end_date: Mapped[date | None] = mapped_column(Date)
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    project_name_key_version: Mapped[str] = mapped_column(String(50))
    project_name_nonce: Mapped[bytes] = mapped_column(LargeBinary)
    project_name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    masked_project_name: Mapped[str] = mapped_column(String(300))
    project_responsibilities_key_version: Mapped[str] = mapped_column(String(50))
    project_responsibilities_nonce: Mapped[bytes] = mapped_column(LargeBinary)
    project_responsibilities_ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    masked_project_responsibilities: Mapped[str] = mapped_column(String(300))


class FamilyMember(UuidPrimaryKeyMixin, TimestampMixin, Base):
    # PEOPLE-FAMILY-20261201: existing family rows are the single source, no emergency-contact copy.
    is_emergency_contact: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    phone_key_version: Mapped[str | None] = mapped_column(String(50))
    phone_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    phone_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    masked_phone: Mapped[str | None] = mapped_column(String(300))
    occupation_key_version: Mapped[str | None] = mapped_column(String(50))
    occupation_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    occupation_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    masked_occupation: Mapped[str | None] = mapped_column(String(300))
    notes_key_version: Mapped[str | None] = mapped_column(String(50))
    notes_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    notes_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    masked_notes: Mapped[str | None] = mapped_column(String(300))
    __tablename__ = "family_members"
    __table_args__ = (
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    relationship_code: Mapped[str] = mapped_column(String(50), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    name_key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    name_nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    name_ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    masked_name: Mapped[str] = mapped_column(String(200), nullable=False)


class Employment(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "employments"
    __table_args__ = (
        CheckConstraint(
            "end_date IS NULL OR end_date >= COALESCE(actual_start_date, planned_start_date)",
            name="employment_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    employee_type_code: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    planned_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    actual_start_date: Mapped[date | None] = mapped_column(Date)
    probation_end_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    end_reason_code: Mapped[str | None] = mapped_column(String(50))
    contract_legal_entity_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("legal_entities.id"),
    )
    payroll_legal_entity_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("legal_entities.id"),
    )
    social_insurance_legal_entity_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("legal_entities.id"),
    )
    tax_legal_entity_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("legal_entities.id"),
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class EmploymentLegalEntityRelation(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "employment_legal_entity_relations"
    __table_args__ = (
        UniqueConstraint(
            "employment_id",
            "relation_kind",
            "version",
            name="uq_employment_legal_entity_relations_employment_kind_version",
        ),
        UniqueConstraint(
            "employment_id",
            "relation_kind",
            "effective_from",
            name="uq_employment_legal_entity_relations_employment_kind_effective",
        ),
        CheckConstraint(
            "relation_kind IN ('contract', 'payroll', 'social_insurance', 'tax')",
            name="supported_relation_kind",
        ),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    employment_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("employments.id"),
        nullable=False,
        index=True,
    )
    relation_kind: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    legal_entity_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("legal_entities.id"),
        nullable=False,
        index=True,
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    source_event_id: Mapped[UUID | None] = mapped_column(Uuid)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    change_reason: Mapped[str] = mapped_column(String(500), nullable=False)


class EmploymentAssignment(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "employment_assignments"
    # EMP-IMPORT-20261130: the employee's selected grade is not the job's allowed range.
    level_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("job_dimensions.id"))
    grade_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("job_dimensions.id"))
    __table_args__ = (
        CheckConstraint("(level_id IS NULL) = (grade_id IS NULL)", name="level_grade_pair"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    employment_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("employments.id"),
        nullable=False,
        index=True,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("job_catalog.id"))
    relation_type: Mapped[str] = mapped_column(String(30), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    source_event_id: Mapped[UUID | None] = mapped_column(Uuid)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class OrganizationPersonRelation(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "organization_person_relations"
    __table_args__ = (
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    relation_type: Mapped[str] = mapped_column(String(30), nullable=False)
    bp_type: Mapped[str | None] = mapped_column(String(10))
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(500))


class AssignmentWorkLocation(UuidPrimaryKeyMixin, Base):
    # 工作地归属一条主职或兼岗；独立生效，不覆盖人员或任职历史。
    __tablename__ = "assignment_work_locations"
    __table_args__ = (
        CheckConstraint("(assignment_id IS NULL) <> (concurrent_id IS NULL)", name="one_relation"),
        UniqueConstraint("assignment_id", "effective_from"),
        UniqueConstraint("concurrent_id", "effective_from"),
    )
    assignment_id: Mapped[UUID | None] = mapped_column(ForeignKey("employment_assignments.id"))
    concurrent_id: Mapped[UUID | None] = mapped_column(ForeignKey("organization_person_relations.id"))
    effective_from: Mapped[date] = mapped_column(Date)
    work_location_code: Mapped[str | None] = mapped_column(String(100))


class ReportingRelation(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "reporting_relations"
    __table_args__ = (
        CheckConstraint(
            "manager_person_id <> subordinate_person_id",
            name="different_people",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    manager_person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    subordinate_person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    relation_type: Mapped[str] = mapped_column(String(20), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)


class AgreementRelationship(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agreement_relationships"
    __table_args__ = (
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    agreement_type_code: Mapped[str] = mapped_column(String(50), nullable=False)
    legal_entity_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("legal_entities.id"),
    )
    counterparty_name: Mapped[str | None] = mapped_column(String(300))
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(50), nullable=False)


class HeadcountPlan(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "headcount_plans"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "job_id",
            "period_month",
            "version",
        ),
        CheckConstraint("planned_count >= 0", name="planned_count_nonnegative"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("job_catalog.id"),
        nullable=False,
        index=True,
    )
    period_month: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    planned_count: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    change_reason: Mapped[str] = mapped_column(String(500), nullable=False)


class OccupancyRule(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "occupancy_rules"
    __table_args__ = (
        UniqueConstraint("employee_type_code", "effective_from", "version"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
    )

    employee_type_code: Mapped[str] = mapped_column(String(50), nullable=False)
    counts_for_headcount: Mapped[bool] = mapped_column(Boolean, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class HeadcountFreeze(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "headcount_freezes"

    freeze_type: Mapped[str] = mapped_column(String(20), nullable=False)
    period_month: Mapped[date | None] = mapped_column(Date, index=True)
    organization_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
    )
    job_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("job_catalog.id"))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(500), nullable=False)


class SnapshotBatch(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "snapshot_batches"
    __table_args__ = (
        UniqueConstraint("snapshot_type", "boundary_at", "version"),
    )

    snapshot_type: Mapped[str] = mapped_column(String(30), nullable=False)
    period_month: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    timezone: Mapped[str] = mapped_column(String(100), nullable=False)
    boundary_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    rule_version: Mapped[str] = mapped_column(String(50), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    parent_batch_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("snapshot_batches.id"),
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500))


class HeadcountSnapshot(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "headcount_snapshots"
    __table_args__ = (
        UniqueConstraint("batch_id", "organization_id", "job_id"),
    )

    batch_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("snapshot_batches.id"),
        nullable=False,
        index=True,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
        nullable=False,
    )
    job_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("job_catalog.id"),
        nullable=False,
    )
    headcount_plan_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("headcount_plans.id"),
    )
    person_count: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class RecruitmentRequest(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "recruitment_requests"
    # ATS-CONTACTS：按选人顺序保存内部联系人，角色不是审批人或对外招聘联系方式。
    leader_person_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid()), default=list, server_default="{}")
    hrg_person_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid()), default=list, server_default="{}")
    # 招聘需求可挂多个工作地；不为历史职位猜测城市。
    work_location_codes: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list, server_default="{}")
    revision: Mapped[int] = mapped_column(Integer, server_default="1", nullable=False)
    pending_change_submission_id: Mapped[UUID | None] = mapped_column(ForeignKey("bpms_submissions.id"))
    # ATS: null type identifies historical demand-only records; never publish them as approved.
    recruitment_type_code: Mapped[str | None] = mapped_column(String(100))
    campus_batch_code: Mapped[str | None] = mapped_column(String(50))
    position_title: Mapped[str | None] = mapped_column(String(200))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    jd: Mapped[str | None] = mapped_column(Text)
    salary_min: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    salary_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    salary_period: Mapped[str | None] = mapped_column(String(10))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bpms_submission_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("bpms_submissions.id"))
    __table_args__ = (
        # 与已部署的招聘审批迁移保持同名；无需重建约束。
        UniqueConstraint("bpms_submission_id", name="uq_ats_request_submission"),
        UniqueConstraint("pending_change_submission_id", name="uq_ats_pending_change"),
        CheckConstraint("cardinality(leader_person_ids) <= 3", name="leader_person_ids_limit"),
        CheckConstraint("cardinality(hrg_person_ids) <= 3", name="hrg_person_ids_limit"),
        CheckConstraint("requested_count > 0", name="requested_count_positive"),
    )

    request_number: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
    )
    organization_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )
    job_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("job_catalog.id"),
        nullable=False,
    )
    requested_count: Mapped[int] = mapped_column(Integer, nullable=False)
    target_month: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    workflow_instance_id: Mapped[UUID | None] = mapped_column(Uuid)


class RecruitmentChange(Base):
    """发布单的审批提案单独保存；任何未批准的字段均不进入候选人端。"""
    __tablename__ = "ats_recruitment_changes"
    submission_id: Mapped[UUID] = mapped_column(ForeignKey("bpms_submissions.id"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(ForeignKey("recruitment_requests.id"), index=True)
    base_revision: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text)
    proposed: Mapped[dict[str, Any]] = mapped_column(JSON)


class HrEvent(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "hr_events"
    __table_args__ = (
        UniqueConstraint("event_number"),
    )

    event_number: Mapped[str] = mapped_column(String(50), nullable=False)
    idempotency_key: Mapped[UUID | None] = mapped_column(Uuid, unique=True)
    request_checksum: Mapped[str | None] = mapped_column(String(64))
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    object_type: Mapped[str] = mapped_column(String(50), nullable=False)
    object_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    before_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    planned_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    actual_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    workflow_instance_id: Mapped[UUID | None] = mapped_column(Uuid)
    related_event_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("hr_events.id"),
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class AuditLog(UuidPrimaryKeyMixin, Base):
    __tablename__ = "audit_logs"
    # Requirement: D-115 —— 审计查询支持按「动作」「对象类型」过滤
    # （`platform/audit_service.py` 的 filters），这两个列原先没有索引，
    # 审计列表在数据量上来后是全表扫。`actor_id` / `object_id` / `trace_id` / `occurred_at`
    # 本来就有单列索引，这里补齐剩下的两个过滤维度。
    __table_args__ = (
        Index("ix_audit_logs_action", "action"),
        Index("ix_audit_logs_object_type", "object_type"),
    )

    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    actor_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    trace_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    object_type: Mapped[str] = mapped_column(String(50), nullable=False)
    object_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    reason: Mapped[str | None] = mapped_column(String(500))
    before_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    after_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    source: Mapped[str] = mapped_column(String(50), nullable=False)
