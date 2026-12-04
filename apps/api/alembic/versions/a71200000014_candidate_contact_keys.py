# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

"""分别为候选人手机和邮箱建立唯一检索键，不认领、不合并存量档案。"""
import json

import sqlalchemy as sa
from alembic import op
from hris.core.config import get_settings
from hris.core.personnel_security import ProtectedValue, protector_from_settings
from hris.modules.workflow.ats_contact_v1 import contacts, digests

revision = "a71200000014"
down_revision = "a71200000013"
branch_labels = None
depends_on = None


def upgrade():
    db = op.get_bind()
    op.add_column("candidates", sa.Column("mobile_digest", sa.String(64)))
    op.add_column("candidates", sa.Column("email_digest", sa.String(64)))
    # 上线前只回填明确的联系方式。旧档案无联系方式允许留空；歧义回滚整次迁移。
    query = sa.text("""SELECT c.id,c.contact_payload,i.phone,p.key_version,p.nonce,p.ciphertext
        FROM candidates c LEFT JOIN ats_demo_identities i ON i.candidate_id=c.id
        LEFT JOIN ats_profile_parts p ON p.candidate_id=c.id AND p.kind='bound_email'""")
    for candidate_id, payload, phone, version, nonce, ciphertext in db.execute(query):
        bound_email = None
        if version:
            protected = ProtectedValue(version, nonce, ciphertext, "", "")
            bound_email = json.loads(protector_from_settings(get_settings()).reveal(
                protected, field_code="ats_profile_bound_email", record_id=candidate_id))
        try:
            values = contacts(payload or {}, phone, bound_email)
        except ValueError:
            raise RuntimeError(f"候选人 {candidate_id} 的联系方式无效或冲突；请核实后重新升级") from None
        if any(values.values()):
            keys = digests(values)
            db.execute(sa.text("UPDATE candidates SET mobile_digest=:mobile,email_digest=:email WHERE id=:id"),
                       {**keys, "id": candidate_id})
    for column in ("mobile_digest", "email_digest"):
        conflict = db.execute(sa.text(f"SELECT array_agg(id ORDER BY id) FROM candidates WHERE {column} IS NOT NULL GROUP BY {column} HAVING count(*)>1 LIMIT 1")).scalar()
        if conflict:
            raise RuntimeError(f"已有多个候选人使用同一联系方式，请人工核实 ID：{', '.join(map(str,conflict))}")
        op.create_unique_constraint("uq_candidates_" + column, "candidates", [column])


def downgrade():
    for column in ("mobile_digest", "email_digest"):
        op.drop_constraint("uq_candidates_" + column, "candidates", type_="unique")
        op.drop_column("candidates", column)
