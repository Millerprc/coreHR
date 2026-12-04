# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""校招批次按基础资料引用，不为历史校招需求猜测届别。"""
from uuid import uuid4

from alembic import op
import sqlalchemy as sa

revision = "a71200000004"
down_revision = "a71200000003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("recruitment_requests", sa.Column("campus_batch_code", sa.String(50), nullable=True))
    db = op.get_bind()
    db.execute(sa.text("""INSERT INTO data_dictionaries (id,code,name,source,is_active)
        VALUES (:id,'CAMPUS_BATCH','校招批次','system',true) ON CONFLICT (code) DO NOTHING"""), {"id": uuid4()})
    db.execute(sa.text("""INSERT INTO data_dictionary_items (id,dictionary_id,code,name,sort_order,level,is_active)
        SELECT :id,id,'CAMPUS_2027','2027 届校园招聘',1,0,true FROM data_dictionaries WHERE code='CAMPUS_BATCH'
        ON CONFLICT (dictionary_id,code) DO NOTHING"""), {"id": uuid4()})


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM recruitment_requests WHERE campus_batch_code IS NOT NULL)")):
        raise RuntimeError("已有招聘需求关联校招批次，不能安全降级")
    op.drop_column("recruitment_requests", "campus_batch_code")
