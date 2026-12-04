// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// PEOPLE-AVATAR-20261201: 头像走授权二进制接口；只同步刷新通知，不缓存人员图片或令牌。
import { Alert, Avatar, Button, Modal, Space, Typography } from "antd"
import { useEffect, useRef, useState } from "react"
import { ApiClientError } from "../../client"

const updates = new EventTarget()
interface Props { token: string; personId: string; name?: string | null; size?: number; historical?: boolean }
export function PersonAvatar(props: Props) {
  return <AvatarImage key={`${props.token}:${props.personId}`} {...props} />
}
function AvatarImage({ token, personId, name, size = 28, historical = false }: Props) {
  const [src, setSrc] = useState<string>()
  const [error, setError] = useState(false)
  const [revision, setRevision] = useState(0)
  const url = useRef<string | undefined>(undefined)
  useEffect(() => {
    const notify = (event: Event) => { if ((event as CustomEvent<string>).detail === personId) setRevision((value) => value + 1) }
    updates.addEventListener("updated", notify)
    return () => { updates.removeEventListener("updated", notify); if (url.current) URL.revokeObjectURL(url.current) }
  }, [personId])
  useEffect(() => {
    let current = true
    const controller = new AbortController()
    void fetch(`/api/v1/workforce/persons/${encodeURIComponent(personId)}/avatar`, { method: "GET", headers: { Authorization: `Bearer ${token}` }, signal: controller.signal, cache: "no-store" }).then(async (response) => {
      if (response.status === 204) { if (current) { if (url.current) URL.revokeObjectURL(url.current); url.current = undefined; setSrc(undefined); setError(false) } return }
      // PEOPLE-AVATAR-20261201: 撤权不能继续展示已解码头像；网络故障才保留旧显示。
      if (current && [401, 403].includes(response.status)) { if (url.current) URL.revokeObjectURL(url.current); url.current = undefined; setSrc(undefined) }
      if (!response.ok || !response.headers.get("Content-Type")?.startsWith("image/png")) throw new Error("头像加载失败")
      const blob = await response.blob()
      if (!current) return
      const next = URL.createObjectURL(blob)
      if (url.current) URL.revokeObjectURL(url.current)
      url.current = next; setSrc(next); setError(false)
    }).catch(() => { if (current) setError(true) })
    return () => { current = false; controller.abort() }
  }, [token, personId, revision])
  return <span title={error ? src ? "头像加载失败，保留当前显示" : "头像加载失败，显示默认头像" : historical ? "当前头像（非历史照片）" : "当前头像"}><Avatar size={size} src={src} alt={`${name || "员工"}头像`}>{name?.slice(0, 1) || "人"}</Avatar></span>
}
export function PersonAvatarUpload(props: Props & { canUpload: boolean }) {
  return props.canUpload ? <AvatarUpload key={`${props.token}:${props.personId}`} {...props} /> : null
}
function AvatarUpload({ token, personId }: Props) {
  const [open, setOpen] = useState(false)
  const [file, setFile] = useState<File>()
  const [preview, setPreview] = useState<string>()
  const [error, setError] = useState<string>()
  const [saving, setSaving] = useState(false)
  const active = useRef(true)
  const request = useRef<AbortController | undefined>(undefined)
  useEffect(() => { active.current = true; return () => { active.current = false; request.current?.abort() } }, [])
  useEffect(() => {
    if (!file) { setPreview(undefined); return }
    const url = URL.createObjectURL(file); setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [file])
  function close() { setOpen(false); setFile(undefined); setError(undefined) }
  async function upload() {
    if (!file || saving) return
    setSaving(true); setError(undefined); request.current = new AbortController()
    try {
      const response = await fetch(`/api/v1/workforce/persons/${encodeURIComponent(personId)}/avatar`, { method: "PUT", headers: { Authorization: `Bearer ${token}`, "Content-Type": file.type }, body: file, signal: request.current.signal })
      if (!response.ok) throw new ApiClientError(response, await response.json().catch(() => null))
      if (active.current) { updates.dispatchEvent(new CustomEvent("updated", { detail: personId })); close() }
    } catch (caught) { if (active.current) setError(caught instanceof ApiClientError ? caught.message : "未确认上传成功，请刷新核验；暂时保留原头像显示") }
    finally { if (active.current) setSaving(false) }
  }
  return <><Button onClick={() => setOpen(true)}>上传／更换头像</Button><Modal title="上传员工头像" open={open} destroyOnHidden okText="确认上传" okButtonProps={{ disabled: !file }} confirmLoading={saving} closable={!saving} keyboard={!saving} mask={{ closable: !saving }} cancelButtonProps={{ disabled: saving }} onCancel={() => { if (!saving) close() }} onOk={() => void upload()}><Space orientation="vertical">
    <Typography.Text>仅支持 JPEG、PNG，最大 2 MiB；确认后替换当前头像。</Typography.Text>
    <input aria-label="选择头像" type="file" accept="image/jpeg,image/png" disabled={saving} onChange={(event) => {
      const next = event.target.files?.[0]; setFile(undefined); setError(undefined)
      if (!next) return
      if (!["image/jpeg", "image/png"].includes(next.type)) { setError("请选择 JPEG 或 PNG 图片"); return }
      if (!next.size || next.size > 2 * 1024 * 1024) { setError("图片不能为空且不能超过 2 MiB"); return }
      setFile(next)
    }} />
    {preview && <img src={preview} alt="待上传头像预览" style={{ width: 128, height: 128, objectFit: "cover" }} />}
    {error && <Alert type="error" title={error} />}
  </Space></Modal></>
}
