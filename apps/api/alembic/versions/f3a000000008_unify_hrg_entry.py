# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ORG-HRG-UNIFIED-20261201: keep HRG exclusively in department relationships."""
from alembic import op
import sqlalchemy as sa

revision = "f3a000000008"
down_revision = "f3a000000007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Fail before any schema/data change: legacy records require an explicit,
    # reviewed conversion preserving periods and scopes, never automatic deletion.
    bind = op.get_bind()
    bind.execute(sa.text("LOCK TABLE person_bp_memberships IN ACCESS EXCLUSIVE MODE"))
    if bind.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM person_bp_memberships WHERE bp_type IN ('HRBP', 'HRG'))"
    )).scalar_one():
        raise RuntimeError("存在旧HRBP/HRG身份记录，请先人工确认迁移到部门HRG关系，再升级；原数据未删除")
    op.drop_constraint(op.f("ck_person_bp_memberships_bp_type_allowed"), "person_bp_memberships", type_="check")
    op.create_check_constraint("bp_type_allowed", "person_bp_memberships", "bp_type IN ('EBP', 'TBP', 'FBP')")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_person_bp_memberships_bp_type_allowed"), "person_bp_memberships", type_="check")
    op.create_check_constraint("bp_type_allowed", "person_bp_memberships", "bp_type IN ('HRBP', 'EBP', 'TBP', 'FBP')")
