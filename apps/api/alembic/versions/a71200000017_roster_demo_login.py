# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""本机演示员工使用手机号登录，首次改密。默认不创建任何账号。"""
from alembic import op
import sqlalchemy as sa

revision = "a71200000017"
down_revision = "a71200000016"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("user_accounts", sa.Column("demo_phone_digest", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_user_accounts_demo_phone_digest", "user_accounts", ["demo_phone_digest"])
    op.add_column("user_accounts", sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    # 不能把演示账号退化成可用初始密码访问业务的普通账号。
    op.execute("UPDATE user_accounts SET status='inactive' WHERE demo_phone_digest IS NOT NULL")
    op.drop_column("user_accounts", "must_change_password")
    op.drop_constraint("uq_user_accounts_demo_phone_digest", "user_accounts", type_="unique")
    op.drop_column("user_accounts", "demo_phone_digest")
