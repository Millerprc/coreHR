// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { apiRequest } from "../../client"

export type InboxView = "all" | "tasks" | "unread" | "applications"
export interface InboxItem {
  id: string; kind: "bpms" | "legacy" | "message" | "application"; title: string; subtitle: string | null
  received_at: string; task_id: string | null; submission_id: string | null
  message_id: string | null; read_at: string | null; body: string | null
}
export interface InboxPage {
  items: InboxItem[]; total: number; task_count: number; unread_count: number; limit: number; offset: number
}
// PLT-HOME: 本人、可见性和跨来源倒序都由服务端确定，首页只读当前一页。
export const pageSize = 20
// SIDEBAR-INBOX：复用工作台按人统计的口径；仅取最小任务页，不下载消息正文或整页记录。
export function fetchInboxCounts(token: string) {
  return apiRequest<Pick<InboxPage, "task_count" | "unread_count">>("/api/v1/workbench/inbox?view=tasks&limit=1&offset=0", token)
}
export function fetchInbox(token: string, view: InboxView, page: number) {
  return apiRequest<InboxPage>(`/api/v1/workbench/inbox?view=${view}&limit=${pageSize}&offset=${(page-1)*pageSize}`, token)
}
