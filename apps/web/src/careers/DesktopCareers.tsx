// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { useCallback, useEffect, useState } from "react"
import { Alert, Button, Empty, Input, Segmented, Spin } from "antd"
import { portalApi, PortalError } from "./portalApi"
import { HomeBanners, HomeNotes } from "./HomeContent"
import heroPhoto from "./art/qCmeT.webp"
import campusPhoto from "./art/BvFSn.webp"
import engineeringPhoto from "./art/b77axC.webp"
import productPhoto from "./art/lMery.webp"
import deliveryPhoto from "./art/OhLdb.webp"
import businessPhoto from "./art/eJLUw.webp"
import "./pc-public.css"

export type SearchMode="keyword"|"natural"
function usePublic<T>(get:()=>Promise<T>,expired:()=>void){
  const [data,setData]=useState<T>(),[error,setError]=useState(""),[rev,setRev]=useState(0)
  useEffect(()=>{let live=true;setError("");setData(undefined)
    get().then(v=>{if(live)setData(v)}).catch(e=>{if(!live)return;if(e instanceof PortalError&&e.status===401)expired();else setError("加载失败，请稍后重试。")})
    return ()=>{live=false}
  },[get,rev,expired])
  return {data,feedback:error?<Alert title={error} action={<Button onClick={()=>setRev(v=>v+1)}>重试</Button>}/>:data?null:<Spin/>}
}
export function CareersLanding({token,onExpired,onSearch}:{token:string;onExpired:()=>void;onSearch:(q:string,m:SearchMode)=>void;onCampus:()=>void}){
  const [query,setQuery]=useState(""),[mode,setMode]=useState<SearchMode>("keyword")
  const stats=usePublic(useCallback(()=>portalApi.discovery(token),[token]),onExpired)
  const home=usePublic(useCallback(()=>portalApi.homeContent(token,false,""),[token]),onExpired)
  // PC-CAREERS 使用原稿摄影与四项指标；未开放的统计不复用设计稿示例数。
  return <div className="pc-landing"><section className="pc-intro"><div className="pc-home-banner"><div><span className="pc-eyebrow">COREHR TALENT PLATFORM</span>
    <h1>和优秀的人一起，做有价值的事</h1><p>COREHR 人才招聘平台 · 社会招聘与校园招聘统一入口</p>
    {/* 候选人首页首屏仅展示可投职位和覆盖城市。 */}
    <div className="pc-hero-stats">{[["开放职位",stats.data?.open_jobs],["覆盖城市",stats.data?.cities]].map(([label,value])=><div key={label}><b>{value??"—"}</b><small>{label}</small></div>)}</div></div><img src={heroPhoto} alt=""/></div>
    <form className="pc-search-box" onSubmit={e=>{e.preventDefault();onSearch(query.trim(),mode)}}>
      <Segmented aria-label="首页搜索方式" value={mode} onChange={v=>setMode(v as SearchMode)} options={[{label:"关键字",value:"keyword"},{label:"自然语言",value:"natural"}]}/>
      <div><Input aria-label="职位关键词" maxLength={100} placeholder={mode==="natural"?"例如：想在上海做 Java 开发":"输入职位名称、工作城市或技能"} value={query} onChange={e=>setQuery(e.target.value)}/><Button type="primary" htmlType="submit">搜索职位</Button></div>
    </form><small className="pc-search-tip">ⓘ　自然语言搜索会按你的描述查找可投递的匹配职位</small></section>
    <section className="pc-home-metrics"><header><h2>平台数据</h2><p>实时同步自人力系统，展示当前开放的招聘需求</p></header>{stats.feedback}<div className="pc-stat-row">{[["开放职位",stats.data?.open_jobs],["本月新增",stats.data?.new_this_month],["平均到岗周期",null],["面试通过率",null]].map(([label,value])=><div key={label}><b>{value==null?"—":value+"个"}</b><small>{label}</small></div>)}</div></section>
    <section className="pc-team-section"><header><h2>团队风采</h2><p>来自产品、研发、交付与职能团队的日常</p></header><div className="pc-team-row">{[engineeringPhoto,productPhoto,deliveryPhoto,businessPhoto].map((photo,i)=><article key={photo}><img src={photo} alt=""/><h3>{["研发团队","产品团队","交付团队","职能团队"][i]}</h3><small>团队风采</small></article>)}</div>{!!stats.data?.teams?.length&&<div className="pc-team-index">正在招聘：{stats.data.teams.map(t=><button key={t.name} onClick={()=>onSearch(t.name,"keyword")}>{t.name}</button>)}</div>}</section>
    {home.feedback}{home.data&&<><HomeBanners items={home.data.items.filter(r=>r.kind==="banner")}/><HomeNotes items={home.data.items}/></>}
  </div>
}
export function CampusLanding({token,onExpired,onBatch}:{token:string;onExpired:()=>void;onBatch:(code:string)=>void}){
  const data=usePublic(useCallback(()=>portalApi.batches(token),[token]),onExpired)
  const home=usePublic(useCallback(()=>portalApi.homeContent(token,true,""),[token]),onExpired)
  function guide(){
    const rows=data.data?.items??[]
    if(!rows.length)return
    // 简章随当前有效批次生成，不写入虚构岗位、截止日或用工承诺。
    const body=["COREHR 校招简章","仅列下载时有效的批次，开放职位与截止日期以门户实时信息为准。","",...rows.map(b=>[b.name,b.valid_from+" 至 "+b.valid_to,"开放职位："+(b.open_jobs??"未注明"),"工作城市："+(b.city_names?.join(" / ")||"未注明"),""].join("\r\n"))].join("\r\n")
    const url=URL.createObjectURL(new Blob(["\uFEFF",body],{type:"text/plain;charset=utf-8"}))
    const a=document.createElement("a");a.href=url;a.download="COREHR-校招简章.txt";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <div className="pc-campus"><header className="pc-campus-hero"><div><span className="pc-eyebrow">CAMPUS RECRUITMENT</span><h1>校园招聘</h1><p>探索春季实习与秋季正式岗位，开启你的职业旅程。</p><div className="pc-campus-actions"><Button type="primary" onClick={()=>document.getElementById("pc-batches")?.scrollIntoView({behavior:"smooth"})}>查看有效批次</Button><Button disabled={!data.data?.items?.length} onClick={guide}>下载校招简章</Button></div></div><img src={campusPhoto} alt=""/></header>
    {home.data&&<HomeBanners items={home.data.items.filter(r=>r.kind==="banner")}/>}
    <section id="pc-batches" className="pc-batches"><header><h2>招聘项目</h2><p>选择一个批次进入，查看该批次下的全部职位</p></header>{data.feedback}
      <div className="pc-batch-grid">{data.data?.items.map(b=><article key={b.code}><header><h3>{b.name}</h3><span className="type-chip">进行中</span></header>
        <p>{b.valid_from} 至 {b.valid_to}</p><p>职位：{b.open_jobs??"—"} 个职位</p><p>城市：{b.city_names?.join(" · ")||"未注明"}</p><Button type="primary" onClick={()=>onBatch(b.code)}>进入批次</Button></article>)}</div>
      {data.data?.items.length===0&&<Empty description="暂无有效校招批次"/>}</section>
    {home.feedback}{(["notice","faq"] as const).map(kind=><section key={kind} className={"pc-campus-notes "+kind} id={kind==="faq"?"pc-campus-faq":"pc-campus-notices"}><h2>{kind==="faq"?"常见问题":"校招公告"}</h2>{home.data&&(!home.data.items.some(i=>i.kind===kind)?<p>暂无{kind==="faq"?"常见问题":"校招公告"}</p>:<HomeNotes items={home.data.items.filter(i=>i.kind===kind)}/>)}</section>)}</div>
}
export function SiteFooter({go}:{go:(page:string)=>void}){
  const campusSection=(id:string)=>{go("campus");requestAnimationFrame(()=>document.getElementById(id)?.scrollIntoView())}
  return <footer className="pc-footer"><div className="pc-footer-main"><div className="pc-footer-brand"><b>COREHR / CAREERS</b><p>人才招聘平台 · 社会招聘与校园招聘统一入口</p></div>
    <div className="pc-footer-links"><b>关于我们</b>{["公司简介","发展历程","联系我们"].map(s=><span key={s} title="尚未配置">{s}</span>)}</div>
    <div className="pc-footer-links"><b>候选人服务</b><span title="尚未配置">简历指南</span><button onClick={()=>go("history")}>投递记录</button><span title="尚未配置">隐私政策</span></div>
    <div className="pc-footer-links"><b>帮助中心</b><button onClick={()=>campusSection("pc-campus-faq")}>常见问题</button><button onClick={()=>campusSection("pc-campus-notices")}>校招公告</button><span title="尚未配置">联系我们</span></div></div>
    <div className="pc-footer-bottom"><span>© 2026 COREHR 人才招聘平台</span>{["隐私政策","用户协议","招聘合规"].map(s=><span key={s} title="尚未配置">{s}</span>)}</div></footer>
}
