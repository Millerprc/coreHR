// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import type { LicenseModuleKey } from "./types"

// LIFECYCLE-NAV-20261201: 生命周期只承载业务台账；流程定义、申请与待办共用流程中心。
export const lifecycleRoutes = [
  { key: "lifecycle-onboarding", section: "onboarding", label: "入职管理" },
  { key: "lifecycle-confirmation", section: "confirmation", label: "转正管理" },
  { key: "lifecycle-movement", section: "movement", label: "调动管理" },
  { key: "lifecycle-departure", section: "departure", label: "离职管理" },
  { key: "lifecycle-contracts", section: "contracts", label: "合同管理" },
] as const

export type WorkspaceKey =
  | "dashboard"
  | "configuration"
  | "organization"
  | "positions"
  | "reporting"
  | "people"
  | "people-configuration"
  | "headcount"
  | "recruitment"
  | "recruitment-configuration"
  | "recruitment-applications"
  | "recruitment-candidates"
  | "recruitment-interviews"
  | "recruitment-offers"
  | (typeof lifecycleRoutes)[number]["key"]
  | "bpms"
  | "attendance"
  | "governance"
  | "accounts"
  | "audit"
  | "license"


export interface WorkspaceDefinition {
  readonly key: WorkspaceKey
  readonly label: string
  /** 平台权限码（单值语义）：控制菜单入口是否可见。 */
  readonly permission?: string
  /**
   * Requirement: D-108 — 受模块级授权管理的入口。
   * 该字段只声明「这个入口归属哪些授权模块」，不参与 permission 过滤：
   * 被锁模块依然可见可进入，只是入口带锁标、进入后显示授权说明面板。
   * 一个入口可归属多个模块。
   */
  readonly licensedModules?: readonly LicenseModuleKey[]
  readonly available: boolean
}


export interface OrganizationDetailRoute {
  readonly organizationId: string
  readonly effectiveAt: string | null
}


export const workspaces: readonly WorkspaceDefinition[] = [
  { key: "dashboard", label: "工作台", available: true },
  {
    key: "configuration",
    label: "基础资料",
    // PEOPLE-DICT-MOVE-20261201: 通用字典页签移除，入口由组织/人员权限决定。
    permission: "ORGANIZATION_VIEW",
    available: true,
  },
  {
    key: "organization",
    label: "部门管理",
    permission: "ORGANIZATION_VIEW",
    available: true,
  },
  {
    key: "positions",
    label: "职位管理",
    permission: "WORKFORCE_ADMIN",
    available: true,
  },
  {
    key: "reporting",
    label: "汇报关系",
    permission: "WORKFORCE_ADMIN",
    available: true,
  },
  { key: "people", label: "员工档案", permission: "WORKFORCE_ADMIN", available: true },
  { key: "people-configuration", label: "基础资料", permission: "WORKFORCE_ADMIN", available: true },
  { key: "headcount", label: "编制管理", permission: "WORKFORCE_ADMIN", available: true },
  { key: "recruitment", label: "招聘需求", permission: "LIFECYCLE_ADMIN", available: true },
  { key: "recruitment-candidates", label: "候选人", permission: "LIFECYCLE_ADMIN", available: true, licensedModules: ["lifecycle"] },
  { key: "recruitment-applications", label: "应聘记录", permission: "LIFECYCLE_ADMIN", available: true, licensedModules: ["lifecycle"] },
  { key: "recruitment-interviews", label: "面试管理", permission: "LIFECYCLE_ADMIN", available: true, licensedModules: ["lifecycle"] },
  { key: "recruitment-offers", label: "Offer 管理", permission: "LIFECYCLE_ADMIN", available: true, licensedModules: ["lifecycle"] },
  { key: "recruitment-configuration", label: "基础资料", permission: "LIFECYCLE_ADMIN", available: true },
  // BPMS-SCENARIOS-20261201: shared workflow entry is independent of lifecycle licensing.
  { key: "bpms", label: "流程中心", licensedModules: ["workflow"], available: true },
  ...lifecycleRoutes.map(({ key, label }) => ({
    key,
    label,
    permission: "LIFECYCLE_ADMIN",
    licensedModules: ["lifecycle"] as const,
    available: true,
  })),
  {
    key: "attendance",
    label: "考勤管理",
    permission: "ATTENDANCE_ADMIN",
    licensedModules: ["attendance"],
    available: true,
  },
  {
    key: "governance",
    label: "数据治理",
    permission: "DATA_GOVERNANCE_VIEW",
    licensedModules: ["governance"],
    available: true,
  },
  { key: "accounts", label: "账号与权限", permission: "*", available: true },
  {
    key: "audit",
    label: "操作日志",
    permission: "DATA_GOVERNANCE_ADMIN",
    available: true,
  },
  // Requirement: D-108 — 授权管理入口只对主管理员开放（激活与停用都要求 * 权限）。
  { key: "license", label: "授权管理", permission: "*", available: true },
]


// Requirement: ORG-PROT-001 — 组织相关入口在侧栏中形成稳定分组，不再以扁平工作区散列。
export const organizationWorkspaceKeys: readonly WorkspaceKey[] = [
  "organization",
  "positions",
  "headcount",
  "configuration",
]

// PEOPLE-DICT-20261201: group personnel maintenance without changing existing URLs or permissions.
// REPORTING-IMPORT-20261201: 汇报关系属于人员中心；保留原路由及权限，既有链接继续有效。
export const peopleWorkspaceKeys: readonly WorkspaceKey[] = ["people", "reporting", "people-configuration"]

// ATS-NAV-20261203：沿用评审图的工作顺序，招聘字典作为维护入口放在组尾。
export const recruitmentWorkspaceKeys: readonly WorkspaceKey[] = [
  "recruitment", "recruitment-applications", "recruitment-candidates",
  "recruitment-interviews", "recruitment-offers", "recruitment-configuration",
]


export function isWorkspaceKey(key: string): key is WorkspaceKey {
  return workspaces.some((workspace) => workspace.key === key)
}


const organizationIdPattern = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i

// ATS 简历筛选以应聘记录定位投递版本，不用候选人 ID 选择“最近一份”。
export function screeningApplicationFromHash(hash: string): string | null {
  const [prefix, id, ...rest] = hash.split("/")
  return prefix === "#resume-screening" && !rest.length && organizationIdPattern.test(id ?? "") ? id : null
}

export function screeningUrl(applicationId: string): string {
  return "#resume-screening/" + encodeURIComponent(applicationId)
}


function isIsoDate(value: string): boolean {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value)
  if (!match) return false
  const [year, month, day] = match.slice(1).map(Number)
  const parsed = new Date(Date.UTC(year, month - 1, day))
  return parsed.getUTCFullYear() === year
    && parsed.getUTCMonth() === month - 1
    && parsed.getUTCDate() === day
}


// Requirement: ORG-PROT-002 — 部门详情使用可复制的新标签页地址，并保留按日期查看上下文。
export function organizationDetailRouteFromHash(hash: string): OrganizationDetailRoute | null {
  const normalized = hash.replace(/^#/, "")
  const [path, query = ""] = normalized.split("?", 2)
  const [workspace, organizationId, ...extra] = path.split("/")
  if (workspace !== "organization" || extra.length || !organizationIdPattern.test(organizationId ?? "")) {
    return null
  }
  const effectiveAt = new URLSearchParams(query).get("effective_at")
  if (effectiveAt !== null && !isIsoDate(effectiveAt)) return null
  return { organizationId, effectiveAt }
}


export function organizationDetailUrl(organizationId: string, effectiveAt: string): string {
  return `#organization/${encodeURIComponent(organizationId)}?effective_at=${encodeURIComponent(effectiveAt)}`
}


export function workspaceFromHash(hash: string, canManageLifecycle = false): WorkspaceKey {
  if (organizationDetailRouteFromHash(hash)) return "organization"
  const key = hash.replace(/^#/, "").split("?", 1)[0]
  // PEOPLE-TIMEPOINT-20261201: old bookmarks open the unified personnel workspace.
  if (key === "historical-roster") return "people"
  if (key === "lifecycle") return canManageLifecycle ? "lifecycle-onboarding" : "bpms"
  return isWorkspaceKey(key) && workspaces.some((workspace) => workspace.key === key && workspace.available)
    ? key
    : "dashboard"
}

export function peopleHistoryFromHash(hash: string): boolean {
  const [key, query = ""] = hash.replace(/^#/, "").split("?", 2)
  return key === "historical-roster" || (key === "people" && new URLSearchParams(query).get("view") === "history")
}
