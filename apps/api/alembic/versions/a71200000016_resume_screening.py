# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""隔离每次投递的内部简历评估；普通评估人角色不附带全局招聘权限。"""
from alembic import op
import sqlalchemy as sa

revision = "a71200000016"
down_revision = "a71200000015"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("ats_resume_screenings",
        sa.Column("application_id", sa.Uuid(), sa.ForeignKey("job_applications.id"), primary_key=True),
        sa.Column("person_id", sa.Uuid(), sa.ForeignKey("persons.id"), primary_key=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("fields", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()))
    op.execute("""INSERT INTO roles (id, code, name, description, is_system, is_active)
        VALUES ('88298f33-9bc0-4c91-b15d-a71200000016','RESUME_REVIEWER','简历评估人',
        '仅办理招聘需求分配给本人的简历筛选',true,true) ON CONFLICT (code) DO NOTHING""")


def downgrade():
    # 有实际用户绑定的角色保留，避免回滚静默删除已有授权。
    op.execute("""DELETE FROM roles r WHERE r.id='88298f33-9bc0-4c91-b15d-a71200000016'
        AND NOT EXISTS (SELECT 1 FROM user_roles u WHERE u.role_id=r.id)
        AND NOT EXISTS (SELECT 1 FROM role_permissions p WHERE p.role_id=r.id)""")
    op.drop_table("ats_resume_screenings")
