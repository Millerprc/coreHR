// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import {fireEvent,render,screen,within} from "@testing-library/react"
import {afterEach,expect,it,vi} from "vitest"
import {CandidatePanel} from "./CandidatePanel"

afterEach(()=>vi.unstubAllGlobals())

it("建档至少填一种联系方式，邮箱可单独提交，冲突显示在弹窗中",async()=>{
  const bodies:unknown[]=[]
  vi.stubGlobal("fetch",vi.fn(async(_url:RequestInfo|URL,init?:RequestInit)=>{
    if(init?.method==="POST"){
      bodies.push(JSON.parse(String(init.body)))
      return Response.json({message:"该邮箱已用于其他候选人"},{status:409})
    }
    return Response.json({items:[],total:0,limit:200,offset:0})
  }))
  render(<CandidatePanel token="synthetic" canAdmin/>)
  fireEvent.click(screen.getByRole("button",{name:"新建候选人"}))
  const dlg=within(await screen.findByRole("dialog"))
  fireEvent.change(dlg.getByLabelText("姓名"),{target:{value:"测试候选人"}})
  fireEvent.click(dlg.getByRole("button",{name:/保\s*存/}))
  await dlg.findByText("请填写手机号或邮箱")
  expect(bodies).toHaveLength(0)
  fireEvent.change(dlg.getByLabelText("邮箱"),{target:{value:"candidate@example.test"}})
  fireEvent.click(dlg.getByRole("button",{name:/保\s*存/}))
  await dlg.findByText("该邮箱已用于其他候选人")
  expect(bodies).toEqual([{display_name:"测试候选人",contact_payload:{mobile:null,email:"candidate@example.test"}}])
})
