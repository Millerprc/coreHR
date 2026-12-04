// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { Alert, Button, Drawer, Empty, Input, Pagination, Skeleton, Space, Tabs, Typography } from "antd"
import { CalendarDays, ChevronRight, ClipboardCheck, FileText, Mail } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { businessTimestamp } from "../../../shared/businessDate"
import { ApiClientError } from "../../client"
import type { WorkspaceKey } from "../../navigation"
import { bpmsApi, type Submission, type Task } from "../bpms/api"
import { ApprovalDetailDrawer } from "../bpms/ApprovalDetailDrawer"
import { lifecycleApi } from "../lifecycle/api"
import { messagingApi } from "../messaging/api"
import { inboxChanged, notifyInboxChanged } from "../messaging/inboxEvents"
import { fetchInbox, pageSize, type InboxItem, type InboxPage, type InboxView } from "./api"
import "./workbench.css"
import { MyScreenings } from "./MyScreenings"

const shortcuts = [["people","员工档案"],["recruitment","招聘需求"],["bpms","流程中心"]] as const
const today = new Intl.DateTimeFormat("zh-CN",{timeZone:"Asia/Shanghai",month:"long",day:"numeric",weekday:"long"})
type Detail = {kind:"approval"; item:InboxItem; submission:Submission; task:Task|null} | {kind:"legacy"|"message"; item:InboxItem}
const failure = (e:unknown, fallback:string) => e instanceof Error ? e.message : fallback

// UI-ACCOUNT-20261203：铃铛深链、刷新和浏览器返回均能打开同一个工作台页签。
type WorkbenchView = InboxView | "screening"
function viewFromHash(): WorkbenchView {
  const [path, query] = window.location.hash.split("?")
  const view = path === "#dashboard" ? new URLSearchParams(query).get("view") : null
  return view === "tasks" || view === "unread" || view === "applications" || view === "screening" ? view : "all"
}

export function WorkbenchInbox({token,visible,onNavigate,canLegacy}:{
  token:string; visible:readonly WorkspaceKey[]; onNavigate:(key:WorkspaceKey)=>void; canLegacy:boolean
}) {
  const [view,setView] = useState<WorkbenchView>(viewFromHash)
  const [page,setPage] = useState(1)
  const [revision,setRevision] = useState(0)
  const [data,setData] = useState<InboxPage | null>(null)
  const [counts,setCounts] = useState<{tasks:number;unread:number} | null>(null)
  const [error,setError] = useState("")
  const [notice,setNotice] = useState("")
  const [detail,setDetail] = useState<Detail | null>(null)
  const [opening,setOpening] = useState<string | null>(null)
  const [readError,setReadError] = useState("")
  const [reading,setReading] = useState(false)
  const sequence = useRef(0)
  useEffect(()=>{
    const sync = () => { sequence.current++; setOpening(null); setView(viewFromHash()); setPage(1); setNotice("") }
    window.addEventListener("hashchange",sync)
    return ()=>window.removeEventListener("hashchange",sync)
  },[])
  const reload = () => setRevision(v=>v+1)
  useEffect(()=>{window.addEventListener(inboxChanged,reload);return()=>{window.removeEventListener(inboxChanged,reload);sequence.current++}},[])
  useEffect(()=>{
    let active=true
    if(view==="screening") return
    setError(""); setData(null)
    fetchInbox(token,view,page).then(result=>{
      if(!active)return
      const last=Math.max(1,Math.ceil(result.total/pageSize))
      if(page>last) {setPage(last);return}
      setData(result); setCounts({tasks:result.task_count,unread:result.unread_count})
    }).catch(e=>{if(active)setError(failure(e,"无法加载事项"))})
    return()=>{active=false}
  },[token,view,page,revision])

  async function read(item:InboxItem, request:number) {
    if(!item.message_id || item.read_at)return
    setReading(true); setReadError("")
    try {await messagingApi.markRead(token,item.message_id); notifyInboxChanged()}
    catch(e){if(request===sequence.current)setReadError(failure(e,"标为已读失败"))}
    finally{if(request===sequence.current)setReading(false)}
  }
  function close() {sequence.current++;setDetail(null);setReadError("");setReading(false)}
  async function open(item:InboxItem) {
    const request=++sequence.current
    setNotice("");setReadError("");setOpening(item.id)
    try {
      if(item.submission_id && (item.task_id || item.kind==="application")){
        const submission = await bpmsApi.submission(token,item.submission_id)
        if(request!==sequence.current)return
        const pending = submission.tasks.find(t=>t.id===item.task_id && t.status==="pending")
        // PLT-HOME: 发起人查看申请时绝不根据节点推断其办理权；过期待办刷新列表。
        if(item.task_id && !pending){setNotice("该待办已处理，列表已刷新");reload();return}
        setDetail({kind:"approval",item,submission,task:pending?{task_id:pending.id,submission_id:submission.id,node_code:pending.node_code,status:pending.status}:null})
      } else if(item.task_id && canLegacy){setDetail({kind:"legacy",item})}
      else if(item.kind==="message"){setDetail({kind:"message",item})}
      else {setNotice("该事项暂不可办理，请刷新或联系管理员");return}
      void read(item,request)
    } catch(e){
      if(request===sequence.current){
        setNotice(failure(e,"无法打开事项"))
        if(e instanceof ApiClientError && [403,404,409].includes(e.status))reload()
      }
    }
    finally{if(request===sequence.current)setOpening(null)}
  }
  const done=()=>{close();setNotice("审批已处理");notifyInboxChanged()}
  const links=shortcuts.filter(([key])=>visible.includes(key))
  const panel=<>
      {error ? <Alert type="error" showIcon title={error} action={<Button size="small" onClick={reload}>重试</Button>}/> :
        !data ? <Skeleton active paragraph={{rows:3}}/> : !data.items.length ? <Empty image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={{all:"暂无事项",tasks:"暂无待处理审批",unread:"暂无未读消息",applications:"暂无本人发起的申请",screening:""}[view]}/> :
        <ul className="workbench-list">{data.items.map(item=>{
          const actionable=Boolean(item.task_id && (item.submission_id || canLegacy))
          const message=item.kind==="message" && !actionable
          const application=item.kind==="application"
          const Icon=application?FileText:message?Mail:ClipboardCheck
          const action=application?"查看":message?"阅读":"办理"
          return <li key={item.id}><span aria-hidden className={`workbench-icon${message?" is-message":""}`}><Icon size={19}/></span>
            <span className="workbench-copy"><strong>{item.title}</strong>{item.subtitle && <small>{item.subtitle}</small>}</span>
            <span className={`workbench-kind${message?" is-message":""}`}>{application?"我的申请":message?(item.read_at?"已读通知":"未读通知"):
              item.kind==="legacy" && !canLegacy?"需生命周期授权":"待办审批"}</span>
            <time dateTime={item.received_at}>{businessTimestamp(item.received_at).slice(0,16)}</time>
            <Button type="link" size="small" disabled={!actionable && !message && !application} loading={opening===item.id}
              aria-label={`${action}：${item.title}`} onClick={()=>void open(item)}>{action}<ChevronRight size={14}/></Button></li>
        })}</ul>}
      {data && <div className="workbench-foot"><span>共 {data.total} 项</span><Pagination current={page} total={data.total} pageSize={pageSize}
        hideOnSinglePage showSizeChanger={false} size="small" onChange={setPage}/></div>}
  </>
  return <section aria-labelledby="workbench-title" className="workspace-section workbench">
    <div className="workbench-heading"><div><Typography.Title level={2} id="workbench-title">我的工作台</Typography.Title>
      <Typography.Text type="secondary">{counts ? `${counts.tasks} 项审批待处理，${counts.unread} 条消息未读。` : "集中处理审批、查看消息和跟进申请。"}</Typography.Text></div>
      <span className="workbench-calendar"><CalendarDays size={16} aria-hidden/>{today.format(new Date())}</span></div>
    {notice && <Alert type={notice==="审批已处理"?"success":"info"} showIcon title={notice} closable={{onClose:()=>setNotice("")}}/>}
    <div className="workbench-box">
      <Tabs activeKey={view} onChange={key=>{
        window.history.replaceState(null,"",key==="all" ? "#dashboard" : `#dashboard?view=${key}`)
        sequence.current++;setOpening(null);setView(key as WorkbenchView);setPage(1);setNotice("")
      }}
        tabBarExtraContent={<small className="workbench-sort">{view==="screening"?"仅显示本人分派":view==="applications"?"按申请时间倒序":"按接收时间倒序"}</small>}
        items={[{key:"all",label:"全部事项"},{key:"tasks",label:"待我处理"+(counts?` ${counts.tasks}`:"")},
          {key:"unread",label:"未读消息"+(counts?` ${counts.unread}`:"")},{key:"applications",label:"我的申请"},
          {key:"screening",label:"我的简历筛选"}].map(tab=>({...tab,children:tab.key!==view?null:view==="screening"?<MyScreenings token={token}/>:panel}))}/>
    </div>
    {links.length>0 && <div className="workbench-links"><strong>常用入口</strong>{links.map(([key,label])=><Button key={key} type="link" onClick={()=>onNavigate(key)}>{label}</Button>)}</div>}
    {detail?.kind==="approval" && <ApprovalDetailDrawer token={token} detail={detail.submission} task={detail.task} title={detail.item.title}
      onClose={close} onDecided={done} onStale={reload} messageNotice={readError}/>}
    {detail?.kind==="legacy" && <LegacyDrawer token={token} item={detail.item} canDecide={canLegacy} onClose={close} onDecided={done} onStale={reload} messageNotice={readError}/>}
    {detail?.kind==="message" && <Drawer open title={detail.item.title} size="large" onClose={close}>
      <Typography.Paragraph type="secondary">{businessTimestamp(detail.item.received_at)}</Typography.Paragraph>
      <Typography.Paragraph style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{detail.item.body}</Typography.Paragraph>
      {readError && <Alert type="warning" title={readError} action={<Button loading={reading} onClick={()=>void read(detail.item,sequence.current)}>重试标为已读</Button>}/>}
    </Drawer>}
  </section>
}

function LegacyDrawer({token,item,canDecide,onClose,onDecided,onStale,messageNotice}:{
  token:string;item:InboxItem;canDecide:boolean;onClose:()=>void;onDecided:()=>void;onStale:()=>void;messageNotice:string
}) {
  const [comment,setComment]=useState("")
  const [error,setError]=useState("")
  const [busy,setBusy]=useState(false)
  const [stale,setStale]=useState(false)
  const submitting=useRef(false)
  async function decide(decision:"approve"|"reject"){
    if(!canDecide || !comment.trim() || !item.task_id || submitting.current || stale)return
    submitting.current=true;setBusy(true);setError("")
    try {await lifecycleApi.decideTask(token,item.task_id,{decision,comment:comment.trim()});onDecided()}
    catch(e){setError(failure(e,"审批处理失败"));if(e instanceof ApiClientError && [403,404,409].includes(e.status)){setStale(true);onStale()}}
    finally{submitting.current=false;setBusy(false)}
  }
  return <Drawer open title={item.title} size="large" onClose={()=>{if(!busy)onClose()}} footer={<Space>
    <Button onClick={onClose} disabled={busy}>关闭</Button>{(["reject","approve"] as const).map(d=><Button key={d} type={d==="approve"?"primary":"default"}
      disabled={!canDecide || !comment.trim() || stale || busy} onClick={()=>void decide(d)}>{d==="approve"?"同意":"驳回"}</Button>)}</Space>}>
    {messageNotice && <Alert type="warning" title={messageNotice}/>}
    {error && <Alert type="error" title={error}/>}<Typography.Paragraph>{item.subtitle}</Typography.Paragraph>
    <Typography.Title level={5}>审批意见（必填）</Typography.Title><Input.TextArea aria-label="审批意见" rows={4} value={comment} disabled={busy || stale} onChange={e=>setComment(e.target.value)}/>
  </Drawer>
}
