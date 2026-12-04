# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""ATS 第一期：共享招聘字典、保留每次成功投递的记录。"""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "a71200000001"
down_revision = "f3a000000014"
branch_labels = None
depends_on = None


def upgrade():
    db = op.get_bind()
    for code, title, items in (
        ("RECRUITMENT_TYPE", "招聘类型", [("CAMPUS", "校招"), ("SOCIAL", "社招"), ("REFERRAL", "内推"), ("INTERNAL", "内转")]),
        ("RECRUITMENT_SOURCE", "数据来源", [("PLATFORM", "网聘平台"), ("WEBSITE", "官网投递"), ("WECHAT", "公众号"), ("EMAIL", "邮箱")]),
        ("RECRUITMENT_STAGE", "应聘阶段", [("APPLIED", "已投递"), ("SCREENING", "简历评估中"), ("INTERVIEW", "安排面试"), ("OFFER", "Offer 环节"), ("PENDING_START", "待入职")]),
    ):
        db.execute(sa.text("""INSERT INTO data_dictionaries (id,code,name,source,is_active)
            VALUES (:id,:code,:name,'system',true) ON CONFLICT (code) DO NOTHING"""),
            dict(id=uuid4(), code=code, name=title))
        for order, (key, name) in enumerate(items, 1):
            db.execute(sa.text("""INSERT INTO data_dictionary_items
                (id,dictionary_id,code,name,sort_order,level,is_active)
                SELECT :id,id,:key,:name,:sort,0,true FROM data_dictionaries WHERE code=:code
                ON CONFLICT (dictionary_id,code) DO NOTHING"""),
                dict(id=uuid4(), code=code, key=key, name=name, sort=order))
    op.add_column("job_applications", sa.Column("attempt_no", sa.Integer(), nullable=False, server_default="1"))
    op.drop_constraint("uq_job_applications_candidate_id", "job_applications", type_="unique")
    op.create_unique_constraint("uq_application_attempt", "job_applications",
                                ["candidate_id", "recruitment_request_id", "attempt_no"])


def downgrade():
    # 有重投历史时不能还原旧唯一键；保留已维护的字典，不删除用户数据。
    if op.get_bind().execute(sa.text("SELECT EXISTS (SELECT 1 FROM job_applications WHERE attempt_no > 1)")).scalar():
        raise RuntimeError("已有重投历史，不能安全降级")
    op.drop_constraint("uq_application_attempt", "job_applications", type_="unique")
    op.create_unique_constraint("uq_job_applications_candidate_id", "job_applications", ["candidate_id", "recruitment_request_id"])
    op.drop_column("job_applications", "attempt_no")
