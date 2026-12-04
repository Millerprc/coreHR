// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// ATS-PORTAL：候选人进度与 HR 应聘共用记录，但使用独立的公开字段和会话。
import { businessDate } from "../shared/businessDate"
import { ApplicationStage, ApplicationSummary } from "./ApplicationSummary"
import { Alert, Button, Checkbox, Drawer, Dropdown, Empty, Form, Input, Modal, Pagination, Popconfirm, Select, Space, Spin, Tabs, Tag } from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import { portalApi, PortalError, sessionKey } from "./portalApi"
import type { Application, Opening, Result } from "./portalApi"
import { CandidateProfile } from "./CandidateProfile"
import { CampusLanding, CareersLanding, SiteFooter, type SearchMode } from "./DesktopCareers"
import { CandidateAccountPanel } from "./CandidateAccountPanel"
import { HomeBanners, HomeNotes } from "./HomeContent"
import { PortalIcon } from "./PortalIcon"
import { MobileJobRow } from "./MobileJobRow"
import { Segmented } from "antd"
import { Inbox, useInbox } from "./Inbox"
import { salaryRangeLabel, salaryPeriodLabel } from "../shared/recruitmentSalary"

const types:Record<string,string>={CAMPUS:"校招",SOCIAL:"社招",REFERRAL:"内推"}
const errorText=(e:unknown)=>e instanceof Error?e.message:"请求失败，请重试。"
type Access={token:string;onExpired:()=>void}
function usePage<T>(load:()=>Promise<T>,onExpired:()=>void){
  const [state,setState]=useState<{load:typeof load;data?:T;error?:string}>()
  const [revision,setRevision]=useState(0)
  useEffect(()=>{
    let current=true
    setState(undefined)
    load().then(data=>{if(current)setState({load,data})}).catch(e=>{
      if(!current)return
      if(e instanceof PortalError && e.status===401)onExpired()
      else setState({load,error:errorText(e)})
    })
    return ()=>{current=false}
  },[load,revision,onExpired])
  return {state:state?.load===load?state:undefined,refresh:()=>setRevision(v=>v+1)}
}
function Retry({error,retry}:{error:string;retry:()=>void}){
  return <Alert type="error" title={error} action={<Button onClick={retry}>重试</Button>} />
}
function Salary({job}:{job:Opening}){
  return <span className="salary">{salaryRangeLabel(job)}<small> / {salaryPeriodLabel(job.salary_period)}</small></span>
}
function Jobs({token,onExpired,onProgress,onLogin,onProfile,channel,initialBatch="",initialQuery="",initialMode="keyword",onBack}:Access & {
  onProgress:()=>void;onLogin:(resume:()=>void)=>void;onProfile:()=>void;channel?:string;initialBatch?:string;initialQuery?:string;initialMode?:SearchMode;onBack?:()=>void
}){
  // 跨 UTC+8 午夜或重新唤醒页面时，过期批次、职位和投放都要重新向服务端读取。
  const [today,setToday]=useState(()=>businessDate())
  useEffect(()=>{
    const update=()=>setToday(businessDate())
    const next=Date.parse(today+"T00:00:00+08:00")+86400000
    const timer=window.setTimeout(update,Math.max(1,next-Date.now()))
    document.addEventListener("visibilitychange",update)
    return ()=>{clearTimeout(timer);document.removeEventListener("visibilitychange",update)}
  },[today])
  const [page,setPage]=useState(1),[type,setType]=useState(channel??"SOCIAL_CHANNEL"),[query,setQuery]=useState(initialQuery),[draft,setDraft]=useState(initialQuery)
  const [mode,setMode]=useState(initialMode),[city,setCity]=useState(""),[category,setCategory]=useState(""),[sort,setSort]=useState("latest")
  const discovery=usePage(useCallback(()=>channel?portalApi.discovery(token):Promise.resolve(undefined),[channel,token]),onExpired)
  const [batch,setBatch]=useState<string|null>(null)
  const campus=type==="CAMPUS"
  const loadBatches=useCallback(()=>campus?portalApi.batches(token):Promise.resolve({items:[]}),[token,campus,today])
  const batches=usePage(loadBatches,onExpired)
  const batchItems=batches.state?.data?.items??[]
  const batchInfo=batchItems.find(b=>b.code===initialBatch)
  const effectiveBatch=initialBatch||(campus?(batch===""?"":batchItems.find(b=>b.code===batch)?.code??(batchItems.length===1?batchItems[0].code:"")):"")
  const loadHome=useCallback(()=>portalApi.homeContent(token,campus,effectiveBatch),[token,campus,effectiveBatch,today])
  const home=usePage(loadHome,onExpired)
  const homeItems=home.state?.data?.items??[]
  const banners=homeItems.filter(i=>i.kind==="banner")
  const [selected,setSelected]=useState<string[]>([]),[detail,setDetail]=useState<Opening|null>(null)
  const [basket,setBasket]=useState<Opening[]>([]),[referrer,setReferrer]=useState(""),[sending,setSending]=useState(false)
  const [notice,setNotice]=useState<Result[]>([]),[sendError,setSendError]=useState("")
  // 每个职位独立冻结本次选择；打开确认框只查询简历目录，不读取简历正文。
  const choosing=!!token&&basket.length>0
  const materials=usePage(useCallback(()=>choosing?portalApi.resumeOptions(token):Promise.resolve({items:[]}),[choosing,token]),onExpired)
  const options=materials.state?.data?.items??[]
  const [chosen,setChosen]=useState<Record<string,string>>({})
  const defaultId=options.find(o=>o.is_default)?.id??options.find(o=>o.id==="online")?.id
  const choices=Object.fromEntries(basket.map(j=>[j.id,chosen[j.id]??defaultId??""]))
  const pending=useRef<{signature:string;key:string}|null>(null)
  const load=useCallback(()=>portalApi.jobs(token,page,query,type==="ALL"?"":type,effectiveBatch,{search_mode:mode,work_location_code:city,category,sort}),[token,page,query,type,effectiveBatch,today,mode,city,category,sort])
  const {state,refresh}=usePage(load,onExpired)
  const rows=state?.data?.items ?? [],busy=state?.data?.interview_busy ?? false
  const referral=basket.some(j=>j.recruitment_type_code==="REFERRAL")
  const canSend=choosing&&!busy&&!sending&&basket.every(j=>options.some(o=>o.id===choices[j.id]))&&(!referral||!!referrer.trim())
  const visibleSelection=rows.filter(j=>selected.includes(j.id))
  const begin=(jobs:Opening[])=>{setDetail(null);const confirm=()=>{setBasket(jobs);setSendError("");setReferrer("");setChosen({})}
    if(!token){onLogin(confirm);return}confirm()}
  const submit=async()=>{
    if(!canSend)return
    setSending(true);setSendError("")
    try{
      const ids=basket.map(j=>j.id),rec=referral?referrer.trim():undefined
      const signature=JSON.stringify([ids,rec,choices])
      // 局域网 HTTP 没有 randomUUID；getRandomValues 仍可生成同样的 UUID v4 幂等键。
      if(pending.current?.signature!==signature){
        const bytes=crypto.getRandomValues(new Uint8Array(16))
        bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128
        const hex=Array.from(bytes,b=>b.toString(16).padStart(2,"0")).join("")
        pending.current={signature,key:[hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join("-")}
      }
      const response=await portalApi.apply(token,ids,pending.current.key,choices,rec)
      pending.current=null
      setNotice(response.items.map(r=>({...r,message:`${basket.find(j=>j.id===r.request_id)?.position_title ?? "职位"}：${r.message}`})))
      setBasket([]);setSelected([]);setPage(1);refresh();onProgress()
    }catch(e){if(e instanceof PortalError && e.status===401)onExpired();else setSendError(errorText(e))}finally{setSending(false)}
  }
  return <>
    {channel&&<><header className={"pc-jobs-head"+(campus?" batch":"")}>{campus?<><div className="pc-breadcrumb"><button onClick={onBack}>校园招聘</button> / {batchInfo?.name??"校招批次职位"}</div><div className="pc-batch-title"><h1>{batchInfo?.name??"校招批次职位"}</h1><button onClick={onBack}>返回批次列表</button></div>{batchInfo&&<div className="pc-batch-facts"><span>招聘周期：{batchInfo.valid_from} 至 {batchInfo.valid_to}</span><span>开放职位：{batchInfo.open_jobs??"—"}</span><span>覆盖城市：{batchInfo.city_names?.join(" / ")||"未注明"}</span></div>}</>:<><h1>{channel==="ALL"?"职位搜索":"社会招聘"}</h1><p>{channel==="ALL"?"搜索所有渠道当前可投递的职位。":"面向社会招聘的开放职位，支持关键字检索与自然语言语义检索"}</p></>}</header>
      <section className="pc-jobs-search"><form className="pc-search-line" role="search" onSubmit={e=>{e.preventDefault();setQuery(draft.trim());setPage(1);setSelected([])}}>
        <Segmented aria-label="检索方式" value={mode} onChange={v=>{setMode(v as SearchMode);setPage(1);setSelected([])}} options={[{value:"keyword",label:"关键字"},{value:"natural",label:"自然语言"}]}/>
        <Input aria-label="搜索职位" placeholder="搜索职位名称、技能关键词，或输入整句需求" value={draft} maxLength={100} allowClear onChange={e=>{setDraft(e.target.value);if(!e.target.value){setQuery("");setPage(1);setSelected([])}}}/><Button type="primary" htmlType="submit">搜索</Button></form>
        <div className="pc-suggestions">热门：{["Java 架构师","产品经理","上海","25-40K"].map(q=><button key={q} onClick={()=>{setDraft(q);setQuery(q);setPage(1);setSelected([])}}>{q}</button>)}</div></section></>}
    <div className="job-workspace"><aside className="channel-panel">
      {!channel&&<Tabs aria-label="招聘渠道" activeKey={type} onChange={v=>{setType(v);setBatch(null);setPage(1);setSelected([]);setDetail(null)}} items={[{key:"SOCIAL_CHANNEL",label:"社招"},{key:"CAMPUS",label:"校招"}]}/>}
      {!channel&&<><form className="job-search" role="search" onSubmit={e=>{e.preventDefault();setQuery(draft.trim());setPage(1);setSelected([])}}>
        <Input aria-label="搜索职位" placeholder="搜索职位名称" maxLength={100} allowClear value={draft} onChange={e=>{setDraft(e.target.value);if(!e.target.value){setQuery("");setPage(1);setSelected([])}}}/>
        <button aria-label="提交职位搜索"><PortalIcon name="search"/></button>
      </form>
      {banners.length?<HomeBanners key={type+":"+effectiveBatch} items={banners}/>:<div className={"channel-banner"+(campus?" campus":"")}><div><span>{campus?"CAMPUS / OPENINGS":"SOCIAL / OPENINGS"}</span><PortalIcon name={campus?"campus":"compass"}/></div>
        <h2>{campus?(batchItems.find(b=>b.code===effectiveBatch)?.name??"校园招聘"):"社会招聘进行中"}</h2></div>}</>}
      {campus&&batches.state?.error&&<Retry error={batches.state.error} retry={batches.refresh}/>}
      {campus&&!initialBatch&&batchItems.length>0&&<label className="batch-selector">校招批次<Select aria-label="校招批次" value={effectiveBatch} onChange={v=>{setBatch(v);setPage(1);setSelected([])}} options={[{value:"",label:"全部批次"},...batchItems.map(b=>({value:b.code,label:b.name}))]}/></label>}
      {channel&&<>{discovery.state?.error&&<Retry error={discovery.state.error} retry={discovery.refresh}/>}
        <div className="pc-filter-title"><h2>筛选条件</h2><button onClick={()=>{setCity("");setCategory("");setDraft("");setQuery("");setSort("latest");setPage(1);setSelected([])}}>重置</button></div>
        {([["职位类别",category,setCategory,discovery.state?.data?.categories],["所在城市",city,setCity,discovery.state?.data?.locations]] as const).map(([label,value,setter,opts])=><div className="pc-filter-group" role="group" aria-label={label} key={label}><strong>{label}</strong>{[{code:"",name:label==="所在城市"?"全部城市":"全部职位"},...opts??[]].map(o=><button key={o.code} aria-pressed={value===o.code} onClick={()=>{setter(o.code);setPage(1);setSelected([])}}>{o.name}</button>)}</div>)}</>}
      {home.state?.error&&<Retry error={"首页运营内容加载失败："+home.state.error} retry={home.refresh}/>}
      {channel&&banners.length>0&&<HomeBanners items={banners}/>}<HomeNotes items={homeItems}/>
    </aside><section className="jobs-list" aria-label="开放职位">
    <div className="list-summary"><span>{state?.data?`开放职位 · ${state.data.total}`:"开放职位"}</span>
      {channel&&<Select aria-label="职位排序" value={sort} options={[{value:"latest",label:"最新发布"},{value:"salary",label:"薪酬优先"}]} onChange={v=>{setSort(v);setPage(1);setSelected([])}}/>}
      {!!visibleSelection.length&&<Button type="primary" disabled={busy} onClick={()=>begin(visibleSelection)}>批量投递（{visibleSelection.length}）</Button>}
    </div>
    {busy && <Alert showIcon type="info" title="你有正在面试的应聘，暂不能投递新职位。" description="可在「我的 → 我的应聘记录」查看进度。"/>}
    {notice.length>0 && <Alert showIcon type={notice.every(r=>r.success)?"success":"info"} title="投递结果" closable={{onClose:()=>setNotice([])}} description={notice.map(r=><div key={r.request_id}>{r.message}</div>)}/>}
    {state?.error ? <Retry error={state.error} retry={refresh}/> : !state?.data ? <Spin/> : <>
      {!rows.length && <div className="careers-empty"><Empty description="暂无符合条件的可投职位"/></div>}
      <div className="careers-grid">{rows.map(job=>!channel?<MobileJobRow key={job.id} job={job} busy={busy} checked={selected.includes(job.id)} onSelect={checked=>setSelected(previous=>checked?[...previous,job.id]:previous.filter(id=>id!==job.id))} onOpen={()=>setDetail(job)} onApply={()=>begin([job])}/>:<article key={job.id} className="careers-card">
        <div className="careers-card-head"><h3><button className="job-title" onClick={()=>setDetail(job)}>{job.position_title}</button></h3><Salary job={job}/></div>
        <div className="pc-job-tags"><span className="type-chip">{types[job.recruitment_type_code]??job.recruitment_type_code}</span> {job.campus_batch_name}</div>
        <div className="job-meta">工作地：{job.work_locations?.map(x=>x.name).join(" / ")||"未注明"}{job.requested_count!=null&&" · 招聘 "+job.requested_count+" 人"}</div>
        {channel&&<p className="pc-excerpt">{job.jd}</p>}
        <div className="pc-job-bottom"><small>{job.department??"招聘部门未注明"}　·　截止 {job.valid_to}</small>
          <Space wrap><Checkbox aria-label={`选择${job.position_title}`} disabled={busy} checked={selected.includes(job.id)}
            onChange={e=>setSelected(previous=>e.target.checked?[...previous,job.id]:previous.filter(id=>id!==job.id))}/>
          <Button size="small" onClick={()=>setDetail(job)}>查看详情</Button><Button size="small" type="primary" disabled={busy} onClick={()=>begin([job])}>投递职位</Button></Space></div>
      </article>)}</div>
      <Pagination current={page} pageSize={12} total={state.data.total} showSizeChanger={false} hideOnSinglePage onChange={p=>{setPage(p);setSelected([])}}/>
    </>}
    </section></div>
    <Drawer open={!!detail} title={detail?.position_title} onClose={()=>setDetail(null)}>{detail && <>
      <Salary job={detail}/><p>招聘部门：{detail.department ?? "—"}</p><p>截止日期：{detail.valid_to}</p>
      <p>工作地：{detail.work_locations?.map(x=>x.name).join(" / ")||"未注明"}</p>
      <h3>职位描述</h3><p style={{whiteSpace:"pre-wrap"}}>{detail.jd}</p><Button type="primary" disabled={busy} onClick={()=>begin([detail])}>投递此职位</Button>
    </>}</Drawer>
    <Modal open={basket.length>0} title="确认投递" okText="确认投递" okButtonProps={{disabled:!canSend}} confirmLoading={sending}
      onOk={()=>void submit()} onCancel={()=>{if(!sending)setBasket([])}}>
      {sendError && <Alert type="error" title={sendError}/>}
      {materials.state?.error?<Retry error={materials.state.error} retry={materials.refresh}/>:!materials.state?.data?<Spin aria-label="加载可投递简历"/>:
        !options.length?<Alert type="info" title="还没有可投递的简历" description="请先填写在线简历，或上传 PDF、Word 附件，再返回投递。" action={<Button onClick={onProfile}>去个人中心</Button>}/>:
        <Form layout="vertical">{basket.map(j=><Form.Item key={j.id} label={j.position_title}><Select aria-label={j.position_title+"的投递简历"} value={choices[j.id]||undefined} disabled={sending}
          options={options.map(o=>({value:o.id,label:o.name+(options.some(other=>other.id!==o.id&&other.name===o.name)?" · 版本 "+o.id:"")+(o.is_default?"（默认）":"")}))} onChange={v=>setChosen(prev=>({...prev,[j.id]:v}))}/></Form.Item>)}</Form>}
      <p>每张招聘需求最多成功投递 3 次，单投和批投合并计算。撤回不退还次数，不同需求独立计数。</p>
      {referral && <label>内推员工工号<Input value={referrer} maxLength={32} onChange={e=>setReferrer(e.target.value)} /></label>}
    </Modal>
  </>
}

function MyApplications({token,onExpired,onProgress,overview=false}:Access & {onProgress:()=>void;overview?:boolean}){
  const [page,setPage]=useState(1),[error,setError]=useState(""),[saving,setSaving]=useState("")
  const [group,setGroup]=useState("")
  const [detail,setDetail]=useState<Application|null>(null)
  const load=useCallback(()=>portalApi.applications(token,page,group),[token,page,group])
  const {state,refresh}=usePage(load,onExpired)
  async function withdraw(row:Application){
    setSaving(row.id);setError("")
    try{await portalApi.withdraw(token,row.id);setDetail(null);refresh();onProgress()}
    catch(e){if(e instanceof PortalError && e.status===401)onExpired();else setError(errorText(e))}
    finally{setSaving("")}
  }
  const withdrawButton=(row:Application)=>["active","screening","interview","offer"].includes(row.status)&&<Popconfirm title="撤回本次投递？" description="本次记录仍保留，已使用的投递次数不会退回。" okText="确认撤回" cancelText="取消" onConfirm={()=>withdraw(row)}>
    <Button disabled={!!saving} loading={saving===row.id}>撤回投递</Button></Popconfirm>
  return <>{overview&&<ApplicationSummary counts={state?.data?.counts}/>}<section className={overview?"pc-history-panel":undefined} aria-label="应聘记录">
    {error&&!detail&&<Alert type="error" title={error}/>}
    {overview&&<><h2>应聘记录</h2><Tabs activeKey={group} onChange={v=>{setGroup(v);setPage(1)}} items={[["","全部"],["active","投递中"],["interview","面试中"],["passed","已通过"],["ended","已结束"]].map(([key,label])=>({key,label:label+" "+(state?.data?.counts?.[key||"total"]??"")}))}/></>}
    {state?.error?<Retry error={state.error} retry={refresh}/>:!state?.data?<Spin/>:<>
      {!state.data.items.length && <Empty description="暂无投递记录"/>}
      <div className="careers-grid">{state.data.items.map(row=>overview?<article key={row.id} className="pc-application-row">
        <div><h3>{row.position_title}</h3><small>第 {row.attempt_no} 次投递</small></div>
        <ApplicationStage status={row.status} label={row.status_label} paused={row.paused}/>
        <time dateTime={row.created_at}>{businessDate(new Date(row.created_at))}</time>
        <Button size="small" onClick={()=>{setError("");setDetail(row)}}>查看详情</Button>
      </article>:<article key={row.id} className="careers-card">
        <h3>{row.position_title}</h3><div><Tag>{row.status_label}</Tag>{row.paused && <Tag>面试期间暂停推进</Tag>}</div>
        <div>第 {row.attempt_no} 次投递 · {businessDate(new Date(row.created_at))}</div>
        {withdrawButton(row)}
      </article>)}</div><Pagination current={page} pageSize={12} total={state.data.total} onChange={setPage} hideOnSinglePage showSizeChanger={false}/>
    </>}</section>
    <Drawer open={!!detail} title="应聘详情" onClose={()=>setDetail(null)}>{detail&&<>
      <h3>{detail.position_title}</h3><p>应聘状态：{detail.status_label}</p><p>投递日期：{businessDate(new Date(detail.created_at))}</p>
      <p>本职位第 {detail.attempt_no} 次投递</p>{detail.paused&&<p>其他职位面试期间暂停推进</p>}
      {error&&<Alert type="error" title={error}/>} {withdrawButton(detail)}
    </>}</Drawer>
  </>
}

export function CareersApp(){
  const media="(min-width: 761px)"
  const [desktop,setDesktop]=useState(()=>window.matchMedia(media).matches)
  useEffect(()=>{const m=window.matchMedia(media),sync=()=>setDesktop(m.matches);m.addEventListener("change",sync);return ()=>m.removeEventListener("change",sync)},[])
  const [token,setToken]=useState(()=>sessionStorage.getItem(sessionKey)??""),[tab,setTab]=useState("home")
  const [historyOpen,setHistoryOpen]=useState(false),[batch,setBatch]=useState(""),[search,setSearch]=useState<{q:string;m:SearchMode}>({q:"",m:"keyword"})
  const [loginOpen,setLoginOpen]=useState(false),[loginMode,setLoginMode]=useState("otp"),[afterLogin,setAfterLogin]=useState("")
  const [securityOpen,setSecurityOpen]=useState(false)
  const pendingAction=useRef<(()=>void)|null>(null)
  const [error,setError]=useState(""),[saving,setSaving]=useState(false)
  const logout=useCallback(()=>{sessionStorage.removeItem(sessionKey);setToken("");setTab("home");setHistoryOpen(false);setSecurityOpen(false);setAfterLogin("");setError("")},[])
  const expired=useCallback(()=>{logout();setLoginOpen(true);setError("登录已失效，请重新验证演示账号。")},[logout])
  const signOut=()=>{logout();void portalApi.logout(token).catch(()=>{})}
  const inbox=useInbox(token,tab==="messages",expired)
  const showLogin=(next="")=>{setAfterLogin(next);setLoginOpen(true);setError("")}
  const nav=(key:string)=>{if(!token&&["me","messages","history"].includes(key)){showLogin(key);return}setTab(key);setHistoryOpen(key==="history");setSearch({q:"",m:"keyword"});inbox.clearToast();if(key==="history"&&desktop)requestAnimationFrame(()=>document.getElementById("pc-history")?.scrollIntoView());else window.scrollTo?.({top:0})}
  const login=async(values:{phone:string;code:string;password:string})=>{
    setSaving(true);setError("")
    try{const session=loginMode==="otp"?await portalApi.login(values.phone,values.code):await portalApi.passwordLogin(values.phone,values.password);sessionStorage.setItem(sessionKey,session.token);setToken(session.token);setLoginOpen(false);if(afterLogin){setTab(afterLogin);setHistoryOpen(afterLogin==="history");if(afterLogin==="history"&&desktop)requestAnimationFrame(()=>document.getElementById("pc-history")?.scrollIntoView())}pendingAction.current?.();pendingAction.current=null}
    catch(e){setError(errorText(e))}finally{setSaving(false)}
  }
  const mobilePage=tab==="history"?"me":["messages","me"].includes(tab)?tab:"jobs"
  const page=desktop?(tab==="jobs"?"social":tab==="history"?"me":tab):mobilePage
  const access={token,onExpired:expired}
  return <main className={`careers page-${page} `+(desktop?"pc-careers ":"")+(page==="me"?"profile-page ":"")+(token?"signed-in":"signed-out")}><header className="careers-header">
    <div className="portal-wordmark"><span className="brand-stroke"/>COREHR <span>/</span> CAREERS</div>
    {/* PC 画板固定四项主导航；站内信与退出从账号菜单进入，手机保留消息底栏。 */}
    {desktop?<nav className="pc-nav" aria-label="主导航">{[["home","首页"],["social","社会招聘"],["campus","校园招聘"],["me","个人中心"]].map(([id,label])=><button key={id} aria-current={(page===id||id==="campus"&&page==="batch")?"page":undefined} onClick={()=>nav(id)}>{label}</button>)}</nav>:
      <nav className="portal-nav" aria-label="候选人导航">{([["jobs","职位列表"],["messages","消息"],["me","我的"]] as const).map(([key,label])=><button key={key} aria-current={mobilePage===key?"page":undefined} onClick={()=>nav(key)}>
      <span className="nav-glyph"><PortalIcon name={key}/>{key==="messages"&&!!inbox.data?.unread_count&&<i aria-label={inbox.data.unread_count+"条未读"}/>}</span>{label}</button>)}</nav>}
    {token?<Dropdown trigger={["click"]} placement="bottomRight" autoFocus menu={{items:[
      {key:"me",label:"个人中心"},...(desktop?[{key:"messages",label:inbox.data?.unread_count?`我的消息（${inbox.data.unread_count} 条未读）`:"我的消息"}]:[{key:"security",label:"账号安全"}]),{type:"divider"},{key:"logout",label:"退出登录"},
    ],onClick:({key})=>key==="logout"?signOut():key==="security"?setSecurityOpen(true):nav(key)}}>
      <button className="account-menu-trigger" aria-label="账号菜单" aria-haspopup="menu"><PortalIcon name="me"/>{desktop&&!!inbox.data?.unread_count&&<i className="account-unread" aria-label={inbox.data.unread_count+" 条未读消息"}/>}</button>
    </Dropdown>:<Button type="primary" onClick={()=>showLogin()}>登录</Button>}</header>
    {loginOpen&&<Modal open title="候选人登录" footer={null} onCancel={()=>{if(!saving){pendingAction.current=null;setLoginOpen(false)}}}>
      <Tabs activeKey={loginMode} onChange={setLoginMode} items={[{key:"otp",label:"验证码登录"},{key:"password",label:"密码登录"}]}/>
      {error&&<Alert showIcon type="error" title={error}/>}
      <Form layout="vertical" onFinish={login} requiredMark={false}>
        <Form.Item name="phone" label="演示手机号" rules={[{required:true,message:"请输入演示手机号"},{pattern:/^(000\d{8}|1[3-9]\d{9})$/,message:"请输入有效的 11 位手机号"}]}><Input autoComplete="tel" inputMode="tel" maxLength={11}/></Form.Item>
        {loginMode==="otp"?<Form.Item name="code" label="演示验证码" rules={[{required:true,message:"请输入验证码"}]}><Input.Password autoComplete="one-time-code" maxLength={128}/></Form.Item>:
        <Form.Item name="password" label="登录密码" rules={[{required:true,message:"请输入密码"}]}><Input.Password autoComplete="current-password" maxLength={128}/></Form.Item>}
        <Button block htmlType="submit" type="primary" loading={saving}>验证并登录</Button>
      </Form></Modal>}
    <div className="portal-content">
      {!desktop&&<header className="page-heading"><div className="portal-kicker"><span className="brand-stroke"/>COREHR / {page==="messages"?"INBOX":page==="me"?"PROFILE":"CAREERS"}</div><h1>{page==="jobs"?"发现职位":page==="messages"?"消息":historyOpen?"我的应聘记录":"我的"}</h1></header>}
      {inbox.toast&&<Alert type="info" title={inbox.toast} action={<Button onClick={()=>nav("messages")}>查看</Button>}/>}
      {page==="home"?<CareersLanding {...access} onSearch={(q,m)=>{nav(q?"results":"social");setSearch({q,m})}} onCampus={()=>nav("campus")}/>:
      page==="campus"?<CampusLanding {...access} onBatch={v=>{setBatch(v);nav("batch")}}/>:
      ["social","results","batch","jobs"].includes(page)?<Jobs key={page+":"+batch} {...access} onLogin={resume=>{pendingAction.current=resume;showLogin()}} onProfile={()=>nav("me")} onProgress={inbox.refresh} channel={desktop?(page==="batch"?"CAMPUS":page==="results"?"ALL":"SOCIAL_CHANNEL"):undefined} initialQuery={search.q} initialMode={search.m} initialBatch={page==="batch"?batch:""} onBack={page==="batch"?()=>nav("campus"):undefined}/>:
      page==="messages"&&token?<><h2 className="pc-only">我的消息</h2><Inbox inbox={inbox}/></>:
      token&&<>{desktop&&<header className="pc-page-title"><h1>个人中心</h1><p>管理你的简历、查看应聘进度与投递记录</p></header>}
       {(!historyOpen||desktop)&&<div className={desktop?"pc-profile-grid":""}><div className={desktop?"pc-profile-rail":undefined}><CandidateProfile {...access} desktop={desktop} onApplications={()=>setHistoryOpen(true)}/>{desktop&&<CandidateAccountPanel {...access}/>}</div>
       {desktop&&<section id="pc-history" aria-label="应聘情况"><MyApplications {...access} onProgress={inbox.refresh} overview/></section>}</div>}
       {!desktop&&historyOpen&&<><Button onClick={()=>setHistoryOpen(false)}>返回我的</Button><MyApplications {...access} onProgress={inbox.refresh}/></>}</>}
    </div>{desktop&&<SiteFooter go={nav}/>}
    {token&&!desktop&&securityOpen&&<Drawer open title="账号设置" onClose={()=>setSecurityOpen(false)}><CandidateAccountPanel {...access}/></Drawer>}</main>
}
