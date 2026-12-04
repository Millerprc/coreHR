# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import sqlalchemy as sa
from alembic import op

revision = "a71200000013"
down_revision = "a71200000012"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ats_submitted_resumes",sa.Column("id",sa.Uuid,primary_key=True),
        sa.Column("key_version",sa.String(80),nullable=False),sa.Column("nonce",sa.LargeBinary,nullable=False),
        sa.Column("ciphertext",sa.LargeBinary,nullable=False))
    op.add_column("job_applications",sa.Column("resume_snapshot_id",sa.Uuid,sa.ForeignKey("ats_submitted_resumes.id")))


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM ats_submitted_resumes)")):
        raise RuntimeError("已存在投递附件；不可无损降级")
    op.drop_column("job_applications","resume_snapshot_id")
    op.drop_table("ats_submitted_resumes")

