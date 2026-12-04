// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { Alert, Button, Empty, Pagination, Skeleton } from "antd"
import { FileUser } from "lucide-react"
import { useEffect, useState } from "react"
import { businessTimestamp } from "../../../shared/businessDate"
import { apiRequest } from "../../client"
import { screeningUrl } from "../../navigation"
import { pageSize } from "./api"

interface AssignedReview {
  application_id: string; candidate_name: string; job_title: string | null; applied_at: string
  review_status: "pending" | "draft" | "submitted"
}
interface ReviewPage { items: AssignedReview[]; total: number }
const statuses = { pending: "待评估", draft: "草稿", submitted: "已提交" }

// ATS：普通评估人只读取服务端按本人分派的记录，不能复用管理员的全量应聘列表。
export function MyScreenings({token}: {token: string}) {
  const [page, setPage] = useState(1)
  const [data, setData] = useState<ReviewPage | null>(null)
  const [error, setError] = useState("")
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const refresh = () => setRevision(v => v + 1)
    window.addEventListener("focus", refresh)
    return () => window.removeEventListener("focus", refresh)
  }, [])
  useEffect(() => {
    const controller = new AbortController()
    setError(""); setData(null)
    apiRequest<ReviewPage>(`/api/v1/lifecycle/resume-screenings/mine?offset=${(page - 1) * pageSize}&limit=${pageSize}`,
      token, {signal: controller.signal}).then(result => {
      if (controller.signal.aborted) return
      const last = Math.max(1, Math.ceil(result.total / pageSize))
      if (page > last) setPage(last)
      else setData(result)
    }).catch(e => { if (!controller.signal.aborted) setError(e instanceof Error ? e.message : "简历筛选任务加载失败") })
    return () => controller.abort()
  }, [page, token, revision])
  if (error) return <Alert type="error" showIcon title={error} action={<Button size="small" onClick={()=>setRevision(v=>v+1)}>重试</Button>} />
  if (!data) return <Skeleton active paragraph={{rows:3}} />
  if (!data.items.length) return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无分配给你的简历筛选任务" />
  return <>
    <ul className="workbench-list">{data.items.map(row => <li key={row.application_id}>
      <span className="workbench-icon" aria-hidden><FileUser size={19}/></span>
      <span className="workbench-copy"><strong>{row.candidate_name}</strong><small>{row.job_title ?? "未记录职位"}</small></span>
      <span className="workbench-kind">{statuses[row.review_status]}</span>
      <time dateTime={row.applied_at}>{businessTimestamp(row.applied_at).slice(0,16)}</time>
      <Button type="link" size="small" href={screeningUrl(row.application_id)} target="_blank" rel="opener"
        aria-label={`查看简历筛选：${row.candidate_name}，${row.job_title ?? "未记录职位"}`}>查看评估</Button>
    </li>)}</ul>
    <div className="workbench-foot"><span>共 {data.total} 项</span><Pagination size="small" current={page} total={data.total}
      pageSize={pageSize} showSizeChanger={false} hideOnSinglePage onChange={setPage}/></div>
  </>
}
