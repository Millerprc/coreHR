# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""员工任职的工作地时间线，既有任职保持未填写。"""
from alembic import op
import sqlalchemy as sa

revision = "a71200000011"
down_revision = "a71200000010"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("assignment_work_locations",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("assignment_id", sa.Uuid, sa.ForeignKey("employment_assignments.id")),
        sa.Column("concurrent_id", sa.Uuid, sa.ForeignKey("organization_person_relations.id")),
        sa.Column("effective_from", sa.Date, nullable=False),
        sa.Column("work_location_code", sa.String(100)),
        sa.CheckConstraint("(assignment_id IS NULL) <> (concurrent_id IS NULL)", name="one_relation"),
        sa.UniqueConstraint("assignment_id", "effective_from"),
        sa.UniqueConstraint("concurrent_id", "effective_from"))


def downgrade():
    op.drop_table("assignment_work_locations")
