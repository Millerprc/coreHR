# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Record new candidate-visible progress notifications; no fabricated historical notifications."""
from alembic import op
import sqlalchemy as sa

revision = "a71200000005"
down_revision = "a71200000004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ats_portal_messages",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("candidate_id", sa.Uuid, sa.ForeignKey("candidates.id"), nullable=False),
        sa.Column("application_id", sa.Uuid, sa.ForeignKey("job_applications.id"), nullable=False),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("body", sa.String(250), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)))
    op.create_index("ix_ats_messages_recipient_time", "ats_portal_messages", ["candidate_id","created_at","id"])


def downgrade():
    op.drop_table("ats_portal_messages")
