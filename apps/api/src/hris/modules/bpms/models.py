# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: independent version and submission persistence."""
from typing import Any
from uuid import UUID
from sqlalchemy import JSON, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from hris.shared.db.base import Base, TimestampMixin, UuidPrimaryKeyMixin


class BPMSVersion(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bpms_versions"
    __table_args__ = (UniqueConstraint("code", "version"),)
    code: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    definition: Mapped[dict[str, Any]] = mapped_column(JSON)
    runtime_definition_id: Mapped[UUID | None] = mapped_column(Uuid)
    created_by: Mapped[UUID] = mapped_column(Uuid)


class BPMSSubmission(UuidPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "bpms_submissions"
    __table_args__ = (UniqueConstraint("created_by", "idempotency_key"),)
    version_id: Mapped[UUID] = mapped_column(ForeignKey("bpms_versions.id"))
    created_by: Mapped[UUID] = mapped_column(Uuid)
    idempotency_key: Mapped[UUID] = mapped_column(Uuid)
    checksum: Mapped[str] = mapped_column(String(64))
    values: Mapped[dict[str, Any]] = mapped_column(JSON)
    submitted_values: Mapped[dict[str, Any]] = mapped_column(JSON)
    decision_checksums: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    runtime_instance_id: Mapped[UUID | None] = mapped_column(Uuid)
