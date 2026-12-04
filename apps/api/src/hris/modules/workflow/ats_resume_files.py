# Copyright (c) 2026 coreHR 项目贡献者
# 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
"""本人附件和清单沿用加密档案存储。原单份 PDF 无需搬迁，也能作为默认简历。"""
import base64
from datetime import UTC, datetime
import json
from pathlib import PurePosixPath
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from hris.core.licensing.guard import ensure_write_allowed
from hris.modules.workforce.person_attachment_service import MAX_ATTACHMENT_BYTES, TYPES, validate_content, validate_metadata
from hris.modules.workflow.ats_portal import DB, Me, demo_only, reject
from hris.modules.workflow.ats_portal_models import ProfilePart
from hris.modules.workflow.ats_profile import HEADERS, reveal, save
from hris.modules.workflow.models import Candidate

router=APIRouter(prefix="/api/v1/ats/portal/resume-files",dependencies=[Depends(demo_only)])


async def manifest(db,me,*,write=False):
    if write:
        await ensure_write_allowed("lifecycle",session=db)
        await db.get(Candidate,me,with_for_update=True)
    part=await db.get(ProfilePart,(me,"file_index"))
    items=json.loads(reveal(part)) if part else []
    legacy=await db.scalar(select(ProfilePart.kind).where(ProfilePart.candidate_id==me,ProfilePart.kind=="file"))
    if legacy and not any(i["id"]=="file" for i in items):
        items.append({"id":"file","name":"我的简历.pdf","updated_at":None})
    if not legacy:
        items=[i for i in items if i["id"]!="file"]
    return items


def find(items,file_id):
    for item in items:
        if item["id"]==file_id:
            return item
    reject("简历附件不存在",404)


async def persist(db,me,items):
    await save(db,me,"file_index",json.dumps(items,ensure_ascii=False))


@router.get("")
async def files(db:DB,me:Me):
    items=await manifest(db,me)
    return {"items":[dict(i,is_default=n==0) for n,i in enumerate(items)]}


@router.post("",status_code=201)
async def upload(request:Request,db:DB,me:Me,name:str=Query(min_length=1,max_length=150)):
    return await store_upload(request, db, me, name, source="candidate")


async def store_upload(request, db, me, name, *, source):
    # 来源只由鉴权后的路由指定；HR 代收与本人上传复用相同的文件校验、加密和版本编号。
    ext=PurePosixPath(name).suffix.lower()
    if ext not in (".pdf",".docx"):
        reject("请选择 PDF 或 Word（.docx）文件",422)
    validate_metadata(name,request.headers.get("content-type","").split(";")[0])
    buf=bytearray()
    async for chunk in request.stream():
        if len(buf)+len(chunk)>MAX_ATTACHMENT_BYTES:
            reject("每份简历不能超过 10 MiB",413)
        buf.extend(chunk)
    await run_in_threadpool(validate_content,bytes(buf),ext)
    return await store_validated(db, me, name, buf, source)


async def store_validated(db, me, name, buf, source):
    items=await manifest(db,me,write=True)
    if len(items)>=10:
        reject("最多保留 10 份简历，请先移除不用的附件",409)
    key="cv"+uuid4().hex[:10]
    while await db.get(ProfilePart,(me,key)) is not None:
        key="cv"+uuid4().hex[:10]
    item={"id":key,"name":name,"updated_at":datetime.now(UTC).isoformat(),"size":len(buf),"source":source}
    replace_default=bool(items and source=="legacy_pdf" and (items[0]["id"]=="file" or items[0].get("source")=="legacy_pdf"))
    if source=="legacy_pdf":
        # 旧版单份 PDF 入口只是一条当前指针，替换时保留旧版本的独立 ID。
        for old in items:
            if old.get("source")=="legacy_pdf":
                old["source"]="candidate"
    await save(db,me,key,base64.b64encode(buf).decode("ascii"))
    await persist(db,me,[item,*items] if replace_default else [*items,item])
    return dict(item,is_default=not items or replace_default)


class Rename(BaseModel):
    name:str=Field(min_length=1,max_length=150)


@router.put("/{file_id}")
async def rename(file_id:str,data:Rename,db:DB,me:Me):
    items=await manifest(db,me,write=True)
    item=find(items,file_id)
    ext=PurePosixPath(item["name"]).suffix.lower()
    validate_metadata(data.name,TYPES[ext])
    item.update(name=data.name,updated_at=datetime.now(UTC).isoformat())
    await persist(db,me,items)
    return item


@router.post("/{file_id}/default",status_code=204)
async def make_default(file_id:str,db:DB,me:Me):
    items=await manifest(db,me,write=True)
    item=find(items,file_id)
    await persist(db,me,[item,*[i for i in items if i["id"]!=file_id]])


@router.get("/{file_id}")
async def download(file_id:str,db:DB,me:Me):
    item=find(await manifest(db,me),file_id)
    part=await db.get(ProfilePart,(me,file_id))
    if not part:
        reject("简历附件不存在",404)
    return Response(base64.b64decode(reveal(part)),media_type=TYPES[PurePosixPath(item["name"]).suffix.lower()],
        headers={**HEADERS,"Content-Disposition":"attachment; filename*=UTF-8''"+quote(item["name"],safe="")})


@router.delete("/{file_id}",status_code=204)
async def remove(file_id:str,db:DB,me:Me):
    items=await manifest(db,me,write=True)
    find(items,file_id)
    part=await db.get(ProfilePart,(me,file_id))
    if part:
        await db.delete(part)
    await persist(db,me,[i for i in items if i["id"]!=file_id])
