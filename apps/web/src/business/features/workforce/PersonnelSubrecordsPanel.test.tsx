// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { PersonnelSubrecordsPanel } from "./PersonnelSubrecordsPanel"


const personId = "60000000-0000-0000-0000-000000000009"
const documentId = "62000000-0000-0000-0000-000000000009"


describe("PersonnelSubrecordsPanel", () => {
  beforeEach(() => vi.restoreAllMocks())

  it("selects an existing family record without copying or re-entering personal data", async () => {
    const member = {id:"family-1",masked_name:"合*",masked_phone:"13****21",relationship_code:"配偶",
      effective_from:"2000-01-01",effective_to:null,is_emergency_contact:false}
    const mock = vi.fn(async (url:RequestInfo | URL, init?:RequestInit) => {
      if (String(url).endsWith("/emergency-contacts") && init?.method === "POST") {
        expect(JSON.parse(String(init.body))).toEqual({family_member_id:member.id,change_reason:"本人指定"})
        member.is_emergency_contact = true
        return Response.json(member)
      }
      if (String(url).endsWith("/family-members/family-1") && init?.method === "PATCH") {
        expect(JSON.parse(String(init.body))).toMatchObject({is_emergency_contact:false})
        member.is_emergency_contact = false
        return Response.json(member)
      }
      return Response.json(String(url).endsWith("/family-members") ? [member] : [])
    })
    vi.stubGlobal("fetch",mock)
    render(<PersonnelSubrecordsPanel section="sensitive" token="synthetic" personId={personId} canAdmin/>)
    fireEvent.click(await screen.findByRole("button",{name:"新增紧急联系人"}))
    expect(screen.queryByRole("textbox",{name:"姓名"})).toBeNull()
    fireEvent.mouseDown(screen.getByRole("combobox",{name:"选择家庭成员"}))
    fireEvent.click(await screen.findByTitle("合* · 配偶 · 13****21"))
    fireEvent.change(screen.getByLabelText("变更原因"),{target:{value:"本人指定"}})
    fireEvent.click(screen.getByRole("button",{name:/保\s*存/}))
    expect(await screen.findByRole("button",{name:"取消紧急联系人"})).toBeInTheDocument()
    expect(screen.getByText("13****21")).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button",{name:"取消紧急联系人"}))
    fireEvent.click(await screen.findByRole("button",{name:"确认移除"}))
    await waitFor(() => expect(screen.queryByRole("button",{name:"取消紧急联系人"})).toBeNull())
    expect(member.is_emergency_contact).toBe(false)
  })

  it("puts documents before contact information in the basic profile", async () => {
    vi.stubGlobal("fetch",vi.fn(async () => Response.json([])))
    render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} section="sensitive" canAdmin={false}/>)
    await screen.findByText("个人邮箱")
    expect(screen.getAllByText("未填写")).toHaveLength(2)
    expect(screen.getAllByRole("separator").map(section => section.textContent)).toEqual(
      ["证件","联系方式","地址","紧急联系人"])
  })

  it.each(["工作联系方式","地址","紧急联系人"])("opens the %s form from its own add icon only for editors", async label => {
    vi.stubGlobal("fetch",vi.fn(async () => Response.json([])))
    const props = {token:"synthetic",personId,section:"sensitive" as const}
    const {rerender} = render(<PersonnelSubrecordsPanel {...props} canAdmin={false}/>)
    const name = "新增"+label
    expect(screen.queryByRole("button",{name})).toBeNull()
    rerender(<PersonnelSubrecordsPanel {...props} canAdmin/>)
    const button = await screen.findByRole("button",{name})
    expect(button.closest(".ant-table-placeholder")).not.toBeNull()
    fireEvent.click(button)
    expect(await screen.findByRole("dialog",{name})).toContainElement(screen.getByRole("button",{name:/保\s*存/}))
  })

  it("keeps the add action in the table footer after a contact exists", async () => {
    vi.stubGlobal("fetch",vi.fn(async (url: RequestInfo | URL) => Response.json(
      String(url).endsWith("/contacts") ? [{id:"example",contact_type:"work_email",masked_contact_value:"a***@example.test",effective_from:"2026-01-01"}] : [])))
    render(<PersonnelSubrecordsPanel token="synthetic" personId={personId} section="sensitive" canAdmin/>)
    expect((await screen.findByRole("button",{name:"新增工作联系方式"})).closest(".ant-table-footer")).not.toBeNull()
  })

  it("opens personal contacts in basic information, revealing only with explicit permission", async () => {
    const fetchMock = vi.fn(async (url: RequestInfo | URL) => {
      const path = String(url)
      if (path.endsWith("/contacts")) return Response.json([{ id:"synthetic-phone", contact_type:"personal_phone",
        masked_contact_value:"130****0000", is_primary:true, effective_from:"2020-01-01", effective_to:null }])
      if (path.endsWith("/contact_value/reveal")) return Response.json({value:"13000000000"})
      return Response.json([])
    })
    vi.stubGlobal("fetch",fetchMock)
    const props = {token:"synthetic",personId,section:"sensitive" as const,canAdmin:false}
    const {rerender} = render(<PersonnelSubrecordsPanel {...props} />)
    expect(await screen.findByText("130****0000")).toBeVisible()
    expect(screen.getByText("个人邮箱")).toBeVisible()
    expect(screen.getByText("未填写")).toBeVisible()
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/reveal"))).toBe(false)
    rerender(<PersonnelSubrecordsPanel {...props} autoReveal />)
    expect(await screen.findByText("13000000000")).toBeVisible()
    expect(screen.queryByRole("button",{name:"查看明文"})).toBeNull()
    rerender(<PersonnelSubrecordsPanel {...props} />)
    expect(screen.queryByText("13000000000")).toBeNull()
  })

  it("keeps sensitive values masked until an audited reveal reason is submitted", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input)
      if (path.includes("/sensitive-values/document/") && init?.method === "POST") {
        expect(JSON.parse(String(init.body))).toEqual({ reason: "Synthetic verification" })
        return Response.json({ value: "SYN199001010001" })
      }
      if (path.endsWith(`/workforce/persons/${personId}/documents`)) {
        return Response.json([{
          id: documentId,
          person_id: personId,
          document_type_code: "SYNTHETIC_ID",
          masked_document_number: "SYN********0001",
          issuing_country_code: "CN",
          issue_date: null,
          expiry_date: null,
          is_primary: true,
          verification_status: "unverified",
          effective_from: "2026-08-12",
          effective_to: null,
        }])
      }
      return Response.json([])
    })
    vi.stubGlobal("fetch", fetchMock)

    render(<PersonnelSubrecordsPanel token="synthetic-token" personId={personId} canAdmin />)

    expect(await screen.findByText("SYN********0001")).toBeInTheDocument()
    expect(screen.queryByText("SYN199001010001")).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole("button", { name: "查看明文" }))
    fireEvent.change(screen.getByLabelText("查看原因"), { target: { value: "Synthetic verification" } })
    fireEvent.click(screen.getByRole("button", { name: "确认查看" }))

    expect(await screen.findByText("SYN199001010001")).toBeInTheDocument()
  })

  it("expires a sensitive record without deleting it", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input)
      if (path.endsWith(`/records/document/${documentId}/expire`) && init?.method === "POST") {
        expect(JSON.parse(String(init.body))).toEqual({
          effective_to: "2026-08-31",
          reason: "Synthetic expiry",
        })
        return Response.json({})
      }
      if (path.endsWith(`/workforce/persons/${personId}/documents`)) {
        return Response.json([{
          id: documentId,
          person_id: personId,
          document_type_code: "SYNTHETIC_ID",
          masked_document_number: "SYN********0001",
          issuing_country_code: "CN",
          issue_date: null,
          expiry_date: null,
          is_primary: true,
          verification_status: "verified",
          effective_from: "2026-08-12",
          effective_to: null,
        }])
      }
      return Response.json([])
    })
    vi.stubGlobal("fetch", fetchMock)

    render(<PersonnelSubrecordsPanel token="synthetic-token" personId={personId} canAdmin />)

    fireEvent.click(await screen.findByRole("button", { name: /失\s*效/ }))
    fireEvent.change(screen.getByLabelText("失效日期"), { target: { value: "2026-08-31" } })
    fireEvent.change(screen.getByLabelText("操作原因"), { target: { value: "Synthetic expiry" } })
    fireEvent.click(screen.getByRole("button", { name: "确认失效" }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      `/api/v1/workforce/persons/${personId}/records/document/${documentId}/expire`,
      expect.objectContaining({ method: "POST" }),
    ))
  })

  it("corrects a document while keeping its current plaintext masked", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const path = String(input)
      if (path.endsWith(`/documents/${documentId}`) && init?.method === "PATCH") {
        expect(JSON.parse(String(init.body))).toEqual({
          expiry_date: "2027-08-31",
          change_reason: "Synthetic correction",
        })
        return Response.json({})
      }
      if (path.endsWith(`/workforce/persons/${personId}/documents`)) {
        return Response.json([{
          id: documentId,
          person_id: personId,
          document_type_code: "SYNTHETIC_ID",
          masked_document_number: "SYN********0001",
          issuing_country_code: "CN",
          issue_date: "2026-01-01",
          expiry_date: null,
          is_primary: true,
          verification_status: "verified",
          effective_from: "2026-08-12",
          effective_to: null,
        }])
      }
      return Response.json([])
    })
    vi.stubGlobal("fetch", fetchMock)

    render(<PersonnelSubrecordsPanel token="synthetic-token" personId={personId} canAdmin />)

    fireEvent.click(await screen.findByRole("button", { name: /更\s*正/ }))
    expect(screen.getByLabelText("新证件号码")).toHaveValue("")
    fireEvent.change(screen.getByLabelText("到期日期"), { target: { value: "2027-08-31" } })
    fireEvent.change(screen.getByLabelText("操作原因"), { target: { value: "Synthetic correction" } })
    fireEvent.click(screen.getByRole("button", { name: "保存更正" }))

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      `/api/v1/workforce/persons/${personId}/documents/${documentId}`,
      expect.objectContaining({ method: "PATCH" }),
    ))
  })
})
