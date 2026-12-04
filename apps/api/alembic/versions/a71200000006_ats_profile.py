# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Private files and structured resumes for the candidate portal."""
import sqlalchemy as sa
from alembic import op

revision = "a71200000006"
down_revision = "a71200000005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ats_profile_parts",
        sa.Column("candidate_id", sa.Uuid, sa.ForeignKey("candidates.id"), primary_key=True),
        sa.Column("kind", sa.String(12), primary_key=True),
        sa.Column("key_version", sa.String(80), nullable=False),
        sa.Column("nonce", sa.LargeBinary, nullable=False),
        sa.Column("ciphertext", sa.LargeBinary, nullable=False))


def downgrade():
    op.drop_table("ats_profile_parts")
