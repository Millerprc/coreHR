// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { Button, Descriptions, Drawer, Space, Table, Tag, Typography } from "antd"
import type { ReactNode } from "react"
import type { ApplicationGroup, ApplicationRow } from "./types"
import { screeningUrl } from "../../navigation"
import "./ApplicationLedger.css"

const groups: Record<ApplicationGroup, string> = {
  all: "全部", active: "已投递", screening: "简历评估中", interview: "安排面试",
  offer: "Offer 环节", hired: "待入职", ended: "已结束",
}
const ended: Record<string,string> = {rejected:"未通过", withdrawn:"已撤回", offer_declined:"已拒绝 Offer"}
const colors: Record<string,string> = {active:"blue",screening:"cyan",interview:"geekblue",offer:"gold",hired:"green"}
const dateTime = new Intl.DateTimeFormat("sv-SE", {timeZone:"Asia/Shanghai",year:"numeric",month:"2-digit",
  day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"})
function timestamp(value: string) {
  const ms = Date.parse(value)
  return Number.isFinite(ms) ? dateTime.format(ms) : "—"
}
function stage(row: ApplicationRow) {
  return <Space size={4} orientation="vertical">
    <Tag color={colors[row.status]}>{ended[row.status] ? groups.ended : groups[row.status as ApplicationGroup] ?? row.stage_label ?? row.status}</Tag>
    {ended[row.status] && <Typography.Text type="secondary">{ended[row.status]}</Typography.Text>}
    {row.paused && <Tag color="orange">暂停推进</Tag>}
  </Space>
}
export const pageSize = 10
interface Props {
  group: ApplicationGroup; page: number; total: number; rows: readonly ApplicationRow[]; loading: boolean
  counts: Record<ApplicationGroup, number> | null
  showStageFilters: boolean
  select: (group: ApplicationGroup) => void; paginate: (page: number) => void; open: (row: ApplicationRow) => void
}
export function ApplicationLedger({group,page,total,rows,loading,counts,showStageFilters,select,paginate,open}: Props) {
  // ATS 应聘记录：环节数来自服务端的全量投递记录，不能对本页或候选人去重计数。
  return <>
    {showStageFilters && <div className="ats-stage-cards" role="group" aria-label="按应聘环节筛选">
      {(Object.keys(groups) as ApplicationGroup[]).map(key=><Button key={key} aria-pressed={key===group}
        onClick={()=>select(key)}><span>{groups[key]}</span><strong>{counts?.[key] ?? "—"}</strong></Button>)}
    </div>}
    <section className="ats-application-sheet" aria-label="投递明细">
      <header><Space><Typography.Title level={5}>{group==="all"?"全部投递":groups[group]}</Typography.Title>
        <Typography.Text type="secondary">{loading?"加载中":`${total} 条记录`}</Typography.Text></Space>
        <Typography.Text type="secondary">按投递时间倒序 · UTC+8</Typography.Text></header>
      <Table size="small" rowKey="id" loading={loading} dataSource={rows} scroll={{x:930}}
        pagination={{current:page,pageSize,total,showSizeChanger:false,onChange:paginate}}
        columns={[
          {title:"候选人",dataIndex:"candidate_name",render:(name,r)=><a href={screeningUrl(r.id)} target="_blank" rel="opener"
            title="在新标签页查看本次投递简历及评估">{name}</a>},
          {title:"投递时间",dataIndex:"applied_at",render:timestamp},
          {title:"投递职位",dataIndex:"job_title",render:v=>v??"—"},
          {title:"招聘部门",dataIndex:"organization_name",render:v=>v??"—"},
          {title:"当前环节",render:(_,r)=>stage(r)},
          {title:"投递次数",render:(_,r)=>r.attempt_no?`第 ${r.attempt_no} 次`:"—"},
          {title:"操作",render:(_,r)=><Button type="link" size="small" onClick={()=>open(r)}>查看详情</Button>},
        ]}/>
    </section>
  </>
}
export function ApplicationDetail({row,close,actions}:{row:ApplicationRow|null;close:()=>void;actions:ReactNode}) {
  if (!row) return null
  return <Drawer title="应聘详情" open onClose={close} size="large">
    <Descriptions column={1} items={[
      ["候选人",row.candidate_name],["投递职位",row.job_title],["招聘部门",row.organization_name],
      ["招聘需求",row.request_number],["投递时间（UTC+8）",timestamp(row.applied_at)],
      ["投递次数",row.attempt_no?`第 ${row.attempt_no} 次`:null],["当前环节",stage(row)],
    ].map(([label,value],i)=>({key:i,label,children:value??"—"}))}/>
    {actions}
  </Drawer>
}
