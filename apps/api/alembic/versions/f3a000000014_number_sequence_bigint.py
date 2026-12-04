# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""BPMS-ACTIVATE-20261201: preserve the declared ten-digit workflow number space."""
from alembic import op
import sqlalchemy as sa

revision = "f3a000000014"
down_revision = "f3a000000013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for column in ("current_value", "max_value"):
        op.alter_column("number_sequences", column, existing_type=sa.Integer(), type_=sa.BigInteger(), existing_nullable=False)


def downgrade() -> None:
    # Lock the tiny sequence registry before checking so a concurrent allocation cannot
    # cross the 32-bit boundary between validation and conversion. Never truncate values.
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE number_sequences IN ACCESS EXCLUSIVE MODE"))
    out_of_range = connection.execute(sa.text("""
        SELECT EXISTS (
            SELECT 1 FROM number_sequences
            WHERE current_value NOT BETWEEN -2147483648 AND 2147483647
               OR max_value NOT BETWEEN -2147483648 AND 2147483647
        )
    """)).scalar_one()
    if out_of_range:
        raise RuntimeError("流水号已有超出 32 位范围的值或上限，禁止缩小字段容量")
    for column in ("current_value", "max_value"):
        op.alter_column("number_sequences", column, existing_type=sa.BigInteger(), type_=sa.Integer(), existing_nullable=False)
