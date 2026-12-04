# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY
from alembic import op

revision = "a71200000010"
down_revision = "a71200000009"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("recruitment_requests", sa.Column("work_location_codes", ARRAY(sa.String(100)), nullable=False, server_default="{}"))
    db = op.get_bind()
    db.execute(sa.text("""INSERT INTO data_dictionaries(id,code,name,source,is_active)
      VALUES (:id,'WORK_LOCATION','工作地','system',true) ON CONFLICT (code) DO NOTHING"""), {"id":uuid4()})
    for order, (code, name) in enumerate([("BEIJING","北京"),("SHANGHAI","上海"),("SHENZHEN","深圳"),("HANGZHOU","杭州"),("HONG_KONG","香港")], 1):
        db.execute(sa.text("""INSERT INTO data_dictionary_items(id,dictionary_id,code,name,sort_order,level,is_active)
          SELECT :id,id,:code,:name,:seq,0,true FROM data_dictionaries WHERE code='WORK_LOCATION'
          ON CONFLICT (dictionary_id,code) DO NOTHING"""),dict(id=uuid4(),code=code,name=name,seq=order))


def downgrade():
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM recruitment_requests WHERE cardinality(work_location_codes)>0)")):
        raise RuntimeError("招聘需求已有工作地，不能无损降级")
    op.drop_column("recruitment_requests","work_location_codes")
    # 字典可能已经由管理员维护，保留基础资料。

