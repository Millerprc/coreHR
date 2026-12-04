# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS approved requisitions coexist with legacy planning records."""
from alembic import op
import sqlalchemy as sa

revision = "a71200000002"
down_revision = "a71200000001"
branch_labels = None
depends_on = None

columns = {
    "recruitment_type_code": sa.String(100),
    "position_title": sa.String(200),
    "valid_from": sa.Date(),
    "valid_to": sa.Date(),
    "jd": sa.Text(),
    "salary_min": sa.Numeric(14, 2),
    "salary_max": sa.Numeric(14, 2),
    "currency": sa.String(3),
    "salary_period": sa.String(10),
    "published_at": sa.DateTime(timezone=True),
    "bpms_submission_id": sa.Uuid(),
}


def upgrade():
    for name, kind in columns.items():
        op.add_column("recruitment_requests", sa.Column(name, kind, nullable=True))
    op.create_foreign_key("fk_ats_request_submission", "recruitment_requests", "bpms_submissions", ["bpms_submission_id"], ["id"])
    op.create_unique_constraint("uq_ats_request_submission", "recruitment_requests", ["bpms_submission_id"])


def downgrade():
    op.drop_constraint("uq_ats_request_submission", "recruitment_requests", type_="unique")
    op.drop_constraint("fk_ats_request_submission", "recruitment_requests", type_="foreignkey")
    for name in reversed(columns):
        op.drop_column("recruitment_requests", name)
