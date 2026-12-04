# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""Independent candidate password credentials; existing OTP-only accounts stay unchanged."""
import sqlalchemy as sa
from alembic import op
revision = "a71200000012"
down_revision = "a71200000011"
branch_labels = depends_on = None


def upgrade():
    op.create_table("ats_portal_security",
        sa.Column("candidate_id",sa.Uuid(),sa.ForeignKey("candidates.id"),primary_key=True),
        sa.Column("password_hash",sa.String(256)),sa.Column("failures",sa.Integer(),nullable=False),
        sa.Column("locked_until",sa.DateTime(timezone=True)))


def downgrade():
    op.drop_table("ats_portal_security")
