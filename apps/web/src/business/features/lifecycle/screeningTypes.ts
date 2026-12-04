// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import type { Legacy, Resume } from "../../../careers/ResumeFields"

export interface Assessment {
  skill_score: number | null
  skill_notes: string | null
  management_score: number | null
  management_notes: string | null
  salary_min_k: number | null
  salary_max_k: number | null
  level_code: string | null
  remarks: string | null
  match_result: "matched" | "unmatched" | "undecided" | null
}
export type SavedAssessment = Assessment & {status: "draft" | "submitted"}
export interface Screening {
  application_id: string
  candidate_name: string
  job_title: string | null
  applied_at: string
  attempt_no?: number | null
  application_status: string
  resume: {kind: "online" | "file" | "missing"; name: string | null; online: Resume | Legacy | null}
  reviewers: {person_id:string; name:string; roles:("leader"|"hrg")[]; status:"pending"|"draft"|"submitted"; is_self?:boolean}[]
  can_edit: boolean
  own_review: SavedAssessment | null
  levels: {code:string;name:string}[]
}
