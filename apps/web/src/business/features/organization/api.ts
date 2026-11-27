// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { ApiClientError, apiRequest } from "../../client"
import type {
  BpMembership,
  CostAllocation,
  CostCenter,
  DirectoryOption,
  Organization,
  OrganizationEvent,
  OrganizationRelations,
  OrganizationTreeNode,
  OrganizationType,
  PageResponse,
  RevenueAggregation,
  RevenueTarget,
} from "./types"


export function command(expectedVersion: number, changeReason: string) {
  return {
    expected_version: expectedVersion,
    idempotency_key: crypto.randomUUID(),
    change_reason: changeReason,
  }
}

// 2026-11-18：原位编辑需要完整法人/花名册选项，不能截断为前200条。
export async function organizationDirectory(token: string, resource: "persons" | "legal-entities") {
  const items: DirectoryOption[] = []
  for (let offset = 0; ; offset += 200) {
    const page = await apiRequest<PageResponse<DirectoryOption>>(
      `/api/v1/workforce/${resource}?limit=200&offset=${offset}`, token,
    )
    items.push(...page.items)
    if (items.length >= page.total || page.items.length === 0) return items
  }
}


export const organizationApi = {
  // ORG-SORT-20261119：同级顺序为全局即时展示配置，不创建人事生效版本。
  reorderSiblings: (token: string, parentId: string, organizationIds: string[]) =>
    apiRequest("/api/v1/organizations/sibling-order", token, { method: "PUT",
      body: { parent_organization_id: parentId, organization_ids: organizationIds } }),
  types: (token: string) =>
    apiRequest<readonly OrganizationType[]>("/api/v1/organization-types", token),
  createType: (token: string, body: unknown) =>
    apiRequest<OrganizationType>("/api/v1/organization-types", token, { method: "POST", body }),
  updateType: (token: string, id: string, body: unknown) =>
    apiRequest<OrganizationType>(`/api/v1/organization-types/${id}`, token, { method: "PATCH", body }),
  // Requirement: D-103 — 组织树支持按生效日期读取历史时点；
  // 不传 as_of 时后端返回当前树，响应结构与既有调用方一致。
  tree: (token: string, asOf?: string) =>
    apiRequest<readonly OrganizationTreeNode[]>(
      asOf
        ? `/api/v1/organizations/tree?as_of=${encodeURIComponent(asOf)}`
        : "/api/v1/organizations/tree",
      token,
    ),
  organization: (token: string, id: string, effectiveAt: string) =>
    apiRequest<Organization>(
      `/api/v1/organizations/${id}?effective_at=${encodeURIComponent(effectiveAt)}`,
      token,
    ),
  events: (token: string, id: string, limit: number, offset: number) =>
    apiRequest<PageResponse<OrganizationEvent>>(
      `/api/v1/organizations/${id}/events?limit=${limit}&offset=${offset}`,
      token,
    ),
  createOrganization: (token: string, body: unknown) =>
    apiRequest<Organization>("/api/v1/organizations", token, { method: "POST", body }),
  scheduleVersion: (token: string, id: string, body: unknown) =>
    apiRequest(`/api/v1/organizations/${id}/versions`, token, { method: "POST", body }),
  correctVersion: (token: string, id: string, body: unknown) =>
    apiRequest(`/api/v1/organizations/${id}/corrections`, token, { method: "POST", body }),
  editEvent: (token: string, id: string, body: unknown) =>
    apiRequest(`/api/v1/organization-events/${id}`, token, { method: "PATCH", body }),
  cancelEvent: (token: string, id: string, body: unknown) =>
    apiRequest(`/api/v1/organization-events/${id}/cancel`, token, { method: "POST", body }),
  relations: (token: string, id: string, effectiveAt: string) =>
    apiRequest<OrganizationRelations>(
      `/api/v1/organizations/${id}/relations?effective_at=${encodeURIComponent(effectiveAt)}`,
      token,
    ),
  setLegalEntities: (token: string, id: string, body: unknown) =>
    apiRequest(`/api/v1/organizations/${id}/legal-entities`, token, { method: "PUT", body }),
  setLeaders: (token: string, id: string, body: unknown) =>
    apiRequest(`/api/v1/organizations/${id}/leaders`, token, { method: "PUT", body }),
  createBpMembership: (token: string, body: unknown) =>
    apiRequest<BpMembership>("/api/v1/bp-memberships", token, { method: "POST", body }),
  bpMembership: (token: string, id: string) =>
    apiRequest<BpMembership>(`/api/v1/bp-memberships/${id}`, token),
  setBpScopes: (token: string, id: string, body: unknown) =>
    apiRequest<BpMembership>(`/api/v1/bp-memberships/${id}/service-scopes`, token, {
      method: "PUT",
      body,
    }),
  costCenters: (token: string) =>
    apiRequest<readonly CostCenter[]>("/api/v1/cost-centers", token),
  createCostCenter: (token: string, body: unknown) =>
    apiRequest<CostCenter>("/api/v1/cost-centers", token, { method: "POST", body }),
  editCostCenter: (token: string, id: string, body: unknown) =>
    apiRequest<CostCenter>(`/api/v1/cost-centers/${id}`, token, { method: "PATCH", body }),
  allocation: async (token: string, id: string, effectiveAt: string) => {
    try {
      return await apiRequest<CostAllocation>(
        `/api/v1/organizations/${id}/cost-allocation?effective_at=${encodeURIComponent(effectiveAt)}`,
        token,
      )
    } catch (caught) {
      if (caught instanceof ApiClientError && caught.status === 404) return null
      throw caught
    }
  },
  setAllocation: (token: string, id: string, body: unknown) =>
    apiRequest<CostAllocation>(`/api/v1/organizations/${id}/cost-allocation`, token, {
      method: "PUT",
      body,
    }),
  revenue: (token: string, id: string, year: number, descendants: boolean) =>
    apiRequest<RevenueAggregation>(
      `/api/v1/organizations/${id}/revenue-targets?year=${year}&include_descendants=${descendants}`,
      token,
    ),
  setRevenue: (token: string, id: string, year: number, currency: string, body: unknown) =>
    apiRequest<RevenueTarget>(
      `/api/v1/organizations/${id}/revenue-targets/${year}/${currency}`,
      token,
      { method: "PUT", body },
    ),
  legalEntities: (token: string) =>
    apiRequest<PageResponse<DirectoryOption>>(
      "/api/v1/workforce/legal-entities?limit=200&offset=0",
      token,
    ),
  persons: (token: string) =>
    apiRequest<PageResponse<DirectoryOption>>(
      "/api/v1/workforce/persons?limit=200&offset=0",
      token,
    ),
}
