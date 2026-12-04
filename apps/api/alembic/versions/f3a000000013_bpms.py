# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-20261201: versioned forms and immutable submission references."""
from alembic import op
import sqlalchemy as sa

revision = "f3a000000013"
down_revision = "f3a000000012"
branch_labels = None
depends_on = None


def timestamps():
    return [sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())]


def upgrade():
    op.create_table("bpms_versions", sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("code", sa.String(80), nullable=False), sa.Column("version", sa.Integer(), nullable=False), sa.Column("revision", sa.Integer(), nullable=False), sa.Column("status", sa.String(20), nullable=False), sa.Column("definition", sa.JSON(), nullable=False), sa.Column("runtime_definition_id", sa.Uuid()), sa.Column("created_by", sa.Uuid(), nullable=False), *timestamps(), sa.UniqueConstraint("code", "version"))
    op.create_table("bpms_submissions", sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("version_id", sa.Uuid(), sa.ForeignKey("bpms_versions.id"), nullable=False), sa.Column("created_by", sa.Uuid(), nullable=False), sa.Column("idempotency_key", sa.Uuid(), nullable=False), sa.Column("checksum", sa.String(64), nullable=False), sa.Column("values", sa.JSON(), nullable=False), sa.Column("submitted_values", sa.JSON(), nullable=False), sa.Column("runtime_instance_id", sa.Uuid()), *timestamps(), sa.UniqueConstraint("created_by", "idempotency_key"))
    op.add_column("bpms_submissions", sa.Column("decision_checksums", sa.JSON(), nullable=False))


def downgrade():
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE bpms_versions, bpms_submissions IN ACCESS EXCLUSIVE MODE"))
    for name in ("bpms_submissions", "bpms_versions"):
        if connection.execute(sa.text(f"SELECT EXISTS(SELECT 1 FROM {name})")).scalar_one():
            raise RuntimeError("BPMS 已有数据，禁止直接删除，请先完成备份迁移")
    for name in ("bpms_submissions", "bpms_versions"):
        op.drop_table(name)
