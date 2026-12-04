// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: field visibility and readonly behavior use synthetic data only.
import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"
import { emptyDefinition, newField } from "./designer"
import { FormRenderer } from "./FormRenderer"
describe("BPMS form renderer",()=>{
  it("hides conditional fields and respects node permissions",()=>{
    const definition={...emptyDefinition(),fields:[{...newField("text"),key:"secret",label:"不应显示",visible_when:{mode:"all" as const,rules:[{field:"toggle",operator:"eq" as const,value:true}]}},{...newField("text"),key:"name",label:"只读名称"}]}
    render(<FormRenderer token="synthetic" definition={definition} values={{name:"合成员工"}} permissions={{name:"readonly"}} onChange={vi.fn()}/> )
    expect(screen.queryByText("不应显示")).not.toBeInTheDocument()
    expect(screen.getByDisplayValue("合成员工")).toBeDisabled()
  })
  it("does not pretend unsupported attachments work",()=>{
    render(<FormRenderer token="synthetic" definition={{...emptyDefinition(),fields:[newField("attachment")]}} values={{}} onChange={vi.fn()}/> )
    expect(screen.getByText("附件尚未接入安全存储，不能提交此字段")).toBeInTheDocument()
  })
})
