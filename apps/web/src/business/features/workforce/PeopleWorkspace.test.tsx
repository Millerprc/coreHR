// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { businessDate } from "../../../shared/businessDate"
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { PeopleWorkspace } from "./PeopleWorkspace"


const personId = "60000000-0000-0000-0000-000000000001"
const today = businessDate()


interface RecordedCall {
  readonly url: string
  readonly method: string
  readonly body: Record<string, unknown> | undefined
}


const basePerson = {
  id: personId,
  employee_number: "990001",
  legal_name: "合成人员",
  display_name: "合成人员",
  former_name: null,
  gender_code: null,
  birth_date: null,
  nickname: "合成昵称",
  ethnicity_code: null,
  nationality_code: null,
  country_code: "CN",
  marital_status_code: null,
  political_status_code: null,
  status: "active",
}


function archivePayload(corrections: unknown[] = []): Record<string, unknown> {
  return {
    person: { ...basePerson },
    registered_person: { ...basePerson },
    employments: [{
      id: "61000000-0000-0000-0000-000000000001",
      person_id: personId,
      employee_type_code: "REGULAR",
      status: "pending_start",
      planned_start_date: "2026-08-10",
      actual_start_date: null,
      probation_end_date: null,
      end_date: null,
      contract_legal_entity_id: null,
      payroll_legal_entity_id: null,
      social_insurance_legal_entity_id: null,
      tax_legal_entity_id: null,
      version: 1,
    }],
    legal_entity_relations: [],
    assignments: [],
    agreements: [],
    corrections,
    effective_at: today,
  }
}


const correctionRecord = {
  id: "62000000-0000-0000-0000-000000000001",
  person_id: personId,
  field_code: "gender_code",
  effective_from: "2026-08-01",
  effective_to: null,
  version: 1,
  new_value: "F",
  change_reason: "补录历史性别代码",
  created_by: "63000000-0000-0000-0000-000000000001",
  created_by_name: "合成管理员",
  created_at: "2026-08-01T02:00:00+00:00",
  updated_at: "2026-08-01T02:00:00+00:00",
}


function stubWorkspaceFetch(calls: RecordedCall[]): void {
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input)
    const method = init?.method ?? "GET"
    calls.push({
      url,
      method,
      body: init?.body ? JSON.parse(String(init.body)) as Record<string, unknown> : undefined,
    })
    if (url.endsWith(`/workforce/persons/${personId}/corrections`) && method === "POST") {
      return Response.json(correctionRecord, { status: 201 })
    }
    if (url.endsWith(`/workforce/persons/${personId}`) && method === "PATCH") {
      return Response.json({ ...basePerson, gender_code: "F" })
    }
    if (url.endsWith(`/workforce/persons/${personId}`)) {
      return Response.json(archivePayload([correctionRecord]))
    }
    if (url.includes("/workforce/persons?")) {
      return Response.json({ items: [{ ...basePerson }], total: 1, limit: 200, offset: 0 })
    }
    if (url.includes("/workforce/legal-entities") || url.includes("/workforce/jobs")) {
      return Response.json({ items: [], total: 0, limit: 200, offset: 0 })
    }
    if (url.endsWith("/organizations/tree")) return Response.json([])
    return Response.json({}, { status: 404 })
  }))
}


async function openArchive(): Promise<void> {
  render(<PeopleWorkspace token="synthetic-token" canAdmin />)
  expect(await screen.findByText("990001")).toBeInTheDocument()
  fireEvent.click(screen.getByRole("button", { name: "查看档案" }))
  expect(await screen.findByText("合成人员 · 990001")).toBeInTheDocument()
  expect(screen.getByText("合成昵称")).toBeInTheDocument()
}


describe("PeopleWorkspace", () => {
  it("opens concurrent organization details without requesting a sensitive archive and refreshes repeated queries", async () => {
    const urls: string[] = []
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input); urls.push(url)
      if (url.includes("/organizations/tree")) return Response.json([{ id: "org", name: "合成部门", code: "ORG", children: [] }])
      if (url.includes("organization-roster")) return Response.json({ as_of: "2026-12-01", total: 1, items: [{ id: "concurrent:c1", person_id: "p1", display_name: "合成兼岗", employee_number: "000001", organization_id: "org", organization_name: "合成部门", job_id: null, job_name: "合成职位", relation_type: "concurrent", effective_from: "2020-01-01", effective_to: null }] })
      if (url.includes("roster-history")) return Response.json({ as_of: "2026-12-01", items: [], total: 0, field_history_note: "合成说明" })
      return Response.json({}, { status: 403 })
    }))
    render(<PeopleWorkspace token="synthetic" canAdmin={false} canViewArchive={false} canViewHistory canViewOrganizations />)
    fireEvent.click(await screen.findByRole("tab", { name: "组织架构" }))
    const directory = await screen.findByRole("tree")
    expect(await within(directory).findByLabelText(/^合成兼岗（兼），/)).toBeInTheDocument()
    expect(screen.queryByLabelText("在职状态")).not.toBeInTheDocument()
    const before = urls.filter((url) => url.includes("organization-roster")).length
    fireEvent.click(screen.getByRole("button", { name: /查\s*询/ }))
    await waitFor(() => expect(urls.filter((url) => url.includes("organization-roster")).length).toBeGreaterThan(before))
    // PEOPLE-ORG-DIRECTORY-20261201: 通讯录树中直接点击人员姓名打开原档案抽屉。
    fireEvent.click(await within(await screen.findByRole("tree")).findByLabelText(/^合成兼岗（兼），/))
    const drawer = await screen.findByRole("dialog")
    expect(within(drawer).getByText("合成兼岗（兼）")).toBeInTheDocument()
    expect(within(drawer).getByText("合成职位")).toBeInTheDocument()
    expect(urls.some((url) => url.includes("/persons/") && !url.endsWith("/avatar"))).toBe(false)
  })

  it("hides organization view without organization permission", async () => {
    const calls: RecordedCall[] = []; stubWorkspaceFetch(calls)
    render(<PeopleWorkspace token="synthetic" canAdmin={false} canViewOrganizations={false} />)
    await screen.findByText("合成人员")
    expect(screen.queryByRole("tab", { name: "组织架构" })).not.toBeInTheDocument()
    expect(calls.some((call) => call.url.includes("organization-roster") || call.url.includes("/organizations/tree"))).toBe(false)
  })
  beforeEach(() => vi.restoreAllMocks())

  const historyRow = { person_id: personId, employee_number: "990001", display_name: "历史姓名", legal_name: "历史姓名", organization_name: "历史组织", job_name: "历史职位", employment_status: "pending_start", hire_date: "2026-01-01", corrected_fields: ["display_name"], field_history_available: true }

  it("queries committed dates, pages history, opens same-drawer snapshot and resets current", async () => {
    const calls: string[] = []
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input); calls.push(url)
      if (url.includes("roster-history")) return Response.json({ as_of: "2026-02-01", items: url.includes("person_id=") ? [] : [historyRow], total: 21, field_history_note: "历史字段边界说明" })
      if (url.endsWith(`/persons/${personId}`)) return Response.json(archivePayload())
      if (/\/(contacts|documents|family-members|addresses)$/.test(url)) return Response.json([])
      if (url.includes("/persons?")) return Response.json({ items: [basePerson], total: 1 })
      return Response.json(url.endsWith("/tree") ? [] : { items: [], total: 0 })
    }))
    render(<PeopleWorkspace token="synthetic" canAdmin />)
    await screen.findByText("990001")
    fireEvent.change(screen.getByLabelText("时点日期"), { target: { value: "2026-02-01" } })
    expect(calls.some((url) => url.includes("roster-history"))).toBe(false)
    fireEvent.click(screen.getByRole("button", { name: /查\s*询/ }))
    expect(await screen.findByText("历史组织")).toBeInTheDocument()
    expect(screen.getByText("历史职位")).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "新建人员" })).not.toBeInTheDocument()
    fireEvent.click(screen.getByTitle("2"))
    await waitFor(() => expect(calls.some((url) => url.includes("offset=20"))).toBe(true))
    fireEvent.click(screen.getByRole("button", { name: "查看档案" }))
    expect(await screen.findByText("合成人员 · 990001")).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText("时点日期"), { target: { value: "2026-03-01" } })
    fireEvent.click(screen.getByRole("button", { name: "查看时点信息" }))
    expect(await screen.findByText("2026-02-01 该人员不在册")).toBeInTheDocument()
    expect(document.querySelectorAll(".ant-drawer-open")).toHaveLength(1)
    expect(calls.some((url) => url.includes(`person_id=${personId}`) && url.includes("as_of=2026-02-01"))).toBe(true)
    expect(screen.queryByRole("button", { name: /编\s*辑/ })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "返回当前档案" }))
    expect(screen.getByText("合成昵称")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "Close" }))
    fireEvent.click(screen.getByRole("button", { name: /重\s*置/ }))
    expect(screen.getByLabelText("时点日期")).toHaveValue("")
    expect(await screen.findByRole("button", { name: "新建人员" })).toBeInTheDocument()
  })

  it("history-only viewers never fetch sensitive or administrator endpoints", async () => {
    const request = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      return Response.json({ as_of: "2026-02-01", items: [historyRow], total: 1, field_history_note: "历史字段边界说明", url })
    })
    vi.stubGlobal("fetch", request)
    render(<PeopleWorkspace token="readonly" canAdmin={false} canViewArchive={false} />)
    expect(await screen.findByText("历史组织")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "查看档案" }))
    expect(await screen.findByText("查看时点")).toBeInTheDocument()
    expect(request.mock.calls.every(([url]) => String(url).includes("roster-history") || String(url).endsWith("/avatar"))).toBe(true)
    expect(screen.queryByRole("button", { name: "新建人员" })).not.toBeInTheDocument()
    expect(screen.queryByText("合成昵称")).not.toBeInTheDocument()
    expect(document.querySelectorAll(".ant-drawer-open")).toHaveLength(1)
  })

  it("does not require organization permission to load current personnel", async () => {
    const calls: RecordedCall[] = []
    stubWorkspaceFetch(calls)
    render(<PeopleWorkspace token="synthetic" canAdmin canViewOrganizations={false} />)
    expect(await screen.findByText("合成人员")).toBeInTheDocument()
    expect(calls.some((call) => call.url.includes("/organizations/tree"))).toBe(false)
  })

  it("keeps the authorized history organization filter across paging and clears it on reset", async () => {
    const calls: string[] = []
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input); calls.push(url)
      if (url.endsWith("/organizations/tree")) return Response.json([{ id: "org-1", code: "ORG1", name: "测试组织", children: [] }])
      return Response.json({ as_of: "2026-02-01", items: [historyRow], total: 21, field_history_note: "历史边界" })
    }))
    render(<PeopleWorkspace token="readonly" canAdmin={false} canViewArchive={false} canViewOrganizations />)
    await screen.findByText("历史组织")
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "主组织" }))
    fireEvent.click(await screen.findByTitle("测试组织 (ORG1)"))
    expect(calls.some((url) => url.includes("organization_id="))).toBe(false)
    fireEvent.click(screen.getByRole("button", { name: /查\s*询/ }))
    await waitFor(() => expect(calls.some((url) => url.includes("organization_id=org-1"))).toBe(true))
    fireEvent.click(screen.getByTitle("2"))
    await waitFor(() => expect(calls.some((url) => url.includes("organization_id=org-1") && url.includes("offset=20"))).toBe(true))
    fireEvent.click(screen.getByRole("button", { name: /重\s*置/ }))
    await waitFor(() => expect(calls.at(-1)).not.toContain("organization_id="))
    expect(calls.every((url) => url.includes("roster-history") || url.endsWith("/organizations/tree"))).toBe(true)
  })

  it("ignores a late history list when reset returns to current records", async () => {
    let finish!: (value: Response) => void
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.includes("roster-history")) return new Promise<Response>((resolve) => { finish = resolve })
      if (url.includes("/persons?")) return Response.json({ items: [basePerson], total: 1 })
      return Response.json(url.endsWith("/tree") ? [] : { items: [], total: 0 })
    }))
    render(<PeopleWorkspace token="synthetic" canAdmin />)
    await screen.findByText("990001")
    fireEvent.change(screen.getByLabelText("时点日期"), { target: { value: "2026-02-01" } })
    fireEvent.click(screen.getByRole("button", { name: /查\s*询/ }))
    fireEvent.click(screen.getByRole("button", { name: /重\s*置/ }))
    await screen.findByText("990001")
    await act(async () => finish(Response.json({ as_of: "2026-02-01", items: [historyRow], total: 1 })))
    expect(screen.queryByText("历史姓名")).not.toBeInTheDocument()
    expect(screen.getByText("合成人员")).toBeInTheDocument()
  })

  // PEOPLE-LIST-20261201: 汇总字段有值展示、空值占位，不逐人请求档案。
  it.each([true, false])("renders list employment summaries without detail requests (%s)", async (hasSummary) => {
    const request = vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input)
      if (path.includes("/workforce/persons?")) return Response.json({ items: [{ ...basePerson,
        primary_organization_name: hasSummary ? "合成产品部" : null,
        primary_job_name: hasSummary ? "合成HRIS专家" : null,
        hire_date: hasSummary ? "2026-09-01" : null,
      }], total: 1 })
      if (path.endsWith("/organizations/tree")) return Response.json([])
      return Response.json({ items: [], total: 0 })
    })
    vi.stubGlobal("fetch", request)
    render(<PeopleWorkspace token="synthetic-token" canAdmin />)
    const number = await screen.findByText("990001")
    const row = number.closest("tr")!
    if (hasSummary) {
      for (const value of ["合成产品部", "合成HRIS专家", "2026-09-01"]) expect(within(row).getByText(value)).toBeInTheDocument()
    } else {
      expect(within(row).getAllByText("—")).toHaveLength(3)
    }
    expect(request.mock.calls.filter(([url]) => String(url).includes(`/persons/${personId}`))).toHaveLength(0)
  })

  it("refreshes employment summary fields after employee import succeeds", async () => {
    let imported = false
    const request = vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input)
      if (path.includes("employee-import/import")) {
        imported = path.endsWith("dry_run=false")
        return Response.json({ total: 1, valid: 1, errors: [], committed: imported })
      }
      if (path.includes("/workforce/persons?")) return Response.json({ items: [{ ...basePerson,
        primary_organization_name: imported ? "导入产品部" : null,
        primary_job_name: imported ? "导入专家" : null,
        hire_date: imported ? "2026-10-01" : null,
      }], total: 1 })
      if (path.endsWith("/organizations/tree")) return Response.json([])
      return Response.json({ items: [], total: 0 })
    })
    vi.stubGlobal("fetch", request)
    render(<PeopleWorkspace token="synthetic-token" canAdmin />)
    await screen.findByText("990001")
    fireEvent.click(screen.getByRole("button", { name: "导入员工" }))
    fireEvent.change(screen.getByLabelText("选择员工导入文件"), { target: { files: [new File(["员工编码,员工姓名\n990001,合成人员"], "员工.csv", { type: "text/csv" })] } })
    fireEvent.click(screen.getByRole("button", { name: "校验预览" }))
    await waitFor(() => expect(screen.getByRole("button", { name: "确认导入" })).toBeEnabled())
    fireEvent.click(screen.getByRole("button", { name: "确认导入" }))
    expect(await screen.findByText("导入产品部")).toBeInTheDocument()
    expect(screen.getByText("导入专家")).toBeInTheDocument()
    expect(screen.getByText("2026-10-01")).toBeInTheDocument()
    expect(request.mock.calls.filter(([url]) => String(url).includes("/workforce/persons?"))).toHaveLength(2)
  })

  it("EMP-IMPORT-20261130 limits the import entry to administrators", async () => {
    stubWorkspaceFetch([])
    const view = render(<PeopleWorkspace token="test-token" canAdmin={false} />)
    expect(await screen.findByRole("heading", { name: "人员中心" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "导入员工" })).not.toBeInTheDocument()
    view.rerender(<PeopleWorkspace token="test-token" canAdmin />)
    // ORG-LEGAL-20261201: 人员中心不再维护法人主档。
    expect(screen.queryByRole("button", { name: "新建法人" })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "导入员工" }))
    expect(await screen.findByText("员工初始化导入")).toBeInTheDocument()
  })

  it("opens one synthetic person's complete archive", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input)
      if (path.endsWith(`/workforce/persons/${personId}`)) {
        return Response.json(archivePayload())
      }
      if (path.includes("/workforce/persons?")) {
        return Response.json({ items: [{ ...basePerson }], total: 1, limit: 200, offset: 0 })
      }
      if (path.includes("/workforce/legal-entities") || path.includes("/workforce/jobs")) {
        return Response.json({ items: [], total: 0, limit: 200, offset: 0 })
      }
      if (path.endsWith("/organizations/tree")) return Response.json([])
      return Response.json({}, { status: 404 })
    }))

    await openArchive()

    expect(screen.getByText("员工档案 · 人员中心")).toBeInTheDocument()
    // PEOPLE-RESUME-20261201: 使用相对视口尺寸，避免固定像素宽度导致放大窗口后仍只占1/3。
    expect((screen.getByRole("dialog").closest(".ant-drawer-content-wrapper") as HTMLElement).style.width).toBe("75vw")
    expect(screen.getByRole("tab", { name: "劳动关系 1" })).toBeInTheDocument()
    expect(screen.queryByRole("tab", { name: "敏感档案" })).not.toBeInTheDocument()
    for (const name of ["工作经历", "项目经历", "教育情况", "家庭成员", "其他"]) {
      expect(screen.getByRole("tab", { name })).toBeInTheDocument()
    }
    expect(screen.queryByRole("tab", { name: "敏感与经历档案" })).not.toBeInTheDocument()
  })

  it("按画板呈现人员列表的七列与筛选栏", async () => {
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const path = String(input)
      if (path.includes("/workforce/persons?")) {
        return Response.json({ items: [{ ...basePerson }], total: 1, limit: 200, offset: 0 })
      }
      if (path.includes("/workforce/legal-entities") || path.includes("/workforce/jobs")) {
        return Response.json({ items: [], total: 0, limit: 200, offset: 0 })
      }
      if (path.endsWith("/organizations/tree")) return Response.json([])
      return Response.json({}, { status: 404 })
    }))

    render(<PeopleWorkspace token="synthetic-token" canAdmin />)

    await screen.findByText("990001")
    const table = await screen.findByRole("table")
    for (const header of ["姓名", "工号", "主组织", "职位", "在职状态", "入职日期", "操作"]) {
      expect(within(table).getByRole("columnheader", { name: header })).toBeInTheDocument()
    }
    expect(within(table).getByText("在职")).toBeInTheDocument()
    // 筛选栏按画板给出姓名或工号、在职状态与查询/重置。
    expect(screen.getByLabelText("搜索姓名或工号")).toBeInTheDocument()
    expect(screen.getByLabelText("在职状态")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /重\s*置/ })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /查\s*询/ })).toBeInTheDocument()
  })

  // Requirement: D-095 — 抽屉头把「更正基础信息」拆成【编辑】与【修正】两个入口。
  it("抽屉头提供编辑与修正两个入口", async () => {
    const calls: RecordedCall[] = []
    stubWorkspaceFetch(calls)

    await openArchive()

    expect(screen.getByRole("button", { name: /编\s*辑/ })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /修\s*正/ })).toBeInTheDocument()
    expect(screen.queryByText("更正基础信息")).not.toBeInTheDocument()
  })

  // Requirement: D-095 — 编辑态只提交用户实际改动的字段。
  it("编辑态只提交改动过的字段", async () => {
    const calls: RecordedCall[] = []
    stubWorkspaceFetch(calls)

    await openArchive()
    fireEvent.click(screen.getByRole("button", { name: /编\s*辑/ }))

    expect(await screen.findByText("员工档案 · 编辑基础信息")).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText("性别代码"), { target: { value: "F" } })
    fireEvent.change(screen.getByLabelText("变更原因"), { target: { value: "补录性别代码" } })
    fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))

    await waitFor(() => {
      const patch = calls.find((call) => call.method === "PATCH")
      expect(patch).toBeDefined()
      expect(patch?.body).toEqual({ gender_code: "F", change_reason: "补录性别代码" })
    })
  })

  // Requirement: D-095 — 修正态要求生效日期，提交后不写主档。
  it("修正态要求待修正字段与生效日期并提交修正记录", async () => {
    const calls: RecordedCall[] = []
    stubWorkspaceFetch(calls)

    await openArchive()
    fireEvent.click(screen.getByRole("button", { name: /修\s*正/ }))

    expect(await screen.findByText("员工档案 · 修正基础信息")).toBeInTheDocument()
    expect(screen.getByLabelText("待修正字段")).toBeInTheDocument()
    expect(screen.getByLabelText("修正后值")).toBeInTheDocument()
    expect(screen.getByLabelText("生效日期")).toBeInTheDocument()
    expect(screen.getByLabelText("修正原因")).toBeInTheDocument()

    // 选了字段之后给出「登记值 / 当前生效值」对照。
    // AntD 的下拉同时渲染只读镜像列表与可见列表，这里取最近打开的下拉容器。
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "待修正字段" }))
    const listboxes = await screen.findAllByRole("listbox")
    const dropdown = listboxes[listboxes.length - 1].closest(".ant-select-dropdown")
    if (!dropdown) throw new Error("待修正字段下拉未打开")
    fireEvent.click(within(dropdown as HTMLElement).getByTitle("性别代码"))
    expect(await screen.findByText("登记值")).toBeInTheDocument()
    expect(screen.getByText("当前生效值")).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText("修正后值"), { target: { value: "F" } })
    fireEvent.change(screen.getByLabelText("修正原因"), { target: { value: "补录历史性别代码" } })
    fireEvent.click(screen.getByRole("button", { name: /提\s*交\s*修\s*正/ }))

    await waitFor(() => {
      const posted = calls.find((call) => call.method === "POST")
      expect(posted).toBeDefined()
      expect(posted?.url).toContain(`/workforce/persons/${personId}/corrections`)
      expect(posted?.body).toEqual({
        field_code: "gender_code",
        new_value: "F",
        effective_from: today,
        change_reason: "补录历史性别代码",
      })
    })
  })

  // Requirement: D-095 — 修正记录是只读清单，登记在抽屉的独立 Tab。
  it("修正记录 Tab 列出该员工的修正记录", async () => {
    const calls: RecordedCall[] = []
    stubWorkspaceFetch(calls)

    await openArchive()

    fireEvent.click(screen.getByRole("tab", { name: "修正记录 1" }))
    // 抽屉里还有人员列表表，修正记录表按 tabpanel 定位。
    const panel = await screen.findByRole("tabpanel")
    const correctionTable = within(panel).getByRole("table")
    for (const header of ["字段", "修正后值", "生效日期", "原因", "记录时间"]) {
      expect(within(correctionTable).getByRole("columnheader", { name: header })).toBeInTheDocument()
    }
    expect(within(correctionTable).getByText("性别代码")).toBeInTheDocument()
    expect(within(correctionTable).getByText("F")).toBeInTheDocument()
    expect(within(correctionTable).getByText("2026-08-01")).toBeInTheDocument()
    expect(within(correctionTable).getByText("补录历史性别代码")).toBeInTheDocument()
  })
})
