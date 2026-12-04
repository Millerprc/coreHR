// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Avatar, Button, Drawer, Form, Modal, Popconfirm, Space, Spin } from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import "./profile.css"
import { blankResume, ResumeFields, type Legacy, type Resume } from "./ResumeFields"
import { ResumePreview } from "./ResumePreview"
import { CandidateResumeFiles } from "./CandidateResumeFiles"

type Props={token:string;onExpired:()=>void;onApplications:()=>void;desktop?:boolean}
type Profile={display_name:string;phone:string;resume:Resume|null;legacy_resume?:Legacy|null;has_avatar:boolean;has_file:boolean}
const root="/api/v1/ats/portal/profile"
const describe=(error:unknown)=>error instanceof Error?error.message:"档案操作失败，请重试。"

// 「我的」仅使用候选人会话；切换账号时卸载表单和受保护的头像预览。
export function CandidateProfile(props:Props){return <Profile key={props.token} {...props}/>}
function Profile({token,onExpired,onApplications,desktop=false}:Props){
  const [profile,setProfile]=useState<Profile>(),[photo,setPhoto]=useState(""),[panel,setPanel]=useState<"avatar"|"resume"|null>(null)
  const [error,setError]=useState(""),[busy,setBusy]=useState(false),[rev,setRev]=useState(0)
  const [form]=Form.useForm<Resume>()
  const [editing,setEditing]=useState(false)
  const photoInput=useRef<HTMLInputElement>(null)
  const req=useCallback(async(path:string,method="GET",body?:BodyInit,mime?:string,signal?:AbortSignal)=>{
    const r=await fetch(root+path,{method,body,signal,cache:"no-store",credentials:"omit",headers:{Authorization:"Bearer "+token,...(mime?{"Content-Type":mime}:{})}})
    if(r.status===401){onExpired();throw Error("登录已失效")}
    if(!r.ok){const d=await r.json().catch(()=>null);throw Error(typeof d?.message==="string"?d.message:"档案操作失败，请检查输入或稍后重试。")}
    return r
  },[token,onExpired])
  useEffect(()=>{
    const controller=new AbortController()
    let url=""
    setError("")
    void (async()=>{
      const data:Profile=await (await req("","GET",undefined,undefined,controller.signal)).json()
      if(controller.signal.aborted)return
      setProfile(data)
      if(data.has_avatar){
        const blob=await (await req("/avatar","GET",undefined,undefined,controller.signal)).blob()
        if(controller.signal.aborted)return
        url=URL.createObjectURL(blob)
      }
      setPhoto(url)
    })().catch(e=>{if(!controller.signal.aborted)setError(describe(e))})
    return ()=>{controller.abort();if(url)URL.revokeObjectURL(url)}
  },[req,rev])
  async function act(fn:()=>Promise<void>){
    if(busy)return
    setBusy(true);setError("")
    try{await fn()}catch(e){setError(describe(e))}finally{setBusy(false)}
  }
  const reload=()=>setRev(v=>v+1)
  function upload(file?:File){
    if(!file)return
    void act(async()=>{
      if(file.size>2*1024*1024)throw Error("头像限 2 MiB。")
      await req("/avatar","PUT",file,file.type||"application/octet-stream");reload()
    })
  }
  const remove=(kind:"avatar"|"resume")=>act(async()=>{await req("/"+kind,"DELETE");if(kind==="resume"){form.resetFields();setPanel(null)}reload()})
  const message=error && <Alert type="error" showIcon title={error} action={<Button size="small" onClick={reload}>重试</Button>}/>
  // 已有结构化简历、旧版原文或附件都先供阅读；新候选人直接填写。
  const hasResume=Boolean(profile?.resume||profile?.legacy_resume||profile?.has_file)
  const edit=()=>{setError("");form.resetFields();form.setFieldsValue(profile?.resume??blankResume());setEditing(true)}
  const openResume=()=>{setError("");if(hasResume)setEditing(false);else edit();setPanel("resume")}
  return <section className="cp-wrap" aria-label="个人档案">
    {!panel && message}
    {!profile&&!error && <Spin aria-label="加载个人档案"/>}
    {profile && <>
      <div className={desktop?"cp-profile-card":"cp-mobile-identity"}><button className="cp-identity" onClick={()=>{setError("");setPanel("avatar")}} aria-label="查看或更换我的头像">
        <Avatar size={desktop?56:60} src={photo||undefined}>{profile.display_name.slice(0,1)}</Avatar>
        <span><strong>{profile.display_name}</strong><small>候选人 · {profile.phone}</small></span>
        <span className="cp-arrow" aria-hidden="true">›</span>
      </button>
      {desktop&&<dl className="cp-facts">
        <div><dt>期望职位</dt><dd>{profile.legacy_resume?.target||"未提供"}</dd></div>
        <div><dt>工作经历</dt><dd>{profile.resume?.work_experiences?.length?profile.resume.work_experiences.length+" 段":"未填写"}</dd></div>
        <div><dt>在线简历</dt><dd>{profile.resume||profile.legacy_resume?"已填写":"未填写"}</dd></div>
      </dl>}</div>
      {!desktop&&<div className="cp-menu">
        {([["我的简历","查看和维护简历资料",openResume],["我的应聘记录","查看投递职位和最新进度",onApplications]] as const).map(([name,sub,action],i)=>
          <button key={name} className="cp-entry" onClick={action}>
            <span className="cp-symbol" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7"><path d={i?"M7 5H5v16h14V5h-2 M9 3h6v4H9z M8 11h8 M8 15h6":"M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6 M9 16h6"}/></svg></span>
            <span><strong>{name}</strong><small>{sub}</small></span><span className="cp-arrow" aria-hidden="true">›</span>
          </button>)}
      </div>}
    </>}
    {desktop&&<section className="cp-resume-card" aria-label="我的简历"><header><h2>我的简历</h2>
      <Button type="link" size="small" onClick={openResume} disabled={!profile}>{profile?.resume||profile?.legacy_resume?"查看在线简历":"＋ 填写在线简历"}</Button></header>
      <CandidateResumeFiles token={token} onExpired={onExpired} embedded/>
    </section>}
    <input hidden type="file" ref={photoInput} aria-label="选择本地头像" accept="image/png,image/jpeg" onChange={e=>{upload(e.target.files?.[0]);e.target.value=""}}/>
    <Modal open={panel==="avatar"} title="我的头像" footer={null} onCancel={()=>setPanel(null)}>
      {panel==="avatar" && message}<p>使用演示图片，支持 JPG、PNG，最大 2 MiB。</p>
      <Space wrap><Button type="primary" loading={busy} onClick={()=>photoInput.current?.click()}>选择头像</Button>
        {profile?.has_avatar && <Popconfirm title="删除当前头像？" onConfirm={()=>remove("avatar")}><Button disabled={busy}>移除头像</Button></Popconfirm>}</Space>
    </Modal>
    <Drawer title="我的简历" open={panel==="resume"} onClose={()=>{if(!busy)setPanel(null)}} size="min(100vw, 760px)"
      extra={!editing&&<Button type="primary" onClick={edit}>编辑简历</Button>}>
      {panel==="resume" && message}
      {!editing&&profile&&<ResumePreview resume={profile.resume} legacy={profile.legacy_resume} name={profile.display_name} phone={profile.phone} photo={photo}/>}
      {editing&&<><Alert type="info" showIcon title="共享演示账号，请勿填写真实个人信息或上传真实简历。"/>
      <Form form={form} layout="vertical" className="cp-form" scrollToFirstError onFinish={v=>void act(async()=>{
        const {basic,work_experiences=[],project_experiences=[],education_records=[],family_members=[]}=v
        const body=JSON.stringify({schema_version:2,basic,work_experiences,project_experiences,education_records,family_members},(_key,value)=>typeof value==="string"?value.trim()||null:value)
        await req("/resume","PUT",body,"application/json")
        const resume:Resume=JSON.parse(body)
        setProfile(p=>p&&({...p,resume,display_name:resume.basic.display_name||resume.basic.legal_name||p.display_name}))
        setEditing(false)
      })}>
        <ResumeFields legacy={profile?.legacy_resume} phone={profile?.phone??""}/>
        <Space wrap><Button type="primary" htmlType="submit" loading={busy}>保存简历</Button><Button disabled={busy} onClick={()=>{setError("");if(hasResume)setEditing(false);else setPanel(null)}}>取消编辑</Button>{(profile?.resume||profile?.legacy_resume)&&<Popconfirm title="清除已保存的简历内容（含旧版原文）？附件不受影响。" onConfirm={()=>remove("resume")}><Button disabled={busy}>清除内容</Button></Popconfirm>}</Space>
      </Form></>}
      {/* 手机档案画板只展示两项入口，上传记录随“我的简历”展示，而非挤占首页。 */}
      {!desktop&&panel==="resume"?<CandidateResumeFiles token={token} onExpired={onExpired}/>:<p>PDF 和 Word 附件请在个人中心的简历附件区维护。</p>}
    </Drawer>
  </section>
}
