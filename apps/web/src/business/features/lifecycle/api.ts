// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { apiRequest } from "../../client"
import type {
  ApplicationHireConversion,
  ApplicationGroup,
  ApplicationRow,
  Candidate,
  ContractExpiryAlert,
  ContractRecord,
  HrEvent,
  JobApplication,
  LifecyclePage,
  WorkflowDefinition,
  WorkflowInstance,
  WorkflowTask,
} from "./types"


export type LifecycleSection = "onboarding" | "confirmation" | "movement" | "departure" | "contracts"

export const lifecycleApi = {
  definitions: (token: string) =>
    apiRequest<LifecyclePage<WorkflowDefinition>>("/api/v1/workflows/definitions?limit=200&offset=0", token),
  createDefinition: (token: string, body: unknown) =>
    apiRequest<WorkflowDefinition>("/api/v1/workflows/definitions", token, { method: "POST", body }),
  publishDefinition: (token: string, definitionId: string) =>
    apiRequest(`/api/v1/lifecycle/workflows/${definitionId}/publish`, token, { method: "POST" }),
  instances: (token: string) =>
    apiRequest<LifecyclePage<WorkflowInstance>>("/api/v1/lifecycle/workflow-instances?limit=200&offset=0", token),
  startWorkflow: (token: string, body: unknown) =>
    apiRequest<WorkflowInstance>("/api/v1/lifecycle/workflow-instances", token, { method: "POST", body }),
  tasks: (token: string) =>
    apiRequest<LifecyclePage<WorkflowTask>>("/api/v1/lifecycle/workflow-tasks?limit=200&offset=0", token),
  decideTask: (token: string, taskId: string, body: unknown) =>
    apiRequest<WorkflowTask>(`/api/v1/lifecycle/workflow-tasks/${taskId}/decision`, token, { method: "POST", body }),
  candidates: (token: string) =>
    apiRequest<LifecyclePage<Candidate>>("/api/v1/lifecycle/candidates?limit=200&offset=0", token),
  createCandidate: (token: string, body: unknown) =>
    apiRequest<Candidate>("/api/v1/lifecycle/candidates", token, { method: "POST", body }),
  updateCandidate: (token: string, candidateId: string, body: unknown) =>
    apiRequest<Candidate>(`/api/v1/lifecycle/candidates/${candidateId}`, token, { method: "PATCH", body }),
  applications: (token: string, stage: ApplicationGroup, page: number, limit: number) =>
    apiRequest<LifecyclePage<ApplicationRow> & {stage_counts: Record<ApplicationGroup, number>}>(
      `/api/v1/lifecycle/applications?stage_group=${stage}&limit=${limit}&offset=${(page-1)*limit}`, token),
  createApplication: (token: string, body: unknown) =>
    apiRequest<JobApplication>("/api/v1/lifecycle/applications", token, { method: "POST", body }),
  updateApplication: (token: string, applicationId: string, body: unknown) =>
    apiRequest<JobApplication>(`/api/v1/lifecycle/applications/${applicationId}`, token, { method: "PATCH", body }),
  hireApplication: (token: string, applicationId: string, body: unknown) =>
    apiRequest<ApplicationHireConversion>(`/api/v1/lifecycle/applications/${applicationId}/hire`, token, {
      method: "POST",
      body,
    }),
  contracts: (token: string) =>
    apiRequest<LifecyclePage<ContractRecord>>("/api/v1/lifecycle/contracts?limit=200&offset=0", token),
  createContract: (token: string, body: unknown) =>
    apiRequest<ContractRecord>("/api/v1/lifecycle/contracts", token, { method: "POST", body }),
  contractExpiryAlerts: (token: string, daysAhead = 90) =>
    apiRequest<{ readonly items: readonly ContractExpiryAlert[]; readonly total: number }>(
      `/api/v1/lifecycle/contracts/expiry-alerts?days_ahead=${daysAhead}`,
      token,
    ),
  createContractAction: (token: string, contractId: string, body: unknown) =>
    apiRequest<HrEvent>(`/api/v1/lifecycle/contracts/${contractId}/actions`, token, { method: "POST", body }),
  processContractStatuses: (token: string) =>
    apiRequest<{ readonly processed_ids: readonly string[] }>(
      "/api/v1/lifecycle/contracts/process-statuses",
      token,
      { method: "POST", body: {} },
    ),
  hrEvents: (token: string, section: LifecycleSection, limit: number, offset: number) =>
    apiRequest<LifecyclePage<HrEvent>>(`/api/v1/lifecycle/hr-events?section=${section}&limit=${limit}&offset=${offset}`, token),
  createHrEvent: (token: string, body: unknown) =>
    apiRequest<HrEvent>("/api/v1/lifecycle/hr-events", token, { method: "POST", body }),
  processHrEvents: (token: string, section: LifecycleSection) =>
    apiRequest<{ processed_ids: string[]; failed: { event_id: string; error: string }[] }>(
      `/api/v1/lifecycle/hr-events/process?section=${section}`, token, { method: "POST", body: {} }),
  rollbackHrEvent: (token: string, eventId: string, body: unknown) =>
    apiRequest<HrEvent>(`/api/v1/lifecycle/hr-events/${eventId}/rollback`, token, { method: "POST", body }),
}
