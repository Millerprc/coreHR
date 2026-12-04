# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS demo-only identities never discover an existing candidate by phone."""
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, JSON, LargeBinary, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from hris.shared.db.base import Base


class PortalIdentity(Base):
    __tablename__ = "ats_demo_identities"
    phone: Mapped[str] = mapped_column(String(11), primary_key=True)
    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("candidates.id"), nullable=False, unique=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PortalReceipt(Base):
    __tablename__ = "ats_portal_receipts"
    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("candidates.id"), primary_key=True)
    key: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    checksum: Mapped[str] = mapped_column(String(64))
    items: Mapped[list] = mapped_column(JSON)


class PortalSecurity(Base):
    __tablename__ = "ats_portal_security"
    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("candidates.id"), primary_key=True)
    password_hash: Mapped[str | None] = mapped_column(String(256))
    failures: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


# 迁移加载门户模型时不得依赖 HTTP 路由；否则候选人简历表会被误判为多余表。
class ProfilePart(Base):
    __tablename__ = "ats_profile_parts"
    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("candidates.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(12), primary_key=True)
    key_version: Mapped[str] = mapped_column(String(80))
    nonce: Mapped[bytes] = mapped_column(LargeBinary)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
