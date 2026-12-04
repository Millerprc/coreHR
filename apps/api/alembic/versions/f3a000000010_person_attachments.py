# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""PEOPLE-RESUME-20261201: local encrypted personnel attachments."""
from alembic import op
import sqlalchemy as sa

revision = "f3a000000010"
down_revision = "f3a000000009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("person_attachments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("person_id", sa.Uuid(), sa.ForeignKey("persons.id"), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("key_version", sa.String(100), nullable=False),
        sa.Column("nonce", sa.LargeBinary(), nullable=False),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("size_bytes > 0 AND size_bytes <= 10485760", name="size_limit"))
    op.create_index("ix_person_attachments_person_id", "person_attachments", ["person_id"])


def downgrade() -> None:
    # PEOPLE-RESUME-20261201: 已上传原件不随结构回退被静默删除。
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE person_attachments IN ACCESS EXCLUSIVE MODE"))
    if connection.execute(sa.text("SELECT EXISTS (SELECT 1 FROM person_attachments)")).scalar_one():
        raise RuntimeError("人员附件已有数据，禁止直接降级删除，请先确认备份迁移方案")
    op.drop_table("person_attachments")
