// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { beforeEach, expect, it, vi } from "vitest"
import { PersonAttachmentPanel } from "./PersonAttachmentPanel"

const item = { id: "file1", filename: "合成简历.txt", size_bytes: 4, content_type: "text/plain", created_at: "2026-12-01T10:00:00Z" }
const endpoint = "/api/v1/workforce/persons/p1/attachments"
beforeEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

it("uploads only on confirmation to the local person endpoint, then reloads metadata", async () => {
  let saved = false
  const request = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
    if (init?.method === "POST") { saved = true; return Response.json(item, { status: 201 }) }
    return Response.json(saved ? [item] : [])
  })
  vi.stubGlobal("fetch", request)
  render(<PersonAttachmentPanel token="synthetic" personId="p1" canAdmin />)
  await waitFor(() => expect(request).toHaveBeenCalledTimes(1))
  const file = new File(["test"], item.filename, { type: "text/plain" })
  fireEvent.change(screen.getByLabelText("选择人员附件"), { target: { files: [file] } })
  expect(request).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByRole("button", { name: "上传附件" }))
  await screen.findByRole("cell", { name: item.filename })
  expect(request).toHaveBeenCalledWith(endpoint, expect.objectContaining({ method: "POST", body: file, headers: { Authorization: "Bearer synthetic", "Content-Type": "text/plain", "X-Filename": encodeURIComponent(item.filename) } }))
  await waitFor(() => expect(screen.getByRole("button", { name: "上传附件" })).toBeDisabled())
})

it("rejects unsupported and oversized files before upload", async () => {
  const request = vi.fn(async () => Response.json([])); vi.stubGlobal("fetch", request)
  render(<PersonAttachmentPanel token="synthetic" personId="p1" canAdmin />)
  await waitFor(() => expect(request).toHaveBeenCalledTimes(1))
  fireEvent.change(screen.getByLabelText("选择人员附件"), { target: { files: [new File(["test"], "unsafe.html")] } })
  expect(screen.getByText("支持PDF、DOCX、TXT、JPG、PNG格式")).toBeInTheDocument()
  const large = new File(["test"], "big.txt"); Object.defineProperty(large, "size", { value: 10 * 1024 * 1024 + 1 })
  fireEvent.change(screen.getByLabelText("选择人员附件"), { target: { files: [large] } })
  expect(screen.getByText("附件不能为空且不能超过10MiB")).toBeInTheDocument()
  expect(screen.getByRole("button", { name: "上传附件" })).toBeDisabled()
  expect(request).toHaveBeenCalledTimes(1)
})

it("keeps the chosen file when the server denies upload and exposes the real error", async () => {
  vi.stubGlobal("fetch", vi.fn(async (_input, init) => init?.method === "POST"
    ? Response.json({ message: "无权上传人员附件" }, { status: 403 }) : Response.json([])))
  render(<PersonAttachmentPanel token="synthetic" personId="p1" canAdmin />)
  await waitFor(() => expect(screen.getByRole("button", { name: /刷\s*新/ })).toBeEnabled())
  fireEvent.change(screen.getByLabelText("选择人员附件"), { target: { files: [new File(["test"], "synthetic.txt")] } })
  fireEvent.click(screen.getByRole("button", { name: "上传附件" }))
  expect(await screen.findByText("无权上传人员附件")).toBeInTheDocument()
  await waitFor(() => expect(screen.getByRole("button", { name: "上传附件" })).toBeEnabled())
})

it("read-only archive shows metadata without upload or raw-file actions", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => Response.json([item])))
  render(<PersonAttachmentPanel token="synthetic" personId="p1" canAdmin={false} />)
  expect(await screen.findByRole("cell", { name: item.filename })).toBeInTheDocument()
  expect(screen.queryByLabelText("选择人员附件")).not.toBeInTheDocument()
  expect(screen.queryByRole("button", { name: /下\s*载/ })).not.toBeInTheDocument()
})

it("downloads through the authenticated endpoint and preserves the Chinese filename", async () => {
  const request = vi.fn(async (url: string) => url.includes("/download?")
    ? new Response("synthetic attachment", { headers: { "Content-Type": "text/plain" } })
    : Response.json([item]))
  vi.stubGlobal("fetch", request)
  const create = vi.fn(() => "blob:synthetic"), revoke = vi.fn()
  vi.stubGlobal("URL", class extends URL { static createObjectURL = create; static revokeObjectURL = revoke })
  let filename = ""
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) { filename = this.download })
  render(<PersonAttachmentPanel token="synthetic" personId="p1" canAdmin />)
  fireEvent.click(await screen.findByRole("button", { name: /下\s*载/ }))
  await waitFor(() => expect(filename).toBe(item.filename))
  expect(request).toHaveBeenCalledWith(expect.stringContaining(`${endpoint}/file1/download?reason=`), expect.objectContaining({ headers: expect.objectContaining({ Authorization: "Bearer synthetic" }) }))
  expect(revoke).toHaveBeenCalledWith("blob:synthetic")
})

it("discards a late download after archive permissions are revoked", async () => {
  let finish!: (value: Response) => void
  vi.stubGlobal("fetch", vi.fn(async (url: string) => url.includes("/download?")
    ? new Promise<Response>((resolve) => { finish = resolve }) : Response.json([item])))
  const create = vi.fn(() => "blob:synthetic")
  vi.stubGlobal("URL", class extends URL { static createObjectURL = create })
  const { rerender } = render(<PersonAttachmentPanel token="synthetic" personId="p1" canAdmin />)
  fireEvent.click(await screen.findByRole("button", { name: /下\s*载/ }))
  await waitFor(() => expect(finish).toBeDefined())
  rerender(<PersonAttachmentPanel token="synthetic" personId="p1" canAdmin={false} />)
  await act(async () => { finish(new Response("synthetic")) })
  await waitFor(() => expect(screen.queryByRole("button", { name: /下\s*载/ })).not.toBeInTheDocument())
  expect(create).not.toHaveBeenCalled()
})
