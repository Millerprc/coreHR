// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { fireEvent, render, screen } from "@testing-library/react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import BusinessApp from "./BusinessApp"
import { storedToken, storeToken } from "./client"


describe("BusinessApp login", () => {
  beforeEach(() => sessionStorage.clear())
  afterEach(() => {vi.unstubAllGlobals(); window.history.replaceState(null,"",window.location.pathname)})

  it("requires administrator credentials before business data is shown", () => {
    render(<BusinessApp />)

    expect(screen.getByText("coreHR 工作台")).toBeInTheDocument()
    expect(screen.getByLabelText("账号")).toBeInTheDocument()
    expect(screen.getByLabelText("密码")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: /登\s*录/ })).toBeInTheDocument()
  })

  it("requires a first password change even for a screening deep link and clears the revoked session",async()=>{
    const profile={must_change_password:true,roles:["RESUME_REVIEWER"],permissions:[]}
    const fetch=vi.fn(async(path:RequestInfo|URL, options?:RequestInit)=>{
      if(path==="/api/v1/auth/me") return Response.json(profile)
      if(path==="/api/v1/auth/change-initial-password" && options?.method==="POST")return new Response(null,{status:204})
      throw new Error("unexpected request")
    })
    vi.stubGlobal("fetch",fetch)
    storeToken("test-only")
    window.history.replaceState(null,"","#resume-screening/00000000-0000-4000-8000-000000000014")
    render(<BusinessApp/>)
    await screen.findByRole("heading",{name:"设置新密码"})
    fireEvent.change(screen.getByLabelText("新密码",{exact:true}),{target:{value:"synthetic-long-pass"}})
    fireEvent.change(screen.getByLabelText("确认新密码"),{target:{value:"does-not-match"}})
    fireEvent.click(screen.getByRole("button",{name:"确认修改"}))
    expect(await screen.findByText("两次输入的密码不一致")).toBeInTheDocument()
    expect(fetch).toHaveBeenCalledTimes(1)
    fireEvent.change(screen.getByLabelText("确认新密码"),{target:{value:"synthetic-long-pass"}})
    fireEvent.click(screen.getByRole("button",{name:"确认修改"}))
    expect(await screen.findByText("密码已修改，请使用新密码重新登录。")).toBeVisible()
    expect(storedToken()).toBeNull()
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(fetch.mock.calls[1][1]?.body).toBe(JSON.stringify({new_password:"synthetic-long-pass"}))
  })
  it("discards the existing view if the server revoked the session while the tab was away",async()=>{
    const fetch=vi.fn().mockResolvedValueOnce(Response.json({must_change_password:true}))
      .mockResolvedValueOnce(Response.json({message:"请重新登录"},{status:401}))
    vi.stubGlobal("fetch",fetch)
    storeToken("test-only")
    render(<BusinessApp/>)
    await screen.findByRole("heading",{name:"设置新密码"})
    fireEvent.focus(window)
    await screen.findByRole("heading",{name:"coreHR 工作台"})
    expect(storedToken()).toBeNull()
    expect(screen.queryByRole("heading",{name:"设置新密码"})).toBeNull()
  })
})
