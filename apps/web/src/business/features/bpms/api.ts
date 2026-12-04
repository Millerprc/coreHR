// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: module API preserves backend revision and idempotency boundaries.
import { apiRequest } from "../../client"
import type { BPMSDefinition } from "./generated"
export interface Version { id: string; code: string; version: number; revision: number; status: string; definition: BPMSDefinition }
// BPMS-SCENARIOS-20261201: backend catalog is the only source of enabled business scenarios.
export interface Scenario { code: BPMSDefinition["adapter"]; name: string; domain: string; description: string; definition: BPMSDefinition }
export interface Task { submission_id: string; task_id: string; node_code: string; status: string }
export interface Submission { id: string; version_id: string; definition: BPMSDefinition; values: Record<string, unknown>; value_labels:Record<string,string>; status: string; business_status?: string; business_effective_date?: string; signature_status?: string; recruitment_change?: { change_reason: string; work_location_names?: string[]; leader_person_names?: string[]; hrg_person_names?: string[]; campus_batch_code?: string | null; target_month?: string | null }; current_node: string | null; tasks: { id: string; node_code: string; assignee_id: string; status: string; decision: string | null }[] }
const root = "/api/v1/bpms"
export const bpmsApi = {
  scenarios: (token: string) => apiRequest<{items: Scenario[]}>(`${root}/scenarios`, token),
  versions: (token: string) => apiRequest<{items: Version[]}>(`${root}/versions`, token),
  create: (token: string, definition: BPMSDefinition) => apiRequest<Version>(`${root}/versions`, token, { method: "POST", body: definition }),
  save: (token: string, version: Version, definition: BPMSDefinition) => apiRequest<Version>(`${root}/versions/${version.id}`, token, { method: "PUT", body: { definition, revision: version.revision } }),
  publish: (token: string, version: Version) => apiRequest<Version>(`${root}/versions/${version.id}/publish`, token, { method: "POST", body: { revision: version.revision } }),
  submit: (token: string, version: Version, values: Record<string, unknown>, idempotency_key: string) => apiRequest<{id:string}>(`${root}/versions/${version.id}/submissions`, token, { method: "POST", body: { values, idempotency_key } }),
  submissions: (token: string) => apiRequest<{items:{id:string;version_id:string}[]}>(`${root}/submissions`, token),
  submission: (token: string, id: string) => apiRequest<Submission>(`${root}/submissions/${id}`, token),
  tasks: (token: string) => apiRequest<{items:Task[]}>(`${root}/tasks`, token),
  decide: (token: string, id: string, task_id: string, decision: "approve"|"reject", comment: string, values: Record<string,unknown>) => apiRequest(`${root}/submissions/${id}/decisions`, token, { method:"POST", body:{task_id,decision,comment,values} }),
}
