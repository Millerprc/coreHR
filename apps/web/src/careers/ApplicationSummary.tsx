// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import "./history.css"

// 只在已知推进阶段显示进度，已结束和未知状态不推断曾通过哪些环节。
export function ApplicationStage({status,label,paused}:{status:string;label:string;paused:boolean}){
  const step=({active:1,screening:2,interview:3,offer:4,pending_onboarding:5} as Record<string,number>)[status]
  return <div className="pc-stage">{step&&<span className="pc-stage-track" aria-hidden="true">{[1,2,3,4,5].map(n=><i key={n} className={n<=step?"complete":undefined}/>)}</span>}
    <span>{label}{paused?" · 暂停推进":""}</span></div>
}

export function ApplicationSummary({counts}:{counts?:Record<string,number>}){
  // 汇总取全部应聘的服务端计数，不能把当前筛选或单页条数当作累计投递。
  return <section className="pc-history-panel" aria-label="应聘概览"><h2>应聘概览</h2><dl className="pc-history-stats">
    {Object.entries({total:"累计投递",interview:"面试中",passed:"已通过",ended:"已结束"}).map(([k,title])=>
      <div key={k}><dt>{title}</dt><dd>{counts?.[k]??"—"}</dd></div>)}
  </dl></section>
}
