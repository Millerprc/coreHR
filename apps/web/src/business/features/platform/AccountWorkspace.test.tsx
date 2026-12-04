// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { AccountWorkspace } from "./AccountWorkspace"


const currentUser = {
  id: "10000000-0000-0000-0000-000000000001",
  username: "synthetic-admin",
  display_name: "合成主管理员",
  status: "active" as const,
  person_id: null,
  roles: ["SYSTEM_ADMIN"],
}


describe("AccountWorkspace", () => {
  beforeEach(() => vi.restoreAllMocks())
  afterEach(() => vi.unstubAllGlobals())

  it.each(["create", "edit", "rebind", "unbind"] as const)("uses the employee name only while bound: %s", async mode => {
    const bound = {...currentUser, person_id:"synthetic-person", employee_number:"000123", display_name:"档案姓名"}
    const writes: Record<string,unknown>[] = []
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input).includes("/users?")) return Response.json({items:[bound], total:1})
      if (String(input).endsWith("/roles")) return Response.json({items:[]})
      if (init?.method === "POST" || init?.method === "PATCH") writes.push(JSON.parse(String(init.body)))
      return Response.json(bound)
    }))
    render(<AccountWorkspace token="synthetic" currentUserId={currentUser.id} />)
    await screen.findByText("档案姓名")
    fireEvent.click(screen.getByRole("button", {name: mode === "create" ? "新建账号" : "编辑角色"}))
    const drawer = within(await screen.findByRole("dialog"))
    if (mode === "create") {
      fireEvent.change(drawer.getByLabelText("登录账号"), {target:{value:"bound.test"}})
      fireEvent.change(drawer.getByLabelText("初始密码"), {target:{value:"synthetic-password"}})
      fireEvent.change(drawer.getByLabelText("绑定工号"), {target:{value:"000123"}})
    } else if (mode !== "edit") {
      fireEvent.change(drawer.getByLabelText("绑定工号"), {target:{value:mode === "rebind" ? "000456" : ""}})
    }
    if (mode === "unbind") {
      fireEvent.change(await drawer.findByLabelText("显示名称"), {target:{value:"自定义名称"}})
    } else {
      await waitFor(() => expect(drawer.getByText("随绑定员工档案的显示姓名更新，请在员工档案中修改。")).toBeVisible())
      expect(drawer.queryByRole("textbox", {name:"显示名称"})).not.toBeInTheDocument()
    }
    fireEvent.change(drawer.getByLabelText("操作原因"), {target:{value:"测试操作"}})
    fireEvent.click(drawer.getByRole("button",{name:/保\s*存/}))
    await waitFor(() => expect(writes).toHaveLength(1))
    if (mode === "unbind") expect(writes[0]).toMatchObject({display_name:"自定义名称", employee_number:null})
    else expect(writes[0]).not.toHaveProperty("display_name")
    if (mode === "edit") expect(writes[0]).not.toHaveProperty("employee_number")
    if (mode === "rebind" || mode === "create") expect(writes[0].employee_number).toBe(mode === "rebind" ? "000456" : "000123")
  })

  it("creates an SSC account without exposing its initial password", async () => {
    let accounts = [currentUser]
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input)
      if (path.endsWith("/api/v1/platform/roles")) {
        return Response.json({
          items: [
            {
              id: "20000000-0000-0000-0000-000000000001",
              code: "SYSTEM_ADMIN",
              name: "主管理员",
              description: null,
              is_system: true,
              is_active: true,
            },
            {
              id: "20000000-0000-0000-0000-000000000002",
              code: "SSC_ADMIN",
              name: "SSC管理员",
              description: null,
              is_system: true,
              is_active: true,
            },
          ],
        })
      }
      if (path.endsWith("/api/v1/platform/users") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as {
          username: string
          display_name: string
          role_codes: string[]
        }
        const created = {
          id: "10000000-0000-0000-0000-000000000002",
          username: body.username,
          display_name: body.display_name,
          status: "active" as const,
          person_id: null,
          roles: body.role_codes,
        }
        accounts = [...accounts, created]
        return Response.json(created, { status: 201 })
      }
      if (path.includes("/api/v1/platform/users?")) {
        return Response.json({ items: accounts, total: accounts.length, limit: 200, offset: 0 })
      }
      return Response.json({}, { status: 404 })
    })
    vi.stubGlobal("fetch", fetchMock)

    render(
      <AccountWorkspace
        token="synthetic-token"
        currentUserId={currentUser.id}
      />,
    )

    expect(await screen.findByText("synthetic-admin")).toBeInTheDocument()
    const currentUserDeactivate = screen.getByRole("button", { name: "停用" })
    expect(currentUserDeactivate).toBeDisabled()
    // UI-BUTTON-20261201: 紧凑操作样式保留当前账号的停用保护。
    expect(currentUserDeactivate).toHaveClass("ant-btn-link", "ant-btn-sm", "ant-btn-dangerous")
    expect(screen.getByRole("button", { name: "编辑角色" })).toHaveClass("ant-btn-link", "ant-btn-sm")
    expect(screen.getByRole("button", { name: "新建账号" })).toHaveClass("ant-btn-primary")

    fireEvent.click(screen.getByRole("button", { name: "新建账号" }))
    const dialog = await screen.findByRole("dialog", { name: "新建账号" })
    fireEvent.change(within(dialog).getByLabelText("登录账号"), {
      target: { value: "ssc.synthetic" },
    })
    const password = within(dialog).getByLabelText("初始密码")
    expect(password).toHaveAttribute("type", "password")
    fireEvent.change(password, { target: { value: "synthetic-password-123" } })
    fireEvent.change(within(dialog).getByLabelText("显示名称"), {
      target: { value: "合成SSC管理员" },
    })
    fireEvent.change(within(dialog).getByLabelText("操作原因"), {
      target: { value: "创建合成SSC账号" },
    })
    fireEvent.click(within(dialog).getByRole("button", { name: /保\s*存/ }))

    expect(await screen.findByText("ssc.synthetic")).toBeInTheDocument()
    expect(screen.queryByDisplayValue("synthetic-password-123")).not.toBeInTheDocument()
    const createCall = fetchMock.mock.calls.find(([input, init]) => (
      String(input).endsWith("/api/v1/platform/users") && init?.method === "POST"
    ))
    const body = JSON.parse(String(createCall?.[1]?.body)) as Record<string, unknown>
    expect(body).toMatchObject({
      username: "ssc.synthetic",
      display_name: "合成SSC管理员",
      password: "synthetic-password-123",
      role_codes: ["SSC_ADMIN"],
      reason: "创建合成SSC账号",
    })
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(5))
  })
})
