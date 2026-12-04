// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// PEOPLE-RESUME-20261201: 仅使用合成经历验证分区加载、必填及脱敏维护边界。
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { PersonnelSubrecordsPanel } from "./PersonnelSubrecordsPanel"

const personId = "synthetic-person"
const work = { id: "synthetic-work", effective_from: "2026-01-01", effective_to: null, work_start_date: "2025-01-01", work_end_date: null, masked_employer_name: "合成***", masked_job_title: "专*", masked_job_description: "职务***" }
function mockFetch(rows: unknown[] = []) {
  const mock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => Response.json(init?.method && init.method !== "GET" ? {} : rows))
  vi.stubGlobal("fetch", mock)
  return mock
}
describe("Personnel resume sections", () => {
  beforeEach(() => vi.restoreAllMocks())

  it.each(["work", "family"] as const)("keeps %s reveal open while a response is pending, including Escape", async (section) => {
    let finish!: (response: Response) => void
    const row = section === "work" ? work : { id: "synthetic-family", masked_name: "合*", relationship_code: "合成关系", effective_from: "2026-01-01", effective_to: null, is_emergency_contact: false }
    vi.stubGlobal("fetch", vi.fn(async (_url, init) => init?.method === "POST"
      ? new Promise<Response>((resolve) => { finish = resolve }) : Response.json([row])))
    render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin section={section} />)
    fireEvent.click((await screen.findAllByRole("button", { name: "查看明文" }))[0])
    fireEvent.change(screen.getByLabelText("查看原因"), { target: { value: "合成核验" } })
    fireEvent.click(screen.getByRole("button", { name: section === "work" ? /确\s*认/ : "确认查看" }))
    await waitFor(() => expect(finish).toBeDefined())
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape", code: "Escape", keyCode: 27 })
    expect(screen.getByLabelText("查看原因")).toBeInTheDocument()
    await act(async () => { finish(Response.json({ value: "合成等待结果" })) })
    expect(await screen.findByText("合成等待结果")).toBeInTheDocument()
  })

  it("loads only the selected section and creates a project with the requested fields", async () => {
    const mock = mockFetch()
    render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin section="project" />)
    await waitFor(() => expect(mock).toHaveBeenCalledTimes(1))
    expect(String(mock.mock.calls[0][0])).toBe(`/api/v1/workforce/persons/${personId}/project-experiences`)
    expect(screen.queryByRole("tab")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "新增项目经历" }))
    fireEvent.change(screen.getByLabelText("项目名称"), { target: { value: "合成项目" } })
    fireEvent.change(screen.getByLabelText("开始日期"), { target: { value: "2026-01-01" } })
    fireEvent.click(screen.getByRole("button", { name: /确\s*认/ }))
    await waitFor(() => expect(screen.getByLabelText("项目职责")).toHaveAttribute("aria-invalid", "true"))
    expect(mock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false)
    fireEvent.change(screen.getByLabelText("项目职责"), { target: { value: "合成项目职责" } })
    fireEvent.click(screen.getByRole("button", { name: /确\s*认/ }))
    await waitFor(() => expect(mock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true))
    const body = JSON.parse(String(mock.mock.calls.find(([, init]) => init?.method === "POST")?.[1]?.body))
    expect(body).toEqual({ project_name: "合成项目", project_responsibilities: "合成项目职责", project_start_date: "2026-01-01", project_end_date: null, effective_from: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/), change_reason: "新增项目经历" })
  })

  it("does not fetch or show experience tabs in sensitive section", async () => {
    const mock = mockFetch()
    render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin section="sensitive" />)
    await waitFor(() => expect(mock).toHaveBeenCalledTimes(4))
    expect(mock.mock.calls.some(([path]) => String(path).endsWith("/family-members"))).toBe(true)
    expect(mock.mock.calls.some(([path]) => /education|work-experiences|project-experiences|emergency-contacts/.test(String(path)))).toBe(false)
    expect(screen.queryByRole("tab", { name: /教育|工作|项目|家庭成员/ })).not.toBeInTheDocument()
  })

  it("corrects only supplied values without resubmitting masks or clearing blank encrypted fields", async () => {
    const mock = mockFetch([work])
    render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin section="work" />)
    fireEvent.click(await screen.findByRole("button", { name: /更\s*正/ }))
    expect(screen.getByLabelText("公司名称")).toHaveValue("")
    expect(screen.getByLabelText("职务描述")).toHaveValue("")
    fireEvent.change(screen.getByLabelText("职务描述"), { target: { value: "合成修订" } })
    fireEvent.click(screen.getByRole("button", { name: /确\s*认/ }))
    await waitFor(() => expect(screen.getByLabelText("操作原因")).toHaveAttribute("aria-invalid", "true"))
    fireEvent.change(screen.getByLabelText("操作原因"), { target: { value: "合成更正原因" } })
    fireEvent.click(screen.getByRole("button", { name: /确\s*认/ }))
    await waitFor(() => expect(mock.mock.calls.some(([, init]) => init?.method === "PATCH")).toBe(true))
    expect(JSON.parse(String(mock.mock.calls.find(([, init]) => init?.method === "PATCH")?.[1]?.body))).toEqual({ job_description: "合成修订", change_reason: "合成更正原因" })
  })

  it("requires a reveal reason and clears revealed text on changing person", async () => {
    const mock = vi.fn(async (_path: RequestInfo | URL, init?: RequestInit) => Response.json(init?.method === "POST" ? { value: "合成公司明文" } : [work]))
    vi.stubGlobal("fetch", mock)
    const view = render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin section="work" />)
    fireEvent.click((await screen.findAllByRole("button", { name: "查看明文" }))[0])
    fireEvent.click(screen.getByRole("button", { name: /确\s*认/ }))
    await waitFor(() => expect(screen.getByLabelText("查看原因")).toHaveAttribute("aria-invalid", "true"))
    fireEvent.change(screen.getByLabelText("查看原因"), { target: { value: "合成核验" } })
    fireEvent.click(screen.getByRole("button", { name: /确\s*认/ }))
    expect(await screen.findByText("合成公司明文")).toBeInTheDocument()
    expect(mock).toHaveBeenCalledWith(`/api/v1/workforce/persons/${personId}/sensitive-values/work_experience/${work.id}/employer_name/reveal`, expect.objectContaining({ method: "POST", body: JSON.stringify({ reason: "合成核验" }) }))
    view.rerender(<PersonnelSubrecordsPanel token="synthetic" personId="other-person" canAdmin section="work" />)
    expect(screen.queryByText("合成公司明文")).not.toBeInTheDocument()
  })

  it("expires records instead of deleting them and hides all writes for read-only users", async () => {
    const mock = mockFetch([work])
    const view = render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin section="work" />)
    fireEvent.click(await screen.findByRole("button", { name: /失\s*效/ }))
    fireEvent.change(screen.getByLabelText("失效日期"), { target: { value: "2026-12-01" } })
    fireEvent.change(screen.getByLabelText("操作原因"), { target: { value: "合成失效" } })
    fireEvent.click(screen.getByRole("button", { name: /确\s*认/ }))
    await waitFor(() => expect(mock).toHaveBeenCalledWith(`/api/v1/workforce/persons/${personId}/records/work_experience/${work.id}/expire`, expect.objectContaining({ method: "POST", body: JSON.stringify({ effective_to: "2026-12-01", reason: "合成失效" }) })))
    expect(mock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(false)
    view.rerender(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin={false} section="work" />)
    expect(screen.queryByRole("button", { name: /新增|更\s*正|失\s*效|查看明文/ })).not.toBeInTheDocument()
  })

  it("enforces education fields and a chronological date range", async () => {
    const mock = mockFetch()
    render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin section="education" />)
    fireEvent.click(screen.getByRole("button", { name: "新增教育情况" }))
    for (const [label, value] of [["学历", "SYNTHETIC_LEVEL"], ["学校全称", "合成学校"], ["专业", "合成专业"], ["学校经历内容", "合成学校经历"], ["开始日期", "2026-01-01"], ["结束日期（至今留空）", "2025-01-01"]]) fireEvent.change(screen.getByLabelText(label), { target: { value } })
    expect(screen.getByLabelText("学校经历内容")).toHaveAttribute("maxLength", "3000")
    fireEvent.click(screen.getByRole("button", { name: /确\s*认/ }))
    expect(await screen.findByText("结束日期不能早于开始日期")).toBeInTheDocument()
    expect(mock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false)
    fireEvent.change(screen.getByLabelText("结束日期（至今留空）"), { target: { value: "2026-02-01" } })
    fireEvent.click(screen.getByRole("button", { name: /确\s*认/ }))
    await waitFor(() => expect(mock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true))
    expect(JSON.parse(String(mock.mock.calls.find(([, init]) => init?.method === "POST")?.[1]?.body))).toMatchObject({ education_description: "合成学校经历", study_end_date: "2026-02-01" })
  })

  it("closes sensitive dialogs if administration permission is withdrawn", async () => {
    mockFetch([work])
    const view = render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin section="work" />)
    fireEvent.click((await screen.findAllByRole("button", { name: "查看明文" }))[0])
    expect(screen.getByLabelText("查看原因")).toBeInTheDocument()
    view.rerender(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin={false} section="work" />)
    expect(screen.queryByLabelText("查看原因")).not.toBeInTheDocument()
  })
})
