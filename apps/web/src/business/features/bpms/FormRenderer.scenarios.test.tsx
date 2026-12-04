// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-SCENARIOS-20261201: synthetic relation choices must not couple preboarding to current employment.
import { fireEvent, render, screen } from "@testing-library/react"
import { beforeEach, expect, it, vi } from "vitest"
import { apiRequest } from "../../client"
import { emptyDefinition, newField } from "./designer"
import { FormRenderer } from "./FormRenderer"

vi.mock("../../client",()=>({apiRequest:vi.fn()}))
vi.mock("./DirectorySelect",()=>({DirectorySelect:({kind,personId,label,onChange}:{kind:string;personId?:string;label?:string;onChange:(value:string)=>void})=><button data-person-id={personId} onClick={()=>onChange("new-person")}>{label??kind}</button>}))
beforeEach(()=>vi.clearAllMocks())

it("selects preboarding person without requiring a current employment snapshot",()=>{
  const onChange=vi.fn()
  render(<FormRenderer token="test" definition={{...emptyDefinition(),adapter:"preboarding",fields:[{...newField("person"),key:"person_id"}]}} values={{}} onChange={onChange}/>)
  fireEvent.click(screen.getByRole("button",{name:"person"}))
  expect(onChange).toHaveBeenCalledWith({person_id:"new-person"})
  expect(apiRequest).not.toHaveBeenCalled()
})

it("clears dependent relation selections when person changes",()=>{
  const onChange=vi.fn()
  const fields=[{...newField("person"),key:"person_id"},{...newField("employment"),key:"employment_id"},{...newField("agreement"),key:"agreement_relationship_id"},{...newField("contract"),key:"contract_id"},{...newField("employee_type"),key:"employee_type_code"}]
  render(<FormRenderer token="test" definition={{...emptyDefinition(),fields}} values={{person_id:"old-person",employment_id:"employment-old",agreement_relationship_id:"agreement-old",contract_id:"contract-old",employee_type_code:"REGULAR"}} onChange={onChange}/>)
  for(const kind of ["employment","agreement","contract"]) expect(screen.getByRole("button",{name:kind})).toHaveAttribute("data-person-id","old-person")
  fireEvent.click(screen.getByRole("button",{name:"person"}))
  expect(onChange).toHaveBeenCalledWith({person_id:"new-person",employee_type_code:"REGULAR"})
})

it("uses persisted reference labels in readonly business forms",()=>{
  render(<FormRenderer token="test" definition={{...emptyDefinition(),fields:[{...newField("contract"),key:"contract_id"}]}} values={{contract_id:"internal-id"}} labels={{contract_id:"劳动合同（合成数据）"}} onChange={vi.fn()} disabled/>)
  expect(screen.getByText("劳动合同（合成数据）")).toBeInTheDocument()
})
