// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { useEffect, useState } from "react"
import { Alert, Button, Input, InputNumber, Radio, Select, Spin, Tag } from "antd"
import { ApartmentOutlined, LockOutlined } from "@ant-design/icons"
import { apiRequest } from "../../client"
import { ScreeningResume } from "./ScreeningResume"
import type { Assessment, SavedAssessment, Screening } from "./screeningTypes"
import "./ResumeScreeningPage.css"

const blank:Assessment={skill_score:null,skill_notes:null,management_score:null,management_notes:null,
  salary_min_k:null,salary_max_k:null,level_code:null,remarks:null,match_result:null}
const statusName={pending:"待评估",draft:"草稿",submitted:"已提交"}
const stage:Record<string,string>={active:"已投递",screening:"简历评估中",interview:"安排面试",offer:"Offer 环节",
  hired:"待入职",withdrawn:"已撤回",rejected:"未通过",offer_declined:"已拒绝 Offer"}
const time=new Intl.DateTimeFormat("sv-SE",{timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"})
type Props={applicationId:string;token:string}
export function ResumeScreeningPage(props:Props){
  return <Screen key={props.applicationId+":"+props.token} {...props}/>
}
function Screen({applicationId,token}:Props){
  const url="/api/v1/lifecycle/resume-screenings/"+encodeURIComponent(applicationId)
  const [data,setData]=useState<Screening|null>(null),[error,setError]=useState(""),[retry,setRetry]=useState(0)
  useEffect(()=>{
    const ctrl=new AbortController()
    setError("");setData(null)
    apiRequest<Screening>(url,token,{signal:ctrl.signal}).then(d=>{if(!ctrl.signal.aborted)setData(d)})
      .catch(e=>{if(!ctrl.signal.aborted)setError(e instanceof Error?e.message:"无法读取本次应聘")})
    return ()=>ctrl.abort()
  },[url,token,retry])
  return <main className="rs-page">
    <header className="rs-bar"><strong><ApartmentOutlined/> coreHR</strong><span>招聘管理 / 应聘记录 / 简历筛选</span><a href="#dashboard?view=screening">返回工作台</a><small><LockOutlined/> 内部评估</small></header>
    <div className="rs-content">{error?<Alert type="error" title={error} action={<Button onClick={()=>setRetry(n=>n+1)}>重试</Button>}/>:!data?<Spin aria-label="正在加载应聘"/>:<>
      <div className="rs-heading"><h1>{data.candidate_name}</h1><strong>应聘{data.job_title||"职位"}</strong><Tag color="blue">{stage[data.application_status]||data.application_status}</Tag></div>
      <p className="rs-sub">本次投递 · {Number.isFinite(Date.parse(data.applied_at))?time.format(Date.parse(data.applied_at)):"—"}{data.attempt_no?`　/　第 ${data.attempt_no} 次投递`:""}</p>
      <div className="rs-columns"><ScreeningResume token={token} data={data} url={url}/><AssessmentPanel data={data} url={url} token={token}/></div>
    </>}</div>
  </main>
}

function AssessmentPanel({data,url,token}:{data:Screening;url:string;token:string}){
  const [draft,setDraft]=useState<Assessment>(data.own_review||blank)
  const [status,setStatus]=useState(data.own_review?.status),[busy,setBusy]=useState(false)
  const [error,setError]=useState(""),[success,setSuccess]=useState("")
  const locked=!data.can_edit||status==="submitted", self=data.reviewers.find(r=>r.is_self)
  function change<K extends keyof Assessment>(k:K,v:Assessment[K]){setDraft(d=>({...d,[k]:v}));setError("");setSuccess("")}
  async function save(submit:boolean){
    if(locked||busy)return
    setError("");setSuccess("")
    if(submit&&(!draft.skill_score||!draft.management_score||!draft.match_result)){setError("请完成两项能力评分，并选择匹配情况。");return}
    if(submit&&((draft.salary_min_k==null)!==(draft.salary_max_k==null))){setError("薪资建议请同时填写下限和上限，或同时留空。");return}
    if(draft.salary_min_k!=null&&draft.salary_max_k!=null&&draft.salary_min_k>draft.salary_max_k){setError("薪资建议的上限不能低于下限。");return}
    setBusy(true)
    try{
      // 仅发送本人本次评估的字段，不接受简历、状态或评估人标识作为输入。
      const body=Object.fromEntries((Object.keys(blank) as (keyof Assessment)[]).map(k=>[k,draft[k]??null]))
      const saved=await apiRequest<SavedAssessment>(url+(submit?"/submit":"/draft"),token,{method:submit?"POST":"PUT",body})
      setDraft(saved);setStatus(saved.status);setSuccess(submit?"评估已提交。":"草稿已保存。")
    }catch(e){setError(e instanceof Error?e.message:"保存失败，请重试")}finally{setBusy(false)}
  }
  return <section className="rs-card rs-assess" aria-label="简历评估"><header><h2>简历评估</h2><Tag>{status?statusName[status]:locked?"只读":"待评估"}</Tag></header>
    <div className="rs-reviewers">{data.reviewers.length?data.reviewers.map(r=><span key={r.person_id}>{r.name}{r.is_self?"（我）":""} · {r.roles.map(x=>x==="hrg"?"HRG":"上级领导").join(" / ")} · {statusName[(r.is_self&&status)||r.status]}</span>):"招聘需求尚未指定评估人。"}</div>
    {locked&&!status&&<Alert type="info" title={self?"当前环节不接受新的评估。":"仅招聘需求指定的上级领导和 HRG 可以填写评估。"}/>}
    {(!locked||data.own_review||status)&&<>
      {/* 专业与管理说明和备注一致：仅多行纯文本，不提供富文本工具栏。 */}
      {([["专业技能","完成岗位任务所需的技能","skill_score","skill_notes"],["管理能力","计划、组织与协调能力","management_score","management_notes"]] as const).map(([label,hint,score,notes])=>
        <div className="rs-score" key={score}><div><div><strong>{label}</strong><small>{hint}</small></div>
          <Radio.Group aria-label={label+"评分"} size="small" className="rs-score-options" disabled={locked||busy} optionType="button" buttonStyle="solid" value={draft[score]} options={[1,2,3,4,5]} onChange={e=>change(score,e.target.value)}/></div>
          <Input.TextArea aria-label={label+"说明"} rows={2} maxLength={3000} disabled={locked||busy} placeholder={"填写"+label+"的评估依据"} value={draft[notes]||""} onChange={e=>change(notes,e.target.value)}/>
        </div>)}
      <div className="rs-line"><strong>薪资建议</strong><div className="rs-range">{(["salary_min_k","salary_max_k"] as const).map((k,i)=><div key={k}>{i===1&&<span>至</span>}
        <InputNumber aria-label={i?"薪资上限":"薪资下限"} placeholder={i?"上限":"下限"} suffix="K" disabled={locked||busy} min={0} max={999999.99} precision={2} value={draft[k]} onChange={v=>change(k,v)}/></div>)}</div></div>
      <div className="rs-line"><strong>职级建议</strong><Select aria-label="职级建议" allowClear placeholder="请选择系统职级" disabled={locked||busy} value={draft.level_code||undefined}
        options={data.levels.map(l=>({value:l.code,label:l.name===l.code?l.name:l.code+" · "+l.name}))} onChange={v=>change("level_code",v??null)}/></div>
      <label className="rs-notes"><strong>备注</strong><Input.TextArea rows={2} maxLength={3000} disabled={locked||busy} placeholder="填写其他需跟进的事项" value={draft.remarks||""} onChange={e=>change("remarks",e.target.value)}/></label>
      <div className="rs-line"><strong>匹配情况</strong><Radio.Group aria-label="匹配情况" disabled={locked||busy} value={draft.match_result} onChange={e=>change("match_result",e.target.value)} options={[{value:"matched",label:"匹配"},{value:"unmatched",label:"不匹配"},{value:"undecided",label:"待定"}]}/></div>
    </>}
    {error&&<Alert type="error" title={error}/>} {success&&<Alert type="success" title={success}/>}
    {!locked&&<footer><Button disabled={busy} onClick={()=>void save(false)}>保存草稿</Button><Button type="primary" loading={busy} onClick={()=>void save(true)}>提交评估</Button></footer>}
  </section>
}
