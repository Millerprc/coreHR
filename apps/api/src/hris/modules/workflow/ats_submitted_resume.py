# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import base64
import json
from pathlib import PurePosixPath
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Response
from sqlalchemy import select

from hris.core.config import get_settings
from hris.core.personnel_security import ProtectedValue, SensitiveDataError, protector_from_settings
from hris.modules.workforce.person_attachment_service import TYPES
from hris.modules.workflow.ats_portal import reject
from hris.modules.workflow.ats_portal_models import ProfilePart
from hris.modules.workflow.ats_profile import HEADERS, reveal, unpack_resume, read_resume_v2
from hris.modules.workflow.ats_resume_schema import ResumeV2
from hris.modules.workflow.ats_resume_files import manifest
from hris.modules.workflow.extended_api import DbSession, AdminUser
from hris.modules.workflow.models import SubmittedResume, JobApplication

router = APIRouter(prefix="/api/v1/lifecycle/applications",tags=["应聘投递材料"])
FIELD = "ats_submitted_resume"


async def options(db, candidate_id):
    items = [{"id":i["id"], "name":i["name"]} for i in await manifest(db,candidate_id)]
    online = await db.scalar(select(ProfilePart.kind).where(ProfilePart.candidate_id == candidate_id,
                                                             ProfilePart.kind == "resume"))
    if online:
        items.append({"id":"online", "name":"在线简历"})
    return [dict(item, is_default=i == 0) for i,item in enumerate(items)]


def select_choice(items, requested):
    if not items:
        reject("请先填写在线简历或上传简历附件，再投递职位")
    chosen = requested or items[0]["id"]
    if not any(i["id"] == chosen for i in items):
        reject("所选简历不存在或已移除，请重新选择")
    return chosen


async def attach_selected(db, candidate_id, applications, choices):
    # 只复制该候选人实际投出的版本；文件、文件名、版本标识、在线内容一起加密。
    items = await options(db,candidate_id)
    snapshots = {}
    for application in applications:
        if application.candidate_id != candidate_id:
            reject("应聘人与简历归属不一致")
        choice = select_choice(items, choices.get(application.recruitment_request_id))
        if choice not in snapshots:
            original = await db.get(ProfilePart,(candidate_id,"resume" if choice=="online" else choice))
            if original is None:
                reject("所选简历已失效，请重新选择")
            if choice == "online":
                resume = unpack_resume(original)
                if isinstance(resume,ResumeV2):
                    resume = await read_resume_v2(db,candidate_id)
                contents = {"name":"在线简历.txt", "online":resume.model_dump(mode="json",exclude_none=True)}
            else:
                contents = {"name":next(i["name"] for i in items if i["id"]==choice), "file":reveal(original)}
            snapshot_id = uuid4()
            try:
                encrypted = protector_from_settings(get_settings()).protect(
                    json.dumps({"source_id":choice, **contents},ensure_ascii=False),
                    field_code=FIELD,record_id=snapshot_id,normalizer=lambda s:s,masker=lambda s:"")
            except SensitiveDataError:
                reject("投递材料暂不可保存，请重试",503)
            db.add(SubmittedResume(id=snapshot_id,key_version=encrypted.key_version,nonce=encrypted.nonce,ciphertext=encrypted.ciphertext))
            await db.flush()
            snapshots[choice] = snapshot_id
        application.resume_snapshot_id = snapshots[choice]


def online_text(data):
    names = {"basic":"基本信息","legal_name":"姓名","display_name":"显示姓名","former_name":"曾用名","gender_code":"性别",
             "birth_date":"出生日期","first_work_date":"首次工作日期","nickname":"昵称","notes":"备注","nationality_code":"国籍",
             "country_code":"国家/地区","ethnicity_code":"民族","marital_status_code":"婚姻状况","political_status_code":"政治面貌",
             "contacts":"联系方式","contact_type":"类型","contact_value":"联系方式","is_primary":"主要联系方式",
             "work_experiences":"工作经历","employer_name":"公司","job_title":"职务","job_description":"职务描述",
             "work_start_date":"开始日期","work_end_date":"结束日期","project_experiences":"项目经历","project_name":"项目",
             "project_responsibilities":"项目职责","project_start_date":"开始日期","project_end_date":"结束日期",
             "education_records":"教育经历","institution_name":"学校","education_level_code":"学历","major_name":"专业",
             "education_description":"学校经历","study_start_date":"开始日期","study_end_date":"结束日期",
             "family_members":"家庭成员","relationship_code":"关系","name":"姓名","phone":"电话","occupation":"职业",
             "is_emergency_contact":"紧急联系人","target":"求职意向","education":"教育情况","experience":"工作经历","skills":"技能"}
    def lines(row):
        for key,value in row.items():
            if key=="schema_version" or value in ("",None,[]):
                continue
            label=names.get(key,key)
            if isinstance(value,dict):
                yield f"\n【{label}】"
                yield from lines(value)
            elif isinstance(value,list):
                for i,item in enumerate(value,1):
                    yield f"\n【{label} {i}】"
                    yield from lines(item)
            else:
                rendered=("是" if value else "否") if isinstance(value,bool) else value
                yield f"{label}：{rendered}"
    return "\n".join(["在线简历（投递时版本）",*lines(data)]).encode("utf-8-sig")


@router.get("/{application_id}/submitted-resume")
async def download(application_id:UUID, db:DbSession, user:AdminUser):
    # 只接受应聘编号；不允许传入其它候选人或可变附件的标识。
    row = await db.scalar(select(SubmittedResume).join(JobApplication,JobApplication.resume_snapshot_id==SubmittedResume.id)
                          .where(JobApplication.id==application_id))
    if row is None:
        reject("该应聘没有投递附件",404)
    return snapshot_download(read_snapshot(row))


def read_snapshot(row):
    try:
        contents = protector_from_settings(get_settings()).reveal(ProtectedValue(row.key_version,row.nonce,row.ciphertext,"",""),
                                                                field_code=FIELD,record_id=row.id)
    except SensitiveDataError:
        reject("投递材料暂不可读取",503)
    return json.loads(contents)


def snapshot_download(data):
    filename=data["name"]
    online="online" in data
    return Response(online_text(data["online"]) if online else base64.b64decode(data["file"]),
                    media_type="text/plain; charset=utf-8" if online else TYPES[PurePosixPath(filename).suffix.lower()],
                    headers={**HEADERS,"Content-Disposition":"attachment; filename*=UTF-8''"+quote(filename,safe="")})

