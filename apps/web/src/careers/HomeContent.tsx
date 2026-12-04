// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { useState } from "react"
import type { HomeItem } from "./portalApi"

// 首页投放由后台按频道、批次和上海日期筛选。正文作为纯文本，图片不请求第三方站点。
function MoreLink({url}:{url:string|null}){
  if(!url||!/^https:\/\//i.test(url))return null
  return <a href={url} target="_blank" rel="noopener noreferrer">查看详情（新窗口）</a>
}
export function HomeBanners({items}:{items:HomeItem[]}){
  const [index,setIndex]=useState(0)
  const active=index<items.length?index:0
  const item=items[active]
  if(!item)return null
  const image=item.desktop_image||item.mobile_image
  return <section className="home-banner" aria-label="招聘活动">
    {image&&<picture>{item.mobile_image&&<source media="(max-width:700px)" srcSet={item.mobile_image}/>}<img alt="" src={image}/></picture>}
    <div className="home-banner-copy"><small>招聘活动</small><h2>{item.title}</h2>{item.body&&<p>{item.body}</p>}<MoreLink url={item.link_url}/>
    {items.length>1&&<div className="home-banner-nav"><button aria-label="上一个活动" onClick={()=>setIndex((active+items.length-1)%items.length)}>‹</button><span aria-live="polite">{active+1} / {items.length}</span><button aria-label="下一个活动" onClick={()=>setIndex((active+1)%items.length)}>›</button></div>}</div>
  </section>
}
export function HomeNotes({items}:{items:HomeItem[]}){
  return <>{(["notice","faq"] as const).map(kind=>{
    const group=items.filter(i=>i.kind===kind)
    if(!group.length)return null
    const entry=(item:HomeItem)=><details key={item.id}><summary>{item.title}</summary><p>{item.body}</p><MoreLink url={item.link_url}/></details>
    return <section key={kind} className="home-notes"><h2>{kind==="notice"?"招聘公告":"常见问题"}</h2>
      {group.slice(0,3).map(entry)}{group.length>3&&<details><summary>查看更多{kind==="notice"?"公告":"问题"}（{group.length-3}）</summary>{group.slice(3).map(entry)}</details>}</section>
  })}</>
}
