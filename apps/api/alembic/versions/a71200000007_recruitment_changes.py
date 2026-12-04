# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Separate live recruitment requests from changes awaiting approval."""
import sqlalchemy as sa
from alembic import op

revision = "a71200000007"
down_revision = "a71200000006"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("recruitment_requests", sa.Column("revision", sa.Integer, nullable=False, server_default="1"))
    op.add_column("recruitment_requests", sa.Column("pending_change_submission_id", sa.Uuid,
                  sa.ForeignKey("bpms_submissions.id"), nullable=True))
    op.create_unique_constraint("uq_ats_pending_change", "recruitment_requests", ["pending_change_submission_id"])
    op.create_table("ats_recruitment_changes",
        sa.Column("submission_id", sa.Uuid, sa.ForeignKey("bpms_submissions.id"), primary_key=True),
        sa.Column("request_id", sa.Uuid, sa.ForeignKey("recruitment_requests.id"), nullable=False, index=True),
        sa.Column("base_revision", sa.Integer, nullable=False),
        sa.Column("reason", sa.Text, nullable=False),
        sa.Column("proposed", sa.JSON, nullable=False))


def downgrade():
    op.drop_table("ats_recruitment_changes")
    op.drop_column("recruitment_requests", "pending_change_submission_id")
    op.drop_column("recruitment_requests", "revision")
