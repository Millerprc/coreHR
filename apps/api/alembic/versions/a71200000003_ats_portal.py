# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Isolated candidate portal demo identities and idempotent batch receipts."""
from alembic import op
import sqlalchemy as sa

revision = "a71200000003"
down_revision = "a71200000002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ats_demo_identities",
        sa.Column("phone", sa.String(11), primary_key=True),
        sa.Column("candidate_id", sa.Uuid, sa.ForeignKey("candidates.id"), nullable=False, unique=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("ats_portal_receipts",
        sa.Column("candidate_id", sa.Uuid, sa.ForeignKey("candidates.id"), primary_key=True),
        sa.Column("key", sa.Uuid, primary_key=True),
        sa.Column("checksum", sa.String(64), nullable=False),
        sa.Column("items", sa.JSON, nullable=False))
    op.add_column("job_applications", sa.Column("referrer_person_id", sa.Uuid, nullable=True))
    op.create_foreign_key("fk_ats_referrer", "job_applications", "persons", ["referrer_person_id"], ["id"])


def downgrade():
    op.drop_constraint("fk_ats_referrer", "job_applications", type_="foreignkey")
    op.drop_column("job_applications", "referrer_person_id")
    op.drop_table("ats_portal_receipts")
    op.drop_table("ats_demo_identities")
