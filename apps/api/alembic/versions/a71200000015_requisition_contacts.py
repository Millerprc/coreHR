# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""招聘需求内部上级领导和 HRG；不推断历史招聘联系人。"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a71200000015"
down_revision = "a71200000014"
branch_labels = None
depends_on = None


def upgrade():
    for column in ("leader_person_ids", "hrg_person_ids"):
        op.add_column("recruitment_requests", sa.Column(
            column, postgresql.ARRAY(sa.Uuid()), nullable=False, server_default="{}"))
        op.create_check_constraint(op.f(f"ck_recruitment_requests_{column}_limit"),
                                   "recruitment_requests", f"cardinality({column}) <= 3")


def downgrade():
    for column in ("leader_person_ids", "hrg_person_ids"):
        op.drop_column("recruitment_requests", column)
