# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""ORG-SORT/HRG-20261119: shared sibling order and independent effective-dated HRG."""
from alembic import op
import sqlalchemy as sa

revision = "f3a000000006"
down_revision = "f3a000000005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("organizations", sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"))
    op.create_table("organization_hrgs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("person_id", sa.Uuid(), sa.ForeignKey("persons.id"), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("organization_id", "person_id", "effective_from", "version"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="effective_period_order"),
    )
    op.create_index("ix_organization_hrgs_organization_id", "organization_hrgs", ["organization_id"])
    op.create_index("ix_organization_hrgs_person_id", "organization_hrgs", ["person_id"])


def downgrade() -> None:
    op.drop_table("organization_hrgs")
    op.drop_column("organizations", "sort_order")
