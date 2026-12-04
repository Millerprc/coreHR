// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import {fireEvent,render,screen,waitFor} from "@testing-library/react"
import {afterEach,expect,it,vi} from "vitest"
import {AssignmentLocations} from "./AssignmentLocations"

afterEach(()=>vi.unstubAllGlobals())
it("主职与兼岗分开显示，修改兼岗工作地时只提交那一条关系",async()=>{
  const writes:Record<string,unknown>[]=[]
  const items=["primary","concurrent"].map(t=>({id:t,relation_type:t,organization:"测试组织",job:null,work_location_name:null,work_location_code:null}))
  vi.stubGlobal("fetch",vi.fn(async(_url:unknown,init?:RequestInit)=>{
    if(init?.method==="PUT"){writes.push(JSON.parse(String(init.body)));return new Response(null,{status:204})}
    return Response.json({items,options:[{label:"杭州",value:"HANGZHOU"}]})
  }))
  render(<AssignmentLocations token="test" person="test" editable/>)
  fireEvent.click((await screen.findAllByRole("button",{name:"维护工作地"}))[1])
  fireEvent.mouseDown(screen.getByRole("combobox"))
  fireEvent.click(await screen.findByText("杭州",{selector:".ant-select-item-option-content"}))
  fireEvent.click(screen.getByRole("button",{name:/保\s*存/}))
  await waitFor(()=>expect(writes).toHaveLength(1))
  expect(writes[0]).toMatchObject({relation_type:"concurrent",relation_id:"concurrent",work_location_code:"HANGZHOU"})
})
