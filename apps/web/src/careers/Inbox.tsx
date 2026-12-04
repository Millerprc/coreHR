// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { businessDate, businessTimestamp } from "../shared/businessDate"
import { Alert, Button, Empty, Pagination, Spin } from "antd"
import { useCallback, useEffect, useRef, useState } from "react"
import { portalApi, PortalError } from "./portalApi"
// 三类装饰图标直接取自手机进度消息画板；业务状态仍以服务端的消息文本为准。
const messageIcons={
  calendar:new URL("./art/inbox-calendar.svg",import.meta.url).href,
  screening:new URL("./art/inbox-screening.svg",import.meta.url).href,
  mail:new URL("./art/inbox-mail.svg",import.meta.url).href,
}

type MessagePage=Awaited<ReturnType<typeof portalApi.messages>>

// 页面可见时轮询进度；角标取服务器的未读总数，不按当前页的条数估算。
export function useInbox(token:string,open:boolean,onExpired:()=>void){
  const [page,setPage]=useState(1),[data,setData]=useState<MessagePage>(),[error,setError]=useState("")
  const [toast,setToast]=useState(""),[generation,bump]=useState(0),[saving,setSaving]=useState(false)
  const latest=useRef<string|null|undefined>(undefined)
  const refresh=useCallback(()=>bump(x=>x+1),[])
  useEffect(()=>{latest.current=undefined;setData(undefined);setPage(1);setToast("");setError("")},[token])
  useEffect(()=>{
    if(!token)return
    let alive=true
    let sequence=0
    async function read(){
      if(document.visibilityState==="hidden")return
      const id=++sequence
      try{
        const response=await portalApi.messages(token,open?page:1,open?12:1)
        if(!alive||id!==sequence)return
        if(!open||page===1){
          const first=response.items[0]
          if(latest.current!==undefined&&first&&!first.read_at&&first.id!==latest.current)
            setToast("新的应聘消息："+first.title)
          latest.current=first?.id??null
        }
        setData(response);setError("")
      }catch(e){if(!alive||id!==sequence)return
        if(e instanceof PortalError&&e.status===401)onExpired()
        else setError(e instanceof Error?e.message:"消息加载失败")
      }
    }
    void read()
    const timer=window.setInterval(()=>void read(),30000)
    document.addEventListener("visibilitychange",read)
    return ()=>{alive=false;clearInterval(timer);document.removeEventListener("visibilitychange",read)}
  },[token,open,page,generation,onExpired])
  async function mark(id?:string){
    setSaving(true)
    try{await portalApi.read(token,id);refresh()}
    catch(e){if(e instanceof PortalError&&e.status===401)onExpired();else setError(e instanceof Error?e.message:"标记已读失败")}
    finally{setSaving(false)}
  }
  function changePage(next:number){setPage(next);setData(undefined)}
  return {page,data,error,toast,clearToast:()=>setToast(""),saving,mark,refresh,changePage}
}
export function Inbox({inbox}:{inbox:ReturnType<typeof useInbox>}){
  const {data,error,page,saving}=inbox
  const fmt=(s:string)=>businessDate(new Date(s))
  const today=businessDate(), yesterday=businessDate(new Date(Date.now() - 86_400_000))
  let last=""
  return <section className="inbox-list" aria-label="应聘进度站内信">
    <div className="inbox-toolbar"><span className="type-chip">{data?`${data.unread_count} 条未读`:"未读消息"}</span><Button type="text" disabled={!data?.unread_count||saving} onClick={()=>void inbox.mark()}>全部标为已读</Button></div>
    {error&&<Alert type="error" title={error} action={<Button onClick={inbox.refresh}>重试</Button>}/>}
    {!error&&!data&&<Spin/>}
    {data?.total===0&&<Empty description="暂无进度消息。应聘进度有变化时，会在这里通知你。"/>}
    {data?.items.map(m=>{
      const date=fmt(m.created_at),group=date!==last;last=date
      return <div key={m.id}>{group&&<h2 className="inbox-date">{date===today?"今天":date===yesterday?"昨天":date}</h2>}
        <article className={"mail-item"+(m.read_at?"":" unread")}><div className="mail-icon"><img alt="" width="20" height="20" src={messageIcons[m.title.includes("面试")?"calendar":/简历|评估/.test(m.title)?"screening":"mail"]}/></div><div className="mail-body">
          <div className="mail-heading"><h3>{m.title}</h3><time dateTime={m.created_at}>{businessTimestamp(m.created_at).slice(11,16)}</time></div>
          <p>{m.position_title}</p><div className="mail-detail">{m.body}</div>
          {/* 手机画板用橙点指示未读，保留可聚焦、可点击的单条标读动作。 */}
          {!m.read_at&&<Button className="mail-read-action" aria-label="标为已读" title="标为已读" size="small" type="link" disabled={saving} onClick={()=>void inbox.mark(m.id)}>标为已读</Button>}
        </div></article></div>
    })}
    {data&&<Pagination current={page} pageSize={12} total={data.total} hideOnSinglePage showSizeChanger={false} onChange={inbox.changePage}/>}
  </section>
}
