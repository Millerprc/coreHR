// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { selectContact } from "./FixedContactFields"
import { PersonnelSubrecordsPanel } from "./PersonnelSubrecordsPanel"
import type { PersonContact } from "./types"

const row: PersonContact = { id:"email-first", contact_type:"personal_email", masked_contact_value:"a***@example.test",
  is_primary:false, effective_from:"2000-01-01", effective_to:null }

describe("员工固定联系方式", () => {
  it("按时点及主记录选择值，不猜测多条同类记录", () => {
    const old = {...row,id:"old",effective_to:"2024-05-04"}, future = {...row,id:"future",effective_from:"2030-01-01"}
    expect(selectContact([old,future],"personal_email","2024-05-04").record?.id).toBe("old")
    expect(selectContact([old,future],"personal_email","2024-05-05").record).toBeUndefined()
    expect(selectContact([old,row,future],"personal_email","2024-05-05").record).toBe(row)
    expect(selectContact([row,{...row,id:"second"}],"personal_email","2024-05-05").ambiguous).toBe(true)
    expect(selectContact([row,{...row,id:"primary",is_primary:true}],"personal_email","2024-05-05").record?.id).toBe("primary")
  })

  it("填写、修改及确认清空，无权读取明文时编辑不会带入掩码，也不丢失另一字段的草稿", async () => {
    let contacts: PersonContact[] = []
    const writes: unknown[] = []
    const mock = vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (String(url).endsWith("/personal-contact-fields/personal_email") && init?.method === "PUT") {
        const body = JSON.parse(String(init.body)); writes.push(body)
        contacts = body.value ? [{...row,id:"email-"+writes.length}] : []
        return new Response(null,{status:204})
      }
      return Response.json(String(url).endsWith("/contacts") ? contacts : [])
    })
    vi.stubGlobal("fetch", mock)
    render(<PersonnelSubrecordsPanel section="sensitive" token="synthetic" personId="employee-a" canAdmin={false} canEditPersonalContacts />)
    expect(screen.queryByRole("button",{name:"新增工作联系方式"})).toBeNull()
    fireEvent.change(await screen.findByRole("textbox",{name:"个人手机号"}),{target:{value:"13000000000"}})
    fireEvent.change(screen.getByRole("textbox",{name:"个人邮箱"}),{target:{value:"a@example.test"}})
    fireEvent.click(screen.getByRole("button",{name:"保存个人邮箱"}))
    fireEvent.click(await screen.findByRole("button",{name:"编辑个人邮箱"}))
    expect(screen.getByRole("textbox",{name:"个人邮箱"})).toHaveValue("")
    fireEvent.change(screen.getByRole("textbox",{name:"个人邮箱"}),{target:{value:"b@example.test"}})
    fireEvent.click(screen.getByRole("button",{name:"保存个人邮箱"}))
    fireEvent.click(await screen.findByRole("button",{name:"清空个人邮箱"}))
    expect(writes).toHaveLength(2)
    fireEvent.click(await screen.findByRole("button",{name:"确认清空"}))
    await waitFor(() => expect(screen.getByRole("textbox",{name:"个人邮箱"})).toHaveValue(""))
    expect(screen.getByRole("textbox",{name:"个人手机号"})).toHaveValue("13000000000")
    expect(writes).toEqual([{value:"a@example.test",expected_id:null},{value:"b@example.test",expected_id:"email-1"},{value:null,expected_id:"email-2"}])
    expect(mock.mock.calls.some(([url]) => String(url).endsWith("/reveal"))).toBe(false)
  })

  it("只读时点显示当时的联系方式，不自动读取其他历史明文", async () => {
    const mock = vi.fn(async (url: RequestInfo | URL) => {
      if (String(url).endsWith("/contacts")) return Response.json([
        {...row,id:"old",effective_to:"2020-01-01"}, {...row,id:"new",effective_from:"2020-01-02"},
      ])
      if (String(url).includes("/old/contact_value/reveal")) return Response.json({value:"old@example.test"})
      return Response.json([])
    })
    vi.stubGlobal("fetch",mock)
    render(<PersonnelSubrecordsPanel section="sensitive" token="synthetic" personId="employee-a" asOf="2020-01-01" canAdmin={false} autoReveal />)
    expect(await screen.findByText("old@example.test")).toBeVisible()
    expect(screen.queryByRole("button",{name:"编辑个人邮箱"})).toBeNull()
    expect(mock.mock.calls.some(([url]) => String(url).includes("/new/contact_value/reveal"))).toBe(false)
  })

  it("已授权编辑回填明文，保存冲突保留输入并显示原因", async () => {
    vi.stubGlobal("fetch",vi.fn(async (url: RequestInfo | URL, init?: RequestInit) => {
      if (String(url).endsWith("/contacts")) return Response.json([row])
      if (String(url).endsWith("/reveal")) return Response.json({value:"first@example.test"})
      if (init?.method === "PUT") return Response.json({message:"资料已被其他人更新，请重新打开档案"},{status:409})
      return Response.json([])
    }))
    render(<PersonnelSubrecordsPanel section="sensitive" token="synthetic" personId="employee-a" canAdmin autoReveal canEditPersonalContacts />)
    await screen.findByText("first@example.test")
    fireEvent.click(screen.getByRole("button",{name:"编辑个人邮箱"}))
    const input = screen.getByRole("textbox",{name:"个人邮箱"})
    expect(input).toHaveValue("first@example.test")
    fireEvent.change(input,{target:{value:"replacement@example.test"}})
    fireEvent.click(screen.getByRole("button",{name:"保存个人邮箱"}))
    expect(await screen.findByText("资料已被其他人更新，请重新打开档案")).toBeVisible()
    expect(input).toHaveValue("replacement@example.test")
  })

  it("普通管理权限不隐含固定字段写入权限", async () => {
    vi.stubGlobal("fetch",vi.fn(async () => Response.json([])))
    render(<PersonnelSubrecordsPanel section="sensitive" token="synthetic" personId="employee-a" canAdmin />)
    expect(await screen.findByRole("button",{name:"新增工作联系方式"})).toBeVisible()
    expect(screen.getByText("个人手机号")).toBeVisible()
    expect(screen.queryByRole("textbox",{name:"个人手机号"})).toBeNull()
  })
})
