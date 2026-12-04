// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, expect, it, vi } from "vitest"
import { ReceivedResumeField } from "./ReceivedResumeField"

afterEach(()=>vi.unstubAllGlobals())
it("新版本还没上传完成时，登记表不再持有旧简历 ID",async()=>{
  let finish!:(r:Response)=>void
  vi.stubGlobal("fetch",vi.fn((_url:string,init?:RequestInit)=>init?.method==="POST"
    ? new Promise<Response>(resolve=>{finish=resolve})
    : Promise.resolve(Response.json({items:[{id:"old",name:"同名.pdf",updated_at:""}]}))))
  const change=vi.fn()
  render(<ReceivedResumeField token="synthetic" candidate="one" value="old" onChange={change}/>)
  const input=screen.getByLabelText("上传新版本")
  await waitFor(()=>expect(input).toBeEnabled())
  fireEvent.change(input,{target:{files:[new File(["synthetic"],"同名.pdf",{type:"application/pdf"})]}})
  expect(change.mock.calls).toEqual([[undefined]])
  finish(Response.json({id:"new",name:"同名.pdf",updated_at:""}))
  await waitFor(()=>expect(change.mock.calls).toEqual([[undefined],["new"]]))
})
