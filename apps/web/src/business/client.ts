// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import type {
  LicenseActivationResult,
  LicenseDeactivationResult,
  LicenseState,
  LoginResponse,
  ModuleRegistry,
  PageResult,
  UserProfile,
} from "./types"

const TOKEN_KEY = "corehr.business.access_token"
const SESSION_MARKER = "corehr.business.tab_group"
const LOGOUT_SIGNAL = "corehr.business.logout_group"

function newMarker(): string {
  // getRandomValues 也适用于演示局域网的 HTTP 页面；标识不由 token 派生，不是认证凭证。
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2,"0")).join("")
}


interface ApiErrorBody {
  readonly code?: string
  readonly message?: string
  readonly details?: readonly unknown[]
  readonly trace_id?: string
}


export class ApiClientError extends Error {
  readonly status: number
  readonly code: string
  readonly details: readonly unknown[]
  readonly traceId: string | null

  constructor(response: Response, body: ApiErrorBody | null) {
    super(body?.message ?? `请求失败（${response.status}）`)
    this.name = "ApiClientError"
    this.status = response.status
    this.code = body?.code ?? "HTTP_ERROR"
    this.details = body?.details ?? []
    this.traceId = body?.trace_id ?? response.headers.get("X-Trace-ID")
  }
}


async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ApiErrorBody | null
    throw new ApiClientError(response, body)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}


export interface ApiRequestOptions {
  readonly cache?: RequestCache
  readonly method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"
  readonly body?: unknown
  readonly signal?: AbortSignal
}


export async function apiRequest<T>(
  path: string,
  token: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const response = await fetch(path, {
    method: options.method ?? "GET",
    cache: options.cache,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(options.body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  })
  return parseResponse<T>(response)
}


export interface ApiDownload {
  readonly blob: Blob
  readonly filename: string
}


export async function apiDownload(
  path: string,
  token: string,
): Promise<ApiDownload> {
  const response = await fetch(path, {
    headers: { Authorization: `Bearer ${token}` },
  })
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as ApiErrorBody | null
    throw new ApiClientError(response, body)
  }
  const disposition = response.headers.get("Content-Disposition") ?? ""
  const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1]
    ?? "master-data-current.csv"
  return { blob: await response.blob(), filename }
}


export function storedToken(): string | null {
  const token = sessionStorage.getItem(TOKEN_KEY)
  if (token && !sessionStorage.getItem(SESSION_MARKER)) sessionStorage.setItem(SESSION_MARKER,newMarker())
  return token
}


export function storeToken(token: string): void {
  sessionStorage.setItem(SESSION_MARKER,newMarker())
  sessionStorage.setItem(TOKEN_KEY, token)
}


export function clearToken(notifyPeers = true): void {
  const marker=sessionStorage.getItem(SESSION_MARKER)
  sessionStorage.removeItem(TOKEN_KEY)
  sessionStorage.removeItem(SESSION_MARKER)
  if (notifyPeers && marker) {
    // 同源新标签继承会话分组；独立登录得到另一分组。跨标签事件只带随机分组号。
    try {localStorage.setItem(LOGOUT_SIGNAL,marker);localStorage.removeItem(LOGOUT_SIGNAL)}
    catch { /* 共享存储不可用时，页面恢复可见会向服务器重新验证。 */ }
  }
}

export function onPeerLogout(callback:()=>void):()=>void {
  const listen=(event:StorageEvent)=>{
    if(event.key===LOGOUT_SIGNAL && event.newValue && event.newValue===sessionStorage.getItem(SESSION_MARKER))callback()
  }
  window.addEventListener("storage",listen)
  return ()=>window.removeEventListener("storage",listen)
}


export async function login(username: string, password: string): Promise<LoginResponse> {
  const response = await fetch("/api/v1/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  })
  return parseResponse<LoginResponse>(response)
}


export function getProfile(token: string): Promise<UserProfile> {
  return apiRequest<UserProfile>("/api/v1/auth/me", token, {cache:"no-store"})
}


export function getModules(token: string): Promise<ModuleRegistry> {
  return apiRequest<ModuleRegistry>("/api/v1/system/modules", token)
}


export function getPageCount(path: string, token: string): Promise<number> {
  return apiRequest<PageResult>(`${path}?limit=1&offset=0`, token).then(
    (result) => result.total,
  )
}


export async function logout(token: string): Promise<void> {
  await apiRequest<void>("/api/v1/auth/logout", token, { method: "POST" })
}


// Requirement: D-108 — 授权状态接口：登录即可读取当前授权与授权范围。
export function getLicense(token: string): Promise<LicenseState> {
  return apiRequest<LicenseState>("/api/v1/license", token)
}


// Requirement: D-108 — 激活授权：提交 License Token（明文只在这一次请求里出现）。
export function activateLicense(token: string, licenseToken: string): Promise<LicenseActivationResult> {
  return apiRequest<LicenseActivationResult>("/api/v1/license/activate", token, {
    method: "POST",
    body: { token: licenseToken },
  })
}


// Requirement: D-108 — 停用授权：回落到只读演示模式。
export function deactivateLicense(token: string): Promise<LicenseDeactivationResult> {
  return apiRequest<LicenseDeactivationResult>("/api/v1/license/deactivate", token, {
    method: "POST",
  })
}
