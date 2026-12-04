# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-RESUME-20261201: additive encrypted resume fields and project records."""
from alembic import op
import sqlalchemy as sa

revision = "f3a000000009"
down_revision = "f3a000000008"
branch_labels = None
depends_on = None


def protected_columns(prefix, nullable):
    return [sa.Column(f"{prefix}_key_version", sa.String(50), nullable=nullable),
        sa.Column(f"{prefix}_nonce", sa.LargeBinary(), nullable=nullable),
        sa.Column(f"{prefix}_ciphertext", sa.LargeBinary(), nullable=nullable),
        sa.Column(f"masked_{prefix}", sa.String(300), nullable=nullable)]


def upgrade():
    for table, field in (("education_records", "education_description"), ("work_experiences", "job_description")):
        for column in protected_columns(field, True):
            op.add_column(table, column)
    op.create_table("project_experiences",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("person_id", sa.Uuid(), sa.ForeignKey("persons.id"), nullable=False),
        sa.Column("project_start_date", sa.Date(), nullable=False), sa.Column("project_end_date", sa.Date()),
        sa.Column("effective_from", sa.Date(), nullable=False), sa.Column("effective_to", sa.Date()),
        *protected_columns("project_name", False), *protected_columns("project_responsibilities", False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("project_end_date IS NULL OR project_end_date >= project_start_date", name="project_period_order"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="effective_period_order"))
    op.create_index("ix_project_experiences_person_id", "project_experiences", ["person_id"])


def downgrade():
    # Prevent an accidental rollback from destroying newly entered encrypted history.
    op.get_bind().execute(sa.text("LOCK TABLE project_experiences, education_records, work_experiences IN ACCESS EXCLUSIVE MODE"))
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM project_experiences)")).scalar_one():
        raise RuntimeError("项目经历已有数据，禁止直接降级删除，请先确认备份迁移方案")
    for table, field in (("education_records", "education_description"), ("work_experiences", "job_description")):
        if op.get_bind().execute(sa.text(f"SELECT EXISTS (SELECT 1 FROM {table} WHERE {field}_ciphertext IS NOT NULL)")).scalar_one():
            raise RuntimeError("履历描述已有数据，禁止直接降级删除，请先确认备份迁移方案")
    op.drop_table("project_experiences")
    for table, field in (("education_records", "education_description"), ("work_experiences", "job_description")):
        for column in protected_columns(field, True):
            op.drop_column(table, column.name)
