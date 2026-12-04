// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import type { Page } from "../workforce/types"


export type LifecyclePage<T> = Page<T>


export interface WorkflowDefinition {
  readonly id: string
  readonly code: string
  readonly name: string
  readonly category: string
  readonly status: string
  readonly active_version: number | null
  readonly description: string | null
  readonly created_at: string
  readonly updated_at: string
}


export interface WorkflowTask {
  readonly id: string
  readonly workflow_instance_id: string
  readonly node_code: string
  readonly sign_mode: "all" | "any"
  readonly assignee_type: string
  readonly assignee_ref: string
  readonly status: string
  readonly decision: string | null
  readonly comment: string | null
  readonly decided_by: string | null
  readonly decided_at: string | null
}


export interface WorkflowInstance {
  readonly id: string
  readonly instance_number: string
  readonly workflow_version_id: string
  readonly business_object_type: string
  readonly business_object_id: string
  readonly status: string
  readonly current_node_code: string | null
  readonly started_by: string | null
  readonly started_at: string
  readonly completed_at: string | null
  readonly context: Record<string, unknown>
}


export interface Candidate {
  readonly id: string
  readonly candidate_number: string
  readonly display_name: string
  readonly contact_payload: Record<string, unknown>
  readonly status: "active" | "converted" | "inactive"
  readonly linked_person_id: string | null
  readonly created_at: string
  readonly updated_at: string
}


export interface JobApplication {
  readonly has_resume_file?: boolean
  readonly paused?: boolean
  readonly stage_label?: string | null
  readonly attempt_no?: number
  readonly id: string
  readonly candidate_id: string
  readonly recruitment_request_id: string
  readonly status: string
  readonly current_stage: string | null
  readonly offer_payload: Record<string, unknown>
}

export type ApplicationGroup = "all" | "active" | "screening" | "interview" | "offer" | "hired" | "ended"
export interface ApplicationRow extends JobApplication {
  readonly candidate_name: string
  readonly job_title: string | null
  readonly organization_name: string | null
  readonly request_number: string
  readonly applied_at: string
  readonly is_legacy_request: boolean
}


export interface ApplicationHireConversion {
  readonly id: string
  readonly application_id: string
  readonly candidate_id: string
  readonly person_id: string
  readonly employment_id: string
  readonly assignment_id: string
  readonly idempotency_key: string
  readonly planned_start_date: string
  readonly employee_type_code: string
  readonly converted_by: string
  readonly converted_at: string
  readonly created_at: string
  readonly updated_at: string
}


export interface ContractRecord {
  readonly id: string
  readonly person_id: string
  readonly employment_id: string | null
  readonly agreement_relationship_id: string | null
  readonly predecessor_contract_id: string | null
  readonly contract_type_code: string
  readonly contract_number: string
  readonly legal_entity_id: string | null
  readonly signed_on: string | null
  readonly effective_from: string
  readonly effective_to: string | null
  readonly expiry_notice_days: number
  readonly version: number
  readonly status: string
  readonly metadata_payload: Record<string, unknown>
}


export interface ContractExpiryAlert {
  readonly contract_id: string
  readonly contract_number: string
  readonly person_id: string
  readonly effective_to: string
  readonly expiry_notice_days: number
  readonly days_remaining: number
  readonly status: string
}


export interface HrEvent {
  readonly id: string
  readonly event_number: string
  readonly event_type: string
  readonly object_type: string
  readonly object_id: string
  readonly effective_date: string
  readonly status: string
  readonly source: string
  readonly reason: string
  readonly before_payload: Record<string, unknown>
  readonly planned_payload: Record<string, unknown>
  readonly actual_payload: Record<string, unknown>
  readonly workflow_instance_id: string | null
  readonly related_event_id: string | null
  readonly attempts: number
  readonly last_error: string | null
  readonly executed_at: string | null
  readonly version: number
}
