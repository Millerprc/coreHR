// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { describe, expect, it } from "vitest"

import {
  lifecycleRoutes,
  organizationWorkspaceKeys,
  peopleWorkspaceKeys,
  organizationDetailRouteFromHash,
  organizationDetailUrl,
  peopleHistoryFromHash,
  screeningApplicationFromHash,
  screeningUrl,
  workspaceFromHash,
  workspaces,
} from "./navigation"

it("routes screening by application UUID, with no personal or session data in the URL",()=>{
  const id="00000000-0000-4000-8000-000000000014"
  expect(screeningApplicationFromHash(screeningUrl(id))).toBe(id)
  for (const hash of ["#resume-screening/", "#resume-screening/not-an-id",screeningUrl(id)+"/extra",screeningUrl(id)+"?x=1"])
    expect(screeningApplicationFromHash(hash)).toBeNull()
})


describe("organization detail navigation", () => {
  it("REPORTING-IMPORT-20261201 places reporting under personnel without changing its URL or permission", () => {
    expect(organizationWorkspaceKeys).not.toContain("reporting")
    expect(peopleWorkspaceKeys).toEqual(["people", "reporting", "people-configuration"])
    expect(workspaceFromHash("#reporting")).toBe("reporting")
    expect(workspaces.find((item) => item.key === "reporting")?.permission).toBe("WORKFORCE_ADMIN")
  })
  it("PEOPLE-TIMEPOINT-20261201 merges old history bookmarks without a separate menu", () => {
    expect(workspaceFromHash("#historical-roster")).toBe("people")
    expect(peopleHistoryFromHash("#historical-roster")).toBe(true)
    expect(peopleHistoryFromHash("#people?view=history")).toBe(true)
    expect(peopleHistoryFromHash("#people")).toBe(false)
    expect(workspaces.some((item) => item.label === "历史花名册")).toBe(false)
  })
  it("keeps a detail tab inside department management and preserves its effective date", () => {
    const organizationId = "30000000-0000-0000-0000-000000000001"
    const hash = `#organization/${organizationId}?effective_at=2026-08-20`

    expect(workspaceFromHash(hash)).toBe("organization")
    expect(organizationDetailRouteFromHash(hash)).toEqual({
      organizationId,
      effectiveAt: "2026-08-20",
    })
    expect(organizationDetailUrl(organizationId, "2026-08-20")).toBe(hash)
  })

  it("rejects malformed detail routes", () => {
    expect(organizationDetailRouteFromHash("#organization/not-a-uuid")).toBeNull()
    expect(organizationDetailRouteFromHash("#organization/30000000-0000-0000-0000-000000000001?effective_at=20-08-2026")).toBeNull()
  })
})


// Requirement: D-108 — 授权管理的导航契约：
// 被锁模块保留在导航里（可见可进入），平台权限码语义不变，授权归属另用独立字段表达。
describe("license managed navigation", () => {
  it("BPMS-SCENARIOS-20261201 exposes an independent workflow-only process center", () => {
    expect(workspaceFromHash("#bpms")).toBe("bpms")
    expect(workspaces.find(item=>item.key==="bpms")?.licensedModules).toEqual(["workflow"])
  })
  it("adds the license workspace for main administrators", () => {
    const workspace = workspaces.find((item) => item.key === "license")

    expect(workspace?.label).toBe("授权管理")
    expect(workspace?.permission).toBe("*")
    expect(workspace?.available).toBe(true)
    expect(workspaceFromHash("#license")).toBe("license")
  })

  it("marks the license managed modules without touching the permission contract", () => {
    const attendance = workspaces.find((item) => item.key === "attendance")
    expect(attendance?.permission).toBe("ATTENDANCE_ADMIN")
    expect(attendance?.licensedModules).toEqual(["attendance"])

    expect(lifecycleRoutes.map(route => route.label)).toEqual(["入职管理", "转正管理", "调动管理", "离职管理", "合同管理"])
    for (const { key } of lifecycleRoutes) {
      expect(workspaces.find(item => item.key === key)).toMatchObject({ permission: "LIFECYCLE_ADMIN", licensedModules: ["lifecycle"] })
      expect(workspaceFromHash(`#${key}`)).toBe(key)
    }

    const governance = workspaces.find((item) => item.key === "governance")
    expect(governance?.permission).toBe("DATA_GOVERNANCE_VIEW")
    expect(governance?.licensedModules).toEqual(["governance"])

    // 未受授权管理的入口不带授权标记。
    const people = workspaces.find((item) => item.key === "people")
    expect(people?.licensedModules).toBeUndefined()
  })

  it("keeps the locked modules visible in the workspace list", () => {
    const keys = workspaces.map((item) => item.key)

    expect(keys).toContain("attendance")
    expect(keys).toContain("lifecycle-onboarding")
    expect(keys).toContain("governance")
    expect(workspaceFromHash("#attendance")).toBe("attendance")
    expect(workspaceFromHash("#lifecycle", true)).toBe("lifecycle-onboarding")
    expect(workspaceFromHash("#lifecycle", false)).toBe("bpms")
    expect(workspaceFromHash("#governance")).toBe("governance")
  })
})
