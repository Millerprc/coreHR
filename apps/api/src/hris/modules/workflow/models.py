# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from hris.shared.db.base import Base, TimestampMixin, UuidPrimaryKeyMixin


class WorkflowDefinition(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workflow_definitions"

    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    active_version: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)


class WorkflowVersion(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workflow_versions"
    __table_args__ = (
        UniqueConstraint("workflow_definition_id", "version"),
    )

    workflow_definition_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("workflow_definitions.id"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    definition: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    change_reason: Mapped[str] = mapped_column(String(500), nullable=False)


class WorkflowInstance(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workflow_instances"

    instance_number: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
    )
    workflow_version_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("workflow_versions.id"),
        nullable=False,
    )
    business_object_type: Mapped[str] = mapped_column(String(50), nullable=False)
    business_object_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    current_node_code: Mapped[str | None] = mapped_column(String(80))
    started_by: Mapped[UUID | None] = mapped_column(Uuid)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    context: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)


class WorkflowTask(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workflow_tasks"
    # Requirement: D-115 —— 待办查询（`workflow/queries.py::list_tasks`）的过滤是
    # `assignee_ref` / `status`，排序是 `created_at DESC`，计数与列表用的是同一组条件。
    # 这三列原先都没有索引，待办列表在数据量上来后是全表扫 + 排序。
    # 复合索引把「过滤 + 排序 + 计数」一次做完：前导列 assignee_ref 命中「我的待办」，
    # 第三列 created_at 让 ORDER BY 直接走索引（免排序）。
    __table_args__ = (
        Index(
            "ix_workflow_tasks_assignee_status_created",
            "assignee_ref",
            "status",
            "created_at",
        ),
    )

    workflow_instance_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("workflow_instances.id"),
        nullable=False,
        index=True,
    )
    node_code: Mapped[str] = mapped_column(String(80), nullable=False)
    sign_mode: Mapped[str] = mapped_column(String(10), nullable=False)
    assignee_type: Mapped[str] = mapped_column(String(30), nullable=False)
    assignee_ref: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    decision: Mapped[str | None] = mapped_column(String(30))
    comment: Mapped[str | None] = mapped_column(Text)
    decided_by: Mapped[UUID | None] = mapped_column(Uuid)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 超时提醒标记：调度器给超时任务发提醒后写入，避免重复提醒；不代表任何审批结论。
    overdue_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkflowTransition(UuidPrimaryKeyMixin, Base):
    """流转历史（只追加）。

    每一次流程流转（同意 / 驳回 / 撤销 / 取消 / 转办 / 加签 / 退回 / 超时提醒）
    都写一行，与状态变更在同一个事务里提交。表上由数据库触发器禁止 UPDATE / DELETE。
    `actor_id` 为空表示系统动作（没有人工操作人）。
    """

    __tablename__ = "workflow_transitions"
    __table_args__ = (
        CheckConstraint(
            "action IN ('approve', 'reject', 'rollback', 'cancel', 'transfer', "
            "'add_sign', 'return', 'timeout_reminder')",
            name="action_allowed",
        ),
        CheckConstraint(
            "from_status IN ('running', 'returned', 'completed', 'rejected', "
            "'withdrawn', 'cancelled')",
            name="from_status_allowed",
        ),
        CheckConstraint(
            "to_status IN ('running', 'returned', 'completed', 'rejected', "
            "'withdrawn', 'cancelled')",
            name="to_status_allowed",
        ),
        Index(
            "ix_workflow_transitions_instance_created",
            "instance_id",
            "created_at",
        ),
    )

    instance_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("workflow_instances.id"),
        nullable=False,
        index=True,
    )
    from_node_code: Mapped[str | None] = mapped_column(String(80))
    to_node_code: Mapped[str | None] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    from_status: Mapped[str] = mapped_column(String(30), nullable=False)
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_id: Mapped[UUID | None] = mapped_column(Uuid)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class Candidate(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "candidates"
    mobile_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    email_digest: Mapped[str | None] = mapped_column(String(64), unique=True)

    candidate_number: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False,
    )
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    linked_person_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
    )


class SubmittedResume(UuidPrimaryKeyMixin, Base):
    """一次单投/批投只保留一份不可变密文，文件名亦不以明文保存。"""
    __tablename__ = "ats_submitted_resumes"
    key_version: Mapped[str] = mapped_column(String(80))
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)


class JobApplication(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "job_applications"
    resume_snapshot_id: Mapped[UUID | None] = mapped_column(ForeignKey("ats_submitted_resumes.id"))

    @property
    def has_resume_file(self):
        return self.resume_snapshot_id is not None
    __table_args__ = (
        UniqueConstraint("candidate_id", "recruitment_request_id", "attempt_no", name="uq_application_attempt"),
    )

    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    referrer_person_id: Mapped[UUID | None] = mapped_column(Uuid, ForeignKey("persons.id"))
    candidate_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("candidates.id"),
        nullable=False,
        index=True,
    )
    recruitment_request_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("recruitment_requests.id"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    current_stage: Mapped[str | None] = mapped_column(String(50))
    offer_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )


class Screening(TimestampMixin, Base):
    """同一个人在同一应聘即使兼任两种评估角色，也只填写一份评估。"""
    __tablename__ = "ats_resume_screenings"
    application_id: Mapped[UUID] = mapped_column(ForeignKey("job_applications.id"), primary_key=True)
    person_id: Mapped[UUID] = mapped_column(ForeignKey("persons.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(20))
    fields: Mapped[dict] = mapped_column(JSON)


class ApplicationHireConversion(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "application_hire_conversions"

    application_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("job_applications.id"),
        unique=True,
        nullable=False,
    )
    candidate_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("candidates.id"),
        nullable=False,
        index=True,
    )
    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    employment_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("employments.id"),
        unique=True,
        nullable=False,
    )
    assignment_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("employment_assignments.id"),
        unique=True,
        nullable=False,
    )
    idempotency_key: Mapped[UUID] = mapped_column(Uuid, unique=True, nullable=False)
    request_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    planned_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    employee_type_code: Mapped[str] = mapped_column(String(50), nullable=False)
    converted_by: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    converted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )


class ContractRecord(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "contract_records"
    __table_args__ = (
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from",
            name="effective_period_order",
        ),
        CheckConstraint(
            "employment_id IS NULL OR agreement_relationship_id IS NULL",
            name="single_relation_type",
        ),
        CheckConstraint("expiry_notice_days >= 0", name="expiry_notice_days_nonnegative"),
        CheckConstraint("version > 0", name="version_positive"),
    )

    person_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("persons.id"),
        nullable=False,
        index=True,
    )
    employment_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("employments.id"),
    )
    agreement_relationship_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("agreement_relationships.id"),
    )
    predecessor_contract_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("contract_records.id"),
        index=True,
    )
    contract_type_code: Mapped[str] = mapped_column(String(50), nullable=False)
    contract_number: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )
    legal_entity_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey("legal_entities.id"),
    )
    signed_on: Mapped[date | None] = mapped_column(Date)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    expiry_notice_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    metadata_payload: Mapped[dict[str, Any]] = mapped_column(
        JSON,
        nullable=False,
        default=dict,
    )
