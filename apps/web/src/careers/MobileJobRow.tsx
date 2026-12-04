// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。
import { Button, Checkbox } from "antd"
import { businessDate } from "../shared/businessDate"
import { salaryRangeLabel, salaryPeriodLabel } from "../shared/recruitmentSalary"
import type { Opening } from "./portalApi"

type Props={job:Opening;busy:boolean;checked:boolean;onSelect:(checked:boolean)=>void;onOpen:()=>void;onApply:()=>void}
// 手机画板保留三行职位摘要；展开本行操作仍可单投和选择批投，不把真实招聘类型当作用工类型。
export function MobileJobRow({job,busy,checked,onSelect,onOpen,onApply}:Props){
  const date=job.published_at?businessDate(new Date(job.published_at)):null
  const typeLabel:Record<string,string>={CAMPUS:"校园招聘",SOCIAL:"社会招聘",REFERRAL:"内推"}
  const location=[job.work_locations?.map(x=>x.name).join(" / "),job.department].filter(Boolean).join(" · ")
  const salary=salaryRangeLabel(job)
  return <article className="mobile-job-row">
    <div className="careers-card-head"><h3><button className="job-title" onClick={onOpen}>{job.position_title}</button></h3>
      <span className="salary">{salary}{salary!=="—"&&job.salary_period!=="month"&&" / "+salaryPeriodLabel(job.salary_period)}</span></div>
    <div className="job-meta">{location||"招聘部门及工作地未注明"}</div>
    <div className="mobile-job-foot"><span className={"type-chip"+(job.recruitment_type_code==="CAMPUS"?" campus":"")}>{typeLabel[job.recruitment_type_code]??job.recruitment_type_code}</span>
      <details className="mobile-job-actions"><summary aria-label={job.position_title+"的职位操作"}>{checked?"已选择":date===businessDate()?"今天发布":date?date.slice(5,7)+" 月 "+date.slice(8,10)+" 日发布":"职位操作"}</summary>
        <div><Checkbox aria-label={"选择"+job.position_title} checked={checked} disabled={busy} onChange={e=>onSelect(e.target.checked)}>选择批投</Checkbox>
        <Button size="small" onClick={onOpen}>查看详情</Button><Button size="small" disabled={busy} onClick={onApply}>投递职位</Button></div></details></div>
  </article>
}
