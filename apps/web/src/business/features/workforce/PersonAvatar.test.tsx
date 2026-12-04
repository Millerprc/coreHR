// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// PEOPLE-AVATAR-20261201: 合成图片与授权请求，不读取真实头像。
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { PersonAvatar, PersonAvatarUpload } from "./PersonAvatar"
// 响应体必须用字节而不是 Blob：jsdom 环境里的 Blob 是 jsdom 自己的实现，
// undici 的 Response 构造器不认它（缺 .stream()），new Response(blob) 会直接抛错，
// 于是 mock 的 fetch 变成 reject，组件走 catch 分支、头像永远出不来。
// 这正是「本地过、CI 挂」的那类差异：CI 的 node 22 用 jsdom 的 Blob，
// 本地 node 26 用的是 Node 原生 Blob。改用字节后两边行为一致。
const png = () => new Response(new Uint8Array([137, 80, 78, 71]), { headers: { "Content-Type": "image/png" } })
beforeEach(() => {
  let sequence = 0
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => `blob:synthetic-${++sequence}`), revokeObjectURL: vi.fn() }))
})
afterEach(() => vi.restoreAllMocks())
it("uses authenticated binary requests, falls back when empty and removes upload without permission", async () => {
  const fetch = vi.fn(async () => new Response(null, { status: 204 })); vi.stubGlobal("fetch", fetch)
  render(<><PersonAvatar token="synthetic-token" personId="p1" name="合成人员" historical /><PersonAvatarUpload token="synthetic-token" personId="p1" canUpload={false} /></>)
  expect(screen.getByText("合")).toBeInTheDocument()
  await waitFor(() => expect(fetch).toHaveBeenCalledWith("/api/v1/workforce/persons/p1/avatar", expect.objectContaining({ headers: { Authorization: "Bearer synthetic-token" } })))
  expect(screen.queryByRole("button")).not.toBeInTheDocument()
  expect(screen.getByTitle("当前头像（非历史照片）")).toBeInTheDocument()
})
it("previews and confirms replacement, refreshing all mounted instances of the same person", async () => {
  const fetch = vi.fn(async (_url: RequestInfo | URL, init?: RequestInit) => init?.method === "PUT" ? Response.json({ version: "synthetic-v2" }) : png()); vi.stubGlobal("fetch", fetch)
  render(<><PersonAvatar token="synthetic" personId="p1" name="甲" /><PersonAvatar token="synthetic" personId="p1" name="乙" /><PersonAvatarUpload token="synthetic" personId="p1" canUpload /></>)
  await screen.findByAltText("甲头像")
  fireEvent.click(screen.getByRole("button", { name: "上传／更换头像" }))
  const file = new File(["synthetic"], "synthetic.png", { type: "image/png" })
  fireEvent.change(screen.getByLabelText("选择头像"), { target: { files: [file] } })
  expect(await screen.findByAltText("待上传头像预览")).toBeInTheDocument()
  expect(fetch.mock.calls.some(([, init]) => init?.method === "PUT")).toBe(false)
  fireEvent.click(screen.getByRole("button", { name: "确认上传" }))
  await waitFor(() => expect(fetch.mock.calls.filter(([, init]) => init?.method === "GET")).toHaveLength(4))
  expect(fetch).toHaveBeenCalledWith("/api/v1/workforce/persons/p1/avatar", expect.objectContaining({ method: "PUT", body: file, headers: { Authorization: "Bearer synthetic", "Content-Type": "image/png" } }))
  await waitFor(() => expect(URL.revokeObjectURL).toHaveBeenCalledTimes(3))
})
it("keeps the old avatar on upload failure and validates file size and type", async () => {
  vi.stubGlobal("fetch", vi.fn(async (_url: RequestInfo | URL, init?: RequestInit) => init?.method === "PUT" ? new Response(null, { status: 500 }) : png()))
  render(<><PersonAvatar token="synthetic" personId="p1" name="甲" /><PersonAvatarUpload token="synthetic" personId="p1" canUpload /></>)
  const old = (await screen.findByAltText("甲头像")).getAttribute("src")
  fireEvent.click(screen.getByRole("button", { name: "上传／更换头像" }))
  fireEvent.change(screen.getByLabelText("选择头像"), { target: { files: [new File(["x"], "x.svg", { type: "image/svg+xml" })] } })
  expect(screen.getByText("请选择 JPEG 或 PNG 图片")).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText("选择头像"), { target: { files: [new File([new Uint8Array(2 * 1024 * 1024 + 1)], "x.png", { type: "image/png" })] } })
  expect(screen.getByText("图片不能为空且不能超过 2 MiB")).toBeInTheDocument()
  fireEvent.change(screen.getByLabelText("选择头像"), { target: { files: [new File(["x"], "x.jpg", { type: "image/jpeg" })] } })
  fireEvent.click(screen.getByRole("button", { name: "确认上传" }))
  await screen.findByText(/请求失败/)
  expect(screen.getByAltText("甲头像")).toHaveAttribute("src", old)
})
it("ignores late images after switching person and revokes URLs on unmount", async () => {
  let resolve: ((response: Response) => void) | undefined
  vi.stubGlobal("fetch", vi.fn(async (url: RequestInfo | URL) => String(url).includes("/p1/") ? new Promise<Response>((done) => { resolve = done }) : png()))
  const view = render(<PersonAvatar token="synthetic" personId="p1" name="甲" />)
  await waitFor(() => expect(resolve).toBeDefined())
  view.rerender(<PersonAvatar token="synthetic" personId="p2" name="乙" />)
  await screen.findByAltText("乙头像")
  await act(async () => resolve?.(png()))
  expect(URL.createObjectURL).toHaveBeenCalledTimes(1)
  view.unmount()
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:synthetic-1")
})

it("clears pending preview when upload permission is withdrawn", async () => {
  const view = render(<PersonAvatarUpload token="synthetic" personId="p1" canUpload />)
  fireEvent.click(screen.getByRole("button", { name: "上传／更换头像" }))
  fireEvent.change(screen.getByLabelText("选择头像"), { target: { files: [new File(["x"], "x.png", { type: "image/png" })] } })
  await screen.findByAltText("待上传头像预览")
  view.rerender(<PersonAvatarUpload token="synthetic" personId="p1" canUpload={false} />)
  expect(screen.queryByAltText("待上传头像预览")).not.toBeInTheDocument()
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:synthetic-1")
})

it("clears old images after authorization is revoked on refresh", async () => {
  let deny = false
  vi.stubGlobal("fetch", vi.fn(async (_url: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method === "PUT") { deny = true; return Response.json({ version: "v2" }) }
    return deny ? new Response(null, { status: 403 }) : png()
  }))
  render(<><PersonAvatar token="synthetic" personId="p1" name="甲" /><PersonAvatarUpload token="synthetic" personId="p1" canUpload /></>)
  await screen.findByAltText("甲头像")
  fireEvent.click(screen.getByRole("button", { name: "上传／更换头像" }))
  fireEvent.change(screen.getByLabelText("选择头像"), { target: { files: [new File(["x"], "x.png", { type: "image/png" })] } })
  fireEvent.click(screen.getByRole("button", { name: "确认上传" }))
  await waitFor(() => expect(screen.queryByAltText("甲头像")).not.toBeInTheDocument())
  expect(URL.revokeObjectURL).toHaveBeenCalledWith("blob:synthetic-1")
})

it("retains the upload dialog during saving and displays the API validation message", async () => {
  let resolve: ((response: Response) => void) | undefined
  vi.stubGlobal("fetch", vi.fn(async () => new Promise<Response>((done) => { resolve = done })))
  render(<PersonAvatarUpload token="synthetic" personId="p1" canUpload />)
  fireEvent.click(screen.getByRole("button", { name: "上传／更换头像" }))
  fireEvent.change(screen.getByLabelText("选择头像"), { target: { files: [new File(["x"], "x.png", { type: "image/png" })] } })
  fireEvent.click(screen.getByRole("button", { name: "确认上传" }))
  fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape", code: "Escape", keyCode: 27 })
  expect(screen.getByRole("dialog")).toBeInTheDocument()
  await act(async () => resolve?.(Response.json({ message: "图片像素超过限制" }, { status: 422 })))
  expect(await screen.findByText("图片像素超过限制")).toBeInTheDocument()
})
