# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""招聘首页运营，仅新增空表，不替换任何现有招聘或候选人数据。"""
from alembic import op
import sqlalchemy as sa

revision = "a71200000009"
down_revision = "a71200000008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ats_home_content",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("scope", sa.String(10), nullable=False),
        sa.Column("campus_batch_code", sa.String(50)),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("desktop_image", sa.Text),
        sa.Column("mobile_image", sa.Text),
        sa.Column("link_url", sa.String(2048)),
        sa.Column("sort_order", sa.Integer, nullable=False),
        sa.Column("pinned", sa.Boolean, nullable=False),
        sa.Column("starts_on", sa.Date),
        sa.Column("ends_on", sa.Date),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("revision", sa.Integer, nullable=False),
        sa.CheckConstraint("kind IN ('banner','notice','faq')", name="kind"),
        sa.CheckConstraint("status IN ('draft','published')", name="status"),
        sa.CheckConstraint("scope IN ('all','social','campus','batch') AND "
                           "((scope = 'batch') = (campus_batch_code IS NOT NULL))", name="scope"),
        sa.CheckConstraint("starts_on IS NULL OR ends_on IS NULL OR starts_on <= ends_on", name="window"),
    )
    op.create_index("ix_ats_home_delivery", "ats_home_content", ["status", "kind", "scope", "sort_order"])


def downgrade():
    op.drop_table("ats_home_content")
