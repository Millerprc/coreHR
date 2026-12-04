# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""PEOPLE-FAMILY-20261201: optional encrypted details on existing family members."""
from alembic import op
import sqlalchemy as sa

revision = "f3a000000011"
down_revision = "f3a000000010"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("family_members", sa.Column("is_emergency_contact", sa.Boolean(), nullable=False, server_default=sa.false()))
    for field in ("phone", "occupation", "notes"):
        op.add_column("family_members", sa.Column(f"{field}_key_version", sa.String(50)))
        op.add_column("family_members", sa.Column(f"{field}_nonce", sa.LargeBinary()))
        op.add_column("family_members", sa.Column(f"{field}_ciphertext", sa.LargeBinary()))
        op.add_column("family_members", sa.Column(f"masked_{field}", sa.String(300)))


def downgrade():
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE family_members IN ACCESS EXCLUSIVE MODE"))
    if connection.execute(sa.text("SELECT EXISTS (SELECT 1 FROM family_members WHERE is_emergency_contact OR phone_ciphertext IS NOT NULL OR occupation_ciphertext IS NOT NULL OR notes_ciphertext IS NOT NULL)")).scalar_one():
        raise RuntimeError("家庭成员扩展字段已有数据，禁止直接降级删除，请先确认备份迁移方案")
    for field in ("phone", "occupation", "notes"):
        for name in (f"masked_{field}", f"{field}_ciphertext", f"{field}_nonce", f"{field}_key_version"):
            op.drop_column("family_members", name)
    op.drop_column("family_members", "is_emergency_contact")
