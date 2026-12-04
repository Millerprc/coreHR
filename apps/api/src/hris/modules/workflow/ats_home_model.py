# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
from datetime import date

from sqlalchemy import Boolean, CheckConstraint, Date, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from hris.shared.db.base import Base, UuidPrimaryKeyMixin


class HomeContent(UuidPrimaryKeyMixin, Base):
    """ATS 首页投放独立于招聘需求；不在候选人的私人站内信中写副本。"""

    __tablename__ = "ats_home_content"
    __table_args__ = (
        CheckConstraint("kind IN ('banner','notice','faq')", name="kind"),
        CheckConstraint("status IN ('draft','published')", name="status"),
        CheckConstraint("scope IN ('all','social','campus','batch') AND "
                        "((scope = 'batch') = (campus_batch_code IS NOT NULL))", name="scope"),
        CheckConstraint("starts_on IS NULL OR ends_on IS NULL OR starts_on <= ends_on", name="window"),
        Index("ix_ats_home_delivery", "status", "kind", "scope", "sort_order"),
    )
    kind: Mapped[str] = mapped_column(String(10))
    scope: Mapped[str] = mapped_column(String(10))
    campus_batch_code: Mapped[str | None] = mapped_column(String(50))
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    desktop_image: Mapped[str | None] = mapped_column(Text)
    mobile_image: Mapped[str | None] = mapped_column(Text)
    link_url: Mapped[str | None] = mapped_column(String(2048))
    sort_order: Mapped[int] = mapped_column(Integer)
    pinned: Mapped[bool] = mapped_column(Boolean)
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="draft")
    revision: Mapped[int] = mapped_column(Integer, default=1)
