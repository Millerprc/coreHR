// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// PEOPLE-FAMILY-20261201: 合成家庭成员；不读取或修改真实人员数据。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { PersonnelSubrecordsPanel } from "./PersonnelSubrecordsPanel"

const personId = "synthetic-person"
const family = { id: "synthetic-family", masked_name: "合*", relationship_code: "SYNTHETIC_RELATION", masked_phone: "130****0000", masked_occupation: "合成**", masked_notes: "备注**", is_emergency_contact: true, effective_from: "2026-01-01", effective_to: null }
function setup() {
  const mock = vi.fn(async (path: RequestInfo | URL, init?: RequestInit) => Response.json(String(path).includes("/reveal") ? { value: "synthetic-plaintext" } : init?.method === "GET" ? [family] : {}))
  vi.stubGlobal("fetch", mock)
  render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} canAdmin section="family" />)
  return mock
}
describe("Family member first-level panel", () => {
  beforeEach(() => vi.restoreAllMocks())

  it("loads family only, without a nested tab or copying emergency contacts", async () => {
    const mock = setup()
    expect(await screen.findByText("130****0000")).toBeInTheDocument()
    expect(mock).toHaveBeenCalledTimes(1)
    expect(mock.mock.calls[0][0]).toBe(`/api/v1/workforce/persons/${personId}/family-members`)
    expect(screen.queryByRole("tab")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "新增家庭成员" }))
    for (const [label, value] of [["姓名", "合成人员"], ["家庭成员关系", "SYNTHETIC_RELATION"], ["联系方式", "synthetic-phone"], ["职业", "合成职业"], ["备注", "合成备注"], ["变更原因", "合成新增"]]) fireEvent.change(screen.getByLabelText(label), { target: { value } })
    fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }))
    await waitFor(() => expect(mock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(true))
    expect(JSON.parse(String(mock.mock.calls.find(([, init]) => init?.method === "POST")?.[1]?.body))).toMatchObject({ name: "合成人员", phone: "synthetic-phone", occupation: "合成职业", notes: "合成备注", is_emergency_contact: false })
    expect(mock.mock.calls.some(([path]) => String(path).includes("emergency-contacts"))).toBe(false)
  })

  it("transmits a false emergency flag without clearing existing encrypted values", async () => {
    const mock = setup()
    fireEvent.click(await screen.findByRole("button", { name: /更\s*正/ }))
    expect(screen.getByLabelText("联系方式")).toHaveValue("")
    expect(screen.getByRole("switch", { name: "是否紧急联系人" })).toBeChecked()
    fireEvent.click(screen.getByRole("switch", { name: "是否紧急联系人" }))
    fireEvent.change(screen.getByLabelText("操作原因"), { target: { value: "合成更正" } })
    fireEvent.click(screen.getByRole("button", { name: "保存更正" }))
    await waitFor(() => expect(mock.mock.calls.some(([, init]) => init?.method === "PATCH")).toBe(true))
    expect(JSON.parse(String(mock.mock.calls.find(([, init]) => init?.method === "PATCH")?.[1]?.body))).toEqual({ is_emergency_contact: false, change_reason: "合成更正" })
  })

  it("clears encrypted optional fields only by explicit checkbox", async () => {
    const mock = setup()
    fireEvent.click(await screen.findByRole("button", { name: /更\s*正/ }))
    fireEvent.click(screen.getByRole("checkbox", { name: "清空已保存的联系方式" }))
    fireEvent.change(screen.getByLabelText("操作原因"), { target: { value: "合成清空" } })
    fireEvent.click(screen.getByRole("button", { name: "保存更正" }))
    await waitFor(() => expect(mock.mock.calls.some(([, init]) => init?.method === "PATCH")).toBe(true))
    expect(JSON.parse(String(mock.mock.calls.find(([, init]) => init?.method === "PATCH")?.[1]?.body))).toEqual({ phone: null, change_reason: "合成清空" })
  })

  it("reveals new encrypted fields through the audited family endpoint", async () => {
    const mock = setup()
    fireEvent.click((await screen.findAllByRole("button", { name: "查看明文" }))[1])
    fireEvent.change(screen.getByLabelText("查看原因"), { target: { value: "合成核验" } })
    fireEvent.click(screen.getByRole("button", { name: "确认查看" }))
    expect(await screen.findByText("synthetic-plaintext")).toBeInTheDocument()
    expect(mock).toHaveBeenCalledWith(`/api/v1/workforce/persons/${personId}/sensitive-values/family_member/${family.id}/phone/reveal`, expect.objectContaining({ method: "POST", body: JSON.stringify({ reason: "合成核验" }) }))
  })
})
