# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""EMP-IMPORT-20261130: nullable initialization fields; no data rewrite."""
from alembic import op
import sqlalchemy as sa

revision = "f3a000000007"
down_revision = "f3a000000006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("persons", sa.Column("nickname", sa.String(200), nullable=True))
    op.add_column("persons", sa.Column("first_work_date", sa.Date(), nullable=True))
    op.add_column("persons", sa.Column("notes", sa.String(1000), nullable=True))
    for field in ("level_id", "grade_id"):
        op.add_column("employment_assignments", sa.Column(field, sa.Uuid(), nullable=True))
        op.create_foreign_key(f"fk_employment_assignments_{field}_job_dimensions", "employment_assignments", "job_dimensions", [field], ["id"])
    op.create_check_constraint("level_grade_pair", "employment_assignments", "(level_id IS NULL) = (grade_id IS NULL)")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_employment_assignments_level_grade_pair"), "employment_assignments", type_="check")
    for field in ("grade_id", "level_id"):
        op.drop_constraint(f"fk_employment_assignments_{field}_job_dimensions", "employment_assignments", type_="foreignkey")
        op.drop_column("employment_assignments", field)
    for field in ("notes", "first_work_date", "nickname"):
        op.drop_column("persons", field)
