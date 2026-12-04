// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { useState } from "react"
import { Alert, Button } from "antd"
import { FileTextOutlined } from "@ant-design/icons"
import { apiDownload } from "../../client"
import { configs } from "../workforce/resumeFieldConfig"
import type { Screening } from "./screeningTypes"

export function ScreeningResume({data,url,token}:{data:Screening;url:string;token:string}) {
  const [busy,setBusy]=useState(false),[error,setError]=useState("")
  const {kind,name,online}=data.resume
  async function download(){
    setBusy(true);setError("")
    try{
      const {blob}=await apiDownload(url+"/resume",token)
      const href=URL.createObjectURL(blob),link=document.createElement("a")
      link.href=href;link.download=name||"本次投递简历";link.click()
      window.setTimeout(()=>URL.revokeObjectURL(href),1000)
    }catch(e){setError(e instanceof Error?e.message:"下载失败，请重试")}
    finally{setBusy(false)}
  }
  return <section className="rs-card rs-resume" aria-label="本次投递简历">
    <header><strong><FileTextOutlined/> 本次投递简历</strong>{kind!=="missing"&&<small>{kind==="file"?"附件":"在线简历"} · 投递时版本</small>}</header>
    <div className="rs-resume-body">
      {kind==="missing"?<Alert type="info" title="这条应聘没有留存投递简历。"/>:kind==="file"?<>
        <h2>{name||"简历附件"}</h2><p>此附件是候选人投递该职位时使用的版本。</p>
        <Button loading={busy} onClick={download}>下载本次投递附件</Button></>:online&&"basic" in online?<>
          <h2>{online.basic.legal_name||data.candidate_name}</h2>
          {data.job_title&&<p>应聘职位：{data.job_title}</p>}
          {online.basic.notes&&<p>{online.basic.notes}</p>}
          {([["work","work_experiences"],["project","project_experiences"],["education","education_records"]] as const).map(([key,collection])=>{
            const c=configs[key]
            return <section className="rs-experience" key={key}><h3>{key==="education"?"教育经历":c.title}</h3>
              {!online[collection]?.length&&<small>未填写</small>}
              {online[collection]?.map((item,i)=><article key={i}><div className="rs-period"><strong>{String(item[{work:"employer_name",project:"project_name",education:"institution_name"}[key]]||"")}</strong>
                <small>{String(item[c.start]||"")} — {String(item[c.end]||"至今")}</small></div>
                {c.fields.filter(f=>!["employer_name","project_name","institution_name"].includes(f.code)&&item[f.code]).map(f=><p key={f.code}>{String(item[f.code])}</p>)}
              </article>)}</section>
          })}
        </>:online?<><h2>{online.name||data.candidate_name}</h2>
          {([["target","求职意向"],["experience","工作与项目经历"],["education","教育经历"],["skills","专业技能"]] as const).map(([key,label])=>online[key]&&<section className="rs-experience" key={key}><h3>{label}</h3><p>{online[key]}</p></section>)}
        </>:<p>本次投递没有可展示的简历正文。</p>}
      {kind==="online"&&<Button loading={busy} onClick={download}>下载完整投递简历</Button>}
      {error&&<Alert type="error" title={error}/>}
    </div>
  </section>
}
