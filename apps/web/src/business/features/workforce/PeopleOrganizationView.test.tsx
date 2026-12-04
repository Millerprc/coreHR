// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import { PeopleOrganizationView } from "./PeopleOrganizationView"

afterEach(() => vi.restoreAllMocks())
const directory = () => within(screen.getByRole("complementary", { name: "人员组织树" }))
const row = { id: "concurrent:c1", person_id: "p1", display_name: "合成员工", employee_number: "000001", organization_id: "root", organization_name: "合成集团", job_id: null, job_name: null, relation_type: "concurrent", effective_from: "2020-01-01", effective_to: null }
const tree = [{ id: "root", name: "合成集团", children: [{ id: "child", name: "合成部门", children: [] }] }]
it.each(["", "合成"])("shows direct people before child departments at every depth (search=%s)", async (search) => {
  const nested = [{ ...tree[0], children: [{ ...tree[0].children[0], children: [{ id: "leaf", name: "末级部门", children: [] }] }] }]
  const rootPerson = { ...row, display_name: "合成根人员" }
  const childPerson = { ...row, id: "primary:c2", relation_type: "primary", organization_id: "child", display_name: "合成子人员" }
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes("/tree")) return Response.json(nested)
    const params = new URL(url, "http://local").searchParams
    const items = params.get("include_descendants") === "true" ? [rootPerson, childPerson]
      : params.get("organization_id") === "child" ? [childPerson] : [rootPerson]
    return Response.json({ as_of: "2026-12-01", items, total: items.length })
  }))
  render(<PeopleOrganizationView token="synthetic" search={search} onOpenPerson={vi.fn()} />)
  await screen.findByRole("complementary", { name: "人员组织树" })
  const rootButton = await directory().findByRole("button", { name: /合成根人员/ })
  const childLabel = directory().getByText("合成部门")
  expect(rootButton.compareDocumentPosition(childLabel) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  if (!search) fireEvent.click(childLabel)
  const childButton = await directory().findByRole("button", { name: /合成子人员/ })
  expect(childButton.compareDocumentPosition(directory().getByText("末级部门")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})
it("shows concurrent suffix, includes descendants, pages and opens the selected relation", async () => {
  const open = vi.fn()
  const fetch = vi.fn(async (input: RequestInfo | URL) => String(input).includes("/tree") ? Response.json(tree) : Response.json({ as_of: "2026-12-01", items: [row], total: 21 }))
  vi.stubGlobal("fetch", fetch)
  render(<PeopleOrganizationView token="synthetic" search="" onOpenPerson={open} />)
  await screen.findByRole("complementary", { name: "人员组织树" })
  expect(await within(screen.getByLabelText("组织任职人员")).findByText("合成员工（兼）")).toBeInTheDocument()
  fireEvent.click(screen.getByRole("button", { name: "查看档案" }))
  expect(open).toHaveBeenCalledWith(row, "2026-12-01")
  fireEvent.click(screen.getByRole("checkbox", { name: "包含下级部门" }))
  await waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.stringContaining("include_descendants=true"), expect.anything()))
  await within(screen.getByLabelText("组织任职人员")).findByText("合成员工（兼）")
  fireEvent.click(screen.getByTitle("2"))
  await waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.stringContaining("offset=20"), expect.anything()))
})
it("does not request a current tree for a future date", () => {
  const fetch = vi.fn(); vi.stubGlobal("fetch", fetch)
  render(<PeopleOrganizationView token="synthetic" asOf="2999-01-01" search="" onOpenPerson={vi.fn()} />)
  expect(screen.getByText(/组织架构仅支持当前和历史日期/)).toBeInTheDocument()
  expect(fetch).not.toHaveBeenCalled()
})
it("ignores a stale roster after the date changes", async () => {
  let resolveOld: ((value: Response) => void) | undefined
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes("/tree")) return Response.json(tree)
    if (url.includes("2020-01-01")) return new Promise<Response>((resolve) => { resolveOld = resolve })
    return Response.json({ as_of: "2021-01-01", items: [{ ...row, display_name: "新时点" }], total: 1 })
  }))
  const { rerender } = render(<PeopleOrganizationView token="synthetic" asOf="2020-01-01" search="" onOpenPerson={vi.fn()} />)
  await waitFor(() => expect(resolveOld).toBeDefined())
  rerender(<PeopleOrganizationView token="synthetic" asOf="2021-01-01" search="" onOpenPerson={vi.fn()} />)
  await screen.findByRole("complementary", { name: "人员组织树" })
  expect(await within(screen.getByLabelText("组织任职人员")).findByText("新时点（兼）")).toBeInTheDocument()
  await act(async () => resolveOld?.(Response.json({ as_of: "2020-01-01", items: [row], total: 1 })))
  expect(screen.queryByText("合成员工（兼）")).not.toBeInTheDocument()
})

it("lazily loads a leaf department, retains both assignment keys and appends pages", async () => {
  const open = vi.fn()
  const first = Array.from({ length: 20 }, (_, index) => ({ ...row, id: `primary:${index}`, relation_type: "primary", display_name: `合成${index}`, organization_id: "child" }))
  const fetch = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes("/tree")) return Response.json(tree)
    const params = new URL(url, "http://local").searchParams
    const child = params.get("organization_id") === "child"
    return Response.json({ as_of: "2026-12-01", items: child ? params.get("offset") === "20" ? [{ ...row, organization_id: "child", display_name: "合成0" }] : first : [], total: child ? 21 : 0 })
  })
  vi.stubGlobal("fetch", fetch)
  render(<PeopleOrganizationView token="synthetic" search="" onOpenPerson={open} />)
  await screen.findByRole("complementary", { name: "人员组织树" })
  await directory().findByText("合成部门")
  expect(fetch.mock.calls.some(([url]) => String(url).includes("organization_id=child"))).toBe(false)
  fireEvent.click(directory().getByText("合成部门"))
  await directory().findByText("合成0")
  fireEvent.click(directory().getByRole("button", { name: "加载更多人员" }))
  expect(await directory().findByRole("button", { name: /合成0（兼）/ })).toBeInTheDocument()
  expect(directory().getByRole("button", { name: /^合成0，/ })).toBeInTheDocument()
  fireEvent.click(directory().getByRole("button", { name: /合成0（兼）/ }))
  expect(open).toHaveBeenCalledWith(expect.objectContaining({ id: row.id, organization_id: "child" }), "2026-12-01")
  open.mockClear()
  fireEvent.keyDown(directory().getByRole("button", { name: /合成0（兼）/ }), { key: "Enter" })
  expect(open).toHaveBeenCalledTimes(1)
  expect(directory().queryByRole("button", { name: "加载更多人员" })).not.toBeInTheDocument()
})

it("searches roots, attaches matches to their actual department and highlights name and number", async () => {
  const fetch = vi.fn(async (input: RequestInfo | URL) => String(input).includes("/tree") ? Response.json(tree) : Response.json({ as_of: "2026-12-01", items: [{ ...row, display_name: "合成000员工", organization_id: "child", is_leader: true, is_hrbp: true }], total: 1 }))
  vi.stubGlobal("fetch", fetch)
  render(<PeopleOrganizationView token="synthetic" search="000" onOpenPerson={vi.fn()} />)
  await screen.findByRole("complementary", { name: "人员组织树" })
  expect(await directory().findByRole("button", { name: /合成000员工/ })).toBeInTheDocument()
  expect(directory().getAllByText("000", { selector: "mark" })).toHaveLength(2)
  expect(fetch.mock.calls.some(([url]) => String(url).includes("include_descendants=true") && String(url).includes("search=000"))).toBe(true)
  expect(fetch.mock.calls.some(([url]) => String(url).includes("organization_id=child"))).toBe(false)
  expect(await screen.findByRole("checkbox", { name: /是负责人/ })).toBeChecked()
  expect(screen.getByRole("checkbox", { name: /是HRBP/ })).toBeDisabled()
})

it("shows a retry for failed lazy loads and recovers without hiding the department", async () => {
  let broken = true
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    if (String(input).includes("/tree")) return Response.json(tree)
    if (broken) throw new Error("合成网络失败")
    return Response.json({ as_of: "2026-12-01", items: [row], total: 1 })
  }))
  render(<PeopleOrganizationView token="synthetic" search="" onOpenPerson={vi.fn()} />)
  await screen.findByRole("complementary", { name: "人员组织树" })
  await directory().findByRole("button", { name: "重试合成集团" })
  broken = false
  fireEvent.click(directory().getByRole("button", { name: "重试合成集团" }))
  expect(await directory().findByRole("button", { name: /合成员工（兼）/ })).toBeInTheDocument()
})

it("keeps the compact B row fields and full labels together, opening once by mouse or keyboard", async () => {
  const person = { ...row, display_name: "较长姓名用于验证省略", job_name: "人力资源系统平台产品专家" }
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    if (String(input).includes("/tree")) return Response.json(tree)
    if (String(input).endsWith("/avatar")) return new Response(null, { status: 204 })
    return Response.json({ as_of: "2026-12-01", items: [person], total: 1 })
  }))
  const open = vi.fn()
  render(<PeopleOrganizationView token="synthetic" search="" onOpenPerson={open} />)
  await screen.findByRole("complementary", { name: "人员组织树" })
  const button = await directory().findByRole("button", { name: `${person.display_name}（兼），${person.job_name}，000001` })
  expect(Array.from(button.children).map((child) => child.className)).toEqual([
    "people-directory-avatar", "people-directory-name", "people-directory-job", "people-directory-number",
  ])
  expect(within(button).getByTitle(`${person.display_name}（兼）`)).toBeInTheDocument()
  expect(within(button).getByTitle(person.job_name)).toBeInTheDocument()
  expect(within(button).getByText("（兼）")).toHaveClass("people-directory-concurrent")
  fireEvent.click(button)
  expect(open).toHaveBeenCalledExactlyOnceWith(person, "2026-12-01")
  open.mockClear()
  fireEvent.keyDown(button, { key: " " })
  expect(open).toHaveBeenCalledExactlyOnceWith(person, "2026-12-01")
})

it("ignores late search pages after search criteria change", async () => {
  const pending: ((value: Response) => void)[] = []
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input)
    if (url.includes("/tree")) return Response.json(tree)
    if (url.includes("search=old")) return new Promise<Response>((resolve) => pending.push(resolve))
    return Response.json({ as_of: "2026-12-01", items: [{ ...row, display_name: "new", organization_id: "child" }], total: 1 })
  }))
  const view = render(<PeopleOrganizationView token="synthetic" search="old" onOpenPerson={vi.fn()} />)
  await waitFor(() => expect(pending.length).toBeGreaterThan(0))
  view.rerender(<PeopleOrganizationView token="synthetic" search="new" onOpenPerson={vi.fn()} />)
  await screen.findByRole("complementary", { name: "人员组织树" })
  expect(await directory().findByRole("button", { name: /new/ })).toBeInTheDocument()
  await act(async () => pending.forEach((resolve) => resolve(Response.json({ as_of: "2026-12-01", items: [{ ...row, display_name: "old" }], total: 1 }))))
  expect(directory().queryByRole("button", { name: /old/ })).not.toBeInTheDocument()
})
