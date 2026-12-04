// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { AppShell } from "./AppShell"
import type { UserProfile } from "./types"


const administrator: UserProfile = {
  id: "10000000-0000-0000-0000-000000000001",
  username: "admin.synthetic",
  display_name: "合成管理员",
  status: "active",
  roles: ["SYSTEM_ADMIN"],
  permissions: [
    "CONFIGURATION_VIEW",
    "CONFIGURATION_ADMIN",
    "ORGANIZATION_VIEW",
    "ORGANIZATION_ADMIN",
  ],
}


describe("AppShell navigation", () => {
  it("keeps the only account menu in the sidebar and signs out only after choosing the action", async () => {
    const onSignedOut = vi.fn()
    render(<AppShell token="synthetic-token" user={administrator} onSignedOut={onSignedOut} />)
    const avatar = screen.getByRole("button", { name: "账号菜单：合成管理员" })
    expect(avatar.closest("aside")).not.toBeNull()
    expect(screen.queryByRole("menuitem", { name: "退出登录" })).not.toBeInTheDocument()
    fireEvent.click(avatar)
    expect(onSignedOut).not.toHaveBeenCalled()
    fireEvent.click(await screen.findByRole("menuitem", { name: "退出登录" }))
    await waitFor(()=>expect(onSignedOut).toHaveBeenCalledTimes(1))
  })
  it("opens candidates and applications as separate recruitment menu pages", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => Response.json(
      String(input).includes("/license")
        ? { status: "active", entitlements: { lifecycle: { write: true, read: true } } }
        : { items: [], total: 0 },
    ))
    vi.stubGlobal("fetch", fetchMock)
    window.location.hash = "#recruitment-candidates"
    render(<AppShell token="synthetic-token" user={{ ...administrator, permissions: ["LIFECYCLE_ADMIN"] }} onSignedOut={() => undefined} />)
    expect(await screen.findByRole("heading", { name: "候选人" })).toBeInTheDocument()
    const recruitmentMenu = screen.getByRole("menuitem", { name: "招聘管理" })
    const entries = within(document.getElementById(recruitmentMenu.getAttribute("aria-controls")!)!).getAllByRole("menuitem")
    expect(entries.map(entry => entry.textContent)).toEqual(["招聘需求", "应聘记录", "候选人", "面试管理", "Offer 管理", "基础资料"])
    expect(recruitmentMenu.querySelector(".workspace-nav-icon")).not.toBeNull()
    expect(entries.every(entry => !entry.querySelector(".workspace-nav-icon"))).toBe(true)
    expect(await screen.findByRole("button", { name: "新建候选人" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "登记应聘" })).not.toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("/applications?"))).toBe(false)
    fireEvent.click(screen.getByRole("menuitem", { name: "应聘记录" }))
    expect(await screen.findByRole("button", { name: "登记应聘" })).toBeInTheDocument()
    expect(window.location.hash).toBe("#recruitment-applications")
    expect(screen.queryByRole("heading", { name: "候选人" })).not.toBeInTheDocument()
    expect(screen.queryByRole("columnheader", { name: "手机" })).not.toBeInTheDocument()
    expect(screen.getAllByRole("table")).toHaveLength(1)
  })
  it("opens old administrator bookmarks inside the five-entry lifecycle group", async () => {
    window.location.hash = "#lifecycle"
    render(<AppShell token="synthetic-token" user={{ ...administrator, permissions: ["LIFECYCLE_ADMIN"] }} onSignedOut={() => undefined} />)
    const group = screen.getByRole("menuitem", { name: "员工生命周期" })
    const children = within(document.getElementById(group.getAttribute("aria-controls")!)!)
    expect(children.getAllByRole("menuitem").map(item => item.textContent)).toEqual(["入职管理", "转正管理", "调动管理", "离职管理", "合同管理"])
    expect(window.location.hash).toBe("#lifecycle-onboarding")
    fireEvent.click(children.getByRole("menuitem", { name: /调动管理/ }))
    expect(window.location.hash).toBe("#lifecycle-movement")
    expect(screen.getByRole("navigation", { name: "当前位置" })).toHaveTextContent("员工生命周期/调动管理")
    expect(screen.queryByRole("tab", { name: "流程与表单" })).not.toBeInTheDocument()
  })
  it("keeps assignees' old bookmarks on their process center, without lifecycle management", async () => {
    window.location.hash = "#lifecycle"
    render(<AppShell token="synthetic-token" user={administrator} onSignedOut={() => undefined} />)
    expect(await screen.findByRole("heading", { name: "流程中心" })).toBeInTheDocument()
    expect(window.location.hash).toBe("#bpms")
    expect(screen.queryByRole("menuitem", { name: "员工生命周期" })).not.toBeInTheDocument()
    expect(screen.queryByRole("tab", { name: "历史流程" })).not.toBeInTheDocument()
    window.location.hash = "#lifecycle-contracts"
    fireEvent(window, new HashChangeEvent("hashchange"))
    expect(screen.getByText("无权访问员工生命周期管理")).toBeInTheDocument()
  })
  it("keeps historical workflows available from the administrator's process center", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => new Response(JSON.stringify(
      String(input).includes("/license")
        ? { status: "active", entitlements: { lifecycle: { write: true, read: true }, workflow: { write: true, read: true } } }
        : { items: [], total: 0 },
    ), { headers: { "Content-Type": "application/json" } })))
    window.location.hash = "#bpms"
    render(<AppShell token="synthetic-token" user={{ ...administrator, permissions: ["LIFECYCLE_ADMIN"] }} onSignedOut={() => undefined} />)
    expect(await screen.findByRole("tab", { name: "历史流程" })).toBeInTheDocument()
    expect(screen.getByRole("tab", { name: "流程与表单" })).toBeInTheDocument()
  })
  it("BPMS-SCENARIOS-20261201 opens the shared process center from its menu and hash", async () => {
    render(<AppShell token="synthetic-token" user={administrator} onSignedOut={() => undefined}/>)
    fireEvent.click(screen.getByRole("menuitem", {name:/流程中心/}))
    expect(await screen.findByRole("heading", {name:"流程中心"})).toBeInTheDocument()
    expect(window.location.hash).toBe("#bpms")
    fireEvent(window, new HashChangeEvent("hashchange"))
    expect(screen.getByRole("heading", {name:"流程中心"})).toBeInTheDocument()
    expect(screen.queryByRole("heading", {name:"工作台"})).not.toBeInTheDocument()
  })
  it("REPORTING-IMPORT-20261201 opens reporting deep links within personnel", async () => {
    window.location.hash = "#reporting"
    render(<AppShell token="synthetic-token"
      user={{ ...administrator, permissions: ["WORKFORCE_ADMIN"] }} onSignedOut={() => undefined} />)
    expect(await screen.findByRole("heading", { name: "汇报关系" })).toBeInTheDocument()
    expect(screen.getByText("人员中心", { selector: ".business-breadcrumb-group" })).toBeInTheDocument()
    const peopleMenu = screen.getByRole("menuitem", { name: "人员中心" })
    const peopleSubmenu = document.getElementById(peopleMenu.getAttribute("aria-controls")!)!
    expect(within(peopleSubmenu).getByRole("menuitem", { name: "汇报关系" })).toBeInTheDocument()
    const organizationMenu = screen.getByRole("menuitem", { name: "组织管理" })
    const organizationSubmenu = document.getElementById(organizationMenu.getAttribute("aria-controls")!)!
    expect(within(organizationSubmenu).queryByRole("menuitem", { name: "汇报关系" })).not.toBeInTheDocument()
    expect(window.location.hash).toBe("#reporting")
  })
  beforeEach(() => {
    window.location.hash = "#dashboard"
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const path = String(input)
        if (path.includes("/configuration/dictionaries")) {
          return new Response(
            JSON.stringify({ items: [], total: 0, limit: 50, offset: 0 }),
            { status: 200, headers: { "Content-Type": "application/json" } },
          )
        }
        if (path.includes("/organizations/tree")) {
          return new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          })
        }
        if (path.includes("/organization-types")) {
          return new Response(JSON.stringify([]), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          })
        }
        return new Response(JSON.stringify({ items: [], total: 0 }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      }),
    )
  })

  it("opens department management from the organization management group", async () => {
    render(
      <AppShell
        token="synthetic-token"
        user={administrator}
        onSignedOut={() => undefined}
      />,
    )

    expect(screen.getByRole("menuitem", { name: "组织管理" })).toBeInTheDocument()
    fireEvent.click(screen.getByRole("menuitem", { name: "部门管理" }))

    expect(
      await screen.findByRole("heading", { name: "部门管理" }),
    ).toBeInTheDocument()
    expect(screen.getByText("组织管理", { selector: ".business-breadcrumb-group" })).toBeInTheDocument()
    expect(window.location.hash).toBe("#organization")
  })

  it("opens basic data from the organization management group and keeps location in the hash", async () => {
    render(
      <AppShell
        token="synthetic-token"
        user={administrator}
        onSignedOut={() => undefined}
      />,
    )

    fireEvent.click(screen.getByRole("menuitem", { name: "基础资料" }))

    expect(
      await screen.findByRole("heading", { name: "部门类型" }),
    ).toBeInTheDocument()
    expect(window.location.hash).toBe("#configuration")
  })

  it("treats the administrator wildcard as access to every available workspace", async () => {
    render(
      <AppShell
        token="synthetic-token"
        user={{ ...administrator, permissions: ["*"] }}
        onSignedOut={() => undefined}
      />,
    )

    fireEvent.click(screen.getByRole("menuitem", { name: "人员中心" }))
    fireEvent.click(await screen.findByRole("menuitem", { name: "员工档案" }))

    expect(await screen.findByRole("heading", { name: "人员中心" })).toBeInTheDocument()
    expect(window.location.hash).toBe("#people")
  })

  // Requirement: WFC-POSITION-R20261118 — 职位管理员可维护职位资料，但不能借入口读取通用字典。
  it("opens position basic data without granting general dictionary access", async () => {
    render(<AppShell token="synthetic-token"
      user={{ ...administrator, permissions: ["WORKFORCE_ADMIN"] }}
      onSignedOut={() => undefined} />)

    fireEvent.click(screen.getByRole("menuitem", { name: "基础资料" }))
    expect(await screen.findByRole("tab", { name: "职位基础资料" })).toBeInTheDocument()
    expect(screen.queryByRole("tab", { name: "通用字典" })).not.toBeInTheDocument()
    expect(screen.queryByRole("tab", { name: "组织管理基础资料" })).not.toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).includes("/configuration/dictionaries"))).toBe(false)
  })

  it.each([{ permissions: [] }, { permissions: ["CONFIGURATION_VIEW", "CONFIGURATION_ADMIN"] }])("does not load organization basic data without its business permissions: $permissions", async ({ permissions }) => {
    window.location.hash = "#configuration"
    render(<AppShell token="synthetic-token"
      user={{ ...administrator, permissions }} onSignedOut={() => undefined} />)
    expect(await screen.findByText("无权访问基础资料")).toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls.some(([url]) => /job-dimensions|configuration\/dictionaries|organization-types/.test(String(url)))).toBe(false)
  })

  it("PEOPLE-DICT-20261201 opens personnel basic data and keeps legacy links", async () => {
    window.location.hash = "#people-configuration"
    render(<AppShell token="synthetic-token" user={{ ...administrator, permissions: ["WORKFORCE_ADMIN"] }} onSignedOut={() => undefined} />)
    expect(await screen.findByRole("tab", { name: "员工类型" })).toBeInTheDocument()
    expect(await screen.findByRole("menuitem", { name: "员工档案" })).toBeInTheDocument()
    expect(screen.queryByRole("menuitem", { name: "历史花名册" })).not.toBeInTheDocument()
    expect(screen.getByText("人员中心", { selector: ".business-breadcrumb-group" })).toBeInTheDocument()
    fireEvent.click(screen.getByRole("menuitem", { name: "员工档案" }))
    expect(window.location.hash).toBe("#people")
  })

  it("PEOPLE-DICT-20261201 denies personnel dictionary deep links without permission", async () => {
    window.location.hash = "#people-configuration"
    render(<AppShell token="synthetic-token" user={{ ...administrator, permissions: [] }} onSignedOut={() => undefined} />)
    expect(await screen.findByText("无权访问人员基础资料")).toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).includes("employee-types"))).toBe(false)
  })

  it("PEOPLE-TIMEPOINT-20261201 retains roster-only access in the unified workspace", async () => {
    window.location.hash = "#historical-roster"
    render(<AppShell token="synthetic-token" user={{ ...administrator, permissions: ["PERSON_VIEW"] }} onSignedOut={() => undefined} />)
    expect(await screen.findByRole("heading", { name: "人员中心" })).toBeInTheDocument()
    expect(await screen.findByRole("menuitem", { name: "员工档案" })).toBeInTheDocument()
    expect(screen.queryByRole("menuitem", { name: "历史花名册" })).not.toBeInTheDocument()
    expect(window.location.hash).toBe("#people?view=history")
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).includes("roster-history"))).toBe(true))
    expect(vi.mocked(fetch).mock.calls.some(([url]) => /\/workforce\/(persons|jobs|legal-entities)|\/organizations\//.test(String(url)))).toBe(false)
    expect(screen.queryByRole("button", { name: "新建人员" })).not.toBeInTheDocument()
  })

  it("PEOPLE-TIMEPOINT-20261201 does not fetch people through unauthorized history bookmarks", async () => {
    window.location.hash = "#historical-roster"
    render(<AppShell token="synthetic-token" user={{ ...administrator, permissions: [] }} onSignedOut={() => undefined} />)
    expect(await screen.findByText("无权访问人员档案")).toBeInTheDocument()
    expect(vi.mocked(fetch).mock.calls.some(([url]) => /roster-history|\/workforce\/persons/.test(String(url)))).toBe(false)
  })

  // Requirement: D-108 — 未授权时被锁模块仍然可见：菜单保留入口 + 锁标，
  // 进入后显示授权说明面板而不是空白页或假表单。
  it("keeps license managed workspaces visible with a lock marker and an explanation panel", async () => {
    render(
      <AppShell
        token="synthetic-token"
        user={{ ...administrator, permissions: ["*"] }}
        onSignedOut={() => undefined}
      />,
    )

    expect(await screen.findByText("未授权 · 只读演示")).toBeInTheDocument()

    const attendanceItem = screen.getByRole("menuitem", { name: /考勤管理/ })
    expect(attendanceItem).toBeInTheDocument()
    const lockMarker = within(attendanceItem).getByRole("img", { name: "需要授权" })
    expect(lockMarker).toBeInTheDocument()

    // 锁标悬停给出「需要 XX 模块授权」指引。
    fireEvent.mouseEnter(lockMarker)
    expect((await screen.findAllByText("需要 考勤管理 模块授权")).length).toBeGreaterThan(0)
    fireEvent.mouseLeave(lockMarker)

    fireEvent.click(attendanceItem)

    // 进入被锁模块后显示授权说明面板，不出现假表单。
    expect(
      await screen.findByText("需要 考勤管理 模块授权", { selector: ".ant-result-title" }),
    ).toBeInTheDocument()
    expect(screen.getByText("前往授权管理")).toBeInTheDocument()
  })
})
