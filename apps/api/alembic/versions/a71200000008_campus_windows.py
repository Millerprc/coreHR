# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""Attach a recruitment window to campus dictionary identities, preserving existing references."""
import sqlalchemy as sa
from alembic import op

revision = "a71200000008"
down_revision = "a71200000007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ats_campus_windows",
        sa.Column("item_id", sa.Uuid, sa.ForeignKey("data_dictionary_items.id"), primary_key=True),
        sa.Column("valid_from", sa.Date, nullable=False),
        sa.Column("valid_to", sa.Date, nullable=False),
        sa.Column("season", sa.String(12), nullable=False),
        sa.CheckConstraint("valid_from <= valid_to", name="ck_ats_campus_dates"),
        sa.CheckConstraint("season IN ('spring','autumn','demo')", name="ck_ats_campus_season"))
    # Only the shipped demo has a known cohort; never infer seasons/dates for user-created codes.
    op.execute("""INSERT INTO ats_campus_windows(item_id, valid_from, valid_to, season)
        SELECT i.id, DATE '2026-09-01', DATE '2027-06-30', 'demo'
        FROM data_dictionary_items i JOIN data_dictionaries d ON d.id=i.dictionary_id
        WHERE d.code='CAMPUS_BATCH' AND i.code='CAMPUS_2027'""")


def downgrade():
    op.drop_table("ats_campus_windows")
