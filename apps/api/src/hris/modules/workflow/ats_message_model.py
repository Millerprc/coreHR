# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Candidate inbox entries contain public progress copy only, never audit payloads."""
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from hris.shared.db.base import Base, UuidPrimaryKeyMixin


class PortalMessage(UuidPrimaryKeyMixin, Base):
    __tablename__ = "ats_portal_messages"
    __table_args__ = (Index("ix_ats_messages_recipient_time", "candidate_id", "created_at", "id"),)
    candidate_id: Mapped[UUID] = mapped_column(ForeignKey("candidates.id"))
    application_id: Mapped[UUID] = mapped_column(ForeignKey("job_applications.id"))
    title: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(String(250))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


PUBLIC_STATES = {"active": "已投递", "screening": "简历评估中", "interview": "安排面试", "offer": "Offer 环节",
                 "withdrawn": "已撤回", "offer_declined": "已拒绝 Offer", "rejected": "本次应聘已结束", "hired": "待入职"}
