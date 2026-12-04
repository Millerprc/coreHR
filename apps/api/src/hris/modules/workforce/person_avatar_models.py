# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-AVATAR-20261201: one encrypted current avatar per person."""
from uuid import UUID
from sqlalchemy import ForeignKey, LargeBinary, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column
from hris.shared.db.base import Base, TimestampMixin


class PersonAvatar(TimestampMixin, Base):
    __tablename__ = "person_avatars"
    person_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("persons.id"), primary_key=True)
    version: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    key_version: Mapped[str] = mapped_column(String(50), nullable=False)
    nonce: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
