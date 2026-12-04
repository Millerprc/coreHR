# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-AVATAR-20261201: one encrypted current employee photo."""
from alembic import op
import sqlalchemy as sa
revision = "f3a000000012"
down_revision = "f3a000000011"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("person_avatars",
        sa.Column("person_id", sa.Uuid(), sa.ForeignKey("persons.id"), primary_key=True),
        sa.Column("version", sa.Uuid(), nullable=False), sa.Column("key_version", sa.String(50), nullable=False),
        sa.Column("nonce", sa.LargeBinary(), nullable=False), sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))


def downgrade():
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE person_avatars IN ACCESS EXCLUSIVE MODE"))
    if connection.execute(sa.text("SELECT EXISTS (SELECT 1 FROM person_avatars)")).scalar_one():
        raise RuntimeError("员工头像已有数据，禁止直接降级删除，请先确认备份迁移方案")
    op.drop_table("person_avatars")
