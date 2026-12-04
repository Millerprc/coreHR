# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

# Requirement: PEOPLE-RESUME-20261201 — 本机数据库加密附件，不暴露存储路径。
from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, LargeBinary, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from hris.shared.db.base import Base, UuidPrimaryKeyMixin


class PersonAttachment(UuidPrimaryKeyMixin, Base):
    __tablename__ = "person_attachments"
    __table_args__ = (CheckConstraint("size_bytes > 0 AND size_bytes <= 10485760", name="size_limit"),)

    person_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("persons.id"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    key_version: Mapped[str] = mapped_column(String(100), nullable=False)
    nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False, deferred=True)
