# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""WFC-POSITION-R20261118: additive position architecture; preserve legacy data."""
from alembic import op
import sqlalchemy as sa

revision = "f3a000000005"
down_revision = "f2r000000001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("job_catalog_versions", sa.Column("duty_dimension_id", sa.Uuid(), nullable=True))
    op.add_column("job_catalog_versions", sa.Column("subclass_dimension_id", sa.Uuid(), nullable=True))
    op.add_column("job_catalog_versions", sa.Column("grade_ranges", sa.JSON(), nullable=False, server_default="[]"))
    op.create_foreign_key("fk_job_version_duty", "job_catalog_versions", "job_dimensions", ["duty_dimension_id"], ["id"])
    op.create_foreign_key("fk_job_version_subclass", "job_catalog_versions", "job_dimensions", ["subclass_dimension_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("fk_job_version_subclass", "job_catalog_versions", type_="foreignkey")
    op.drop_constraint("fk_job_version_duty", "job_catalog_versions", type_="foreignkey")
    op.drop_column("job_catalog_versions", "grade_ranges")
    op.drop_column("job_catalog_versions", "subclass_dimension_id")
    op.drop_column("job_catalog_versions", "duty_dimension_id")
