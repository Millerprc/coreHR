// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Alert, Button, Card, Form, Input, Skeleton, Space, Typography } from "antd"
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react"

import { AppShell } from "./AppShell"
import { InitialPasswordChange } from "./components/InitialPasswordChange"
import { ResumeScreeningPage } from "./features/lifecycle/ResumeScreeningPage"
import { screeningApplicationFromHash } from "./navigation"
import { WorkspaceIcon } from "./components/WorkspaceIcon"
import {
  ApiClientError,
  clearToken,
  getProfile,
  login,
  onPeerLogout,
  storedToken,
  storeToken,
} from "./client"
import type { UserProfile } from "./types"
import "./business.css"


function LoginPanel({ onLoggedIn, notice }: { readonly onLoggedIn: (token: string) => void; notice:string }) {
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(values: { username: string; password: string }): Promise<void> {
    setSubmitting(true)
    setError(null)
    try {
      const result = await login(values.username, values.password)
      storeToken(result.access_token)
      onLoggedIn(result.access_token)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "登录失败")
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <main className="login-page">
      <Card className="login-card" variant="borderless">
        <div className="login-brand"><WorkspaceIcon name="brand" /></div>
        <Typography.Title level={2}>coreHR 工作台</Typography.Title>
        <Typography.Paragraph type="secondary">使用管理账号或已开通的员工手机号登录。</Typography.Paragraph>
        {notice && <Alert type="success" showIcon title={notice}/>}
        {error && <Alert type="error" showIcon title={error} />}
        <Form layout="vertical" onFinish={(values) => void submit(values)} requiredMark={false}>
          <Form.Item label="账号" name="username" rules={[{ required: true, message: "请输入账号" }]}>
            <Input autoComplete="username" size="large" />
          </Form.Item>
          <Form.Item label="密码" name="password" rules={[{ required: true, message: "请输入密码" }]}>
            <Input.Password autoComplete="current-password" size="large" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={submitting} block size="large" autoInsertSpace={false}>登录</Button>
        </Form>
      </Card>
    </main>
  )
}


const readScreeningRoute = () => screeningApplicationFromHash(window.location.hash)
function watchRoute(callback: () => void) {
  window.addEventListener("hashchange", callback)
  return () => window.removeEventListener("hashchange", callback)
}

function AuthenticatedApp({
  token,
  onSignedOut,
  onPasswordChanged,
}: {
  readonly token: string
  readonly onSignedOut: () => void
  readonly onPasswordChanged: () => void
}) {
  const [user, setUser] = useState<UserProfile | null>(null)
  const applicationId = useSyncExternalStore(watchRoute, readScreeningRoute)
  const [error, setError] = useState<string | null>(null)

  const checking = useRef(0)
  const landed = useRef(false)
  const [verifying,setVerifying] = useState(false)
  const load = useCallback(async () => {
    const current=++checking.current
    setError(null)
    setVerifying(true)
    try {
      const profile = await getProfile(token)
      if(checking.current!==current)return
      // 独立评估账号进工作台即看到本人的分派，保留已有业务深链和管理员首页。
      if (!landed.current && !profile.must_change_password && profile.roles.includes("RESUME_REVIEWER") &&
          !profile.permissions.length && ["", "#dashboard"].includes(window.location.hash)) {
        window.history.replaceState(null, "", "#dashboard?view=screening")
      }
      landed.current=true
      setUser(profile)
    } catch (caught) {
      if(checking.current!==current)return
      if(caught instanceof ApiClientError && caught.status===401){onSignedOut();return}
      setError(caught instanceof Error ? caught.message : "账号信息加载失败")
    } finally {
      if(checking.current===current)setVerifying(false)
    }
  }, [token,onSignedOut])

  useEffect(() => {
    void load()
    // BFCache / 冻结标签页可能错过退出事件；切回时先遮住业务内容，向服务端复核，
    // 有效会话保持表单挂载，避免评估人切换标签核对资料时丢草稿。
    const resume=()=>{if(document.visibilityState==="visible")void load()}
    const restored=(event:PageTransitionEvent)=>{if(event.persisted)resume()}
    window.addEventListener("focus",resume)
    document.addEventListener("visibilitychange",resume)
    window.addEventListener("pageshow",restored)
    return ()=>{
      ++checking.current
      window.removeEventListener("focus",resume);document.removeEventListener("visibilitychange",resume)
      window.removeEventListener("pageshow",restored)
    }
  }, [load])

  if (error) {
    return (
      <main className="session-error-page">
        <Alert type="error" showIcon title="无法进入工作台" description={error} />
        {/* UI-BUTTON-20261201: secondary action before the primary retry. */}
        <Space wrap size={8}>
          <Button onClick={onSignedOut}>重新登录</Button>
          <Button type="primary" onClick={() => void load()}>重试</Button>
        </Space>
      </main>
    )
  }
  if (!user) return <main className="session-loading"><Skeleton active paragraph={{ rows: 10 }} /></main>
  if (user.must_change_password) return <InitialPasswordChange token={token} onChanged={onPasswordChanged} onExit={onSignedOut}/>
  return <>{verifying && <main className="session-loading"><Skeleton active/></main>}
    <div style={{display:verifying?"none":"contents"}}>
      {applicationId?<ResumeScreeningPage key={applicationId} token={token} applicationId={applicationId} />
        :<AppShell token={token} user={user} onSignedOut={onSignedOut} />}
    </div></>
}


export default function BusinessApp() {
  const [token, setToken] = useState<string | null>(() => storedToken())
  const [notice,setNotice] = useState("")

  const signedOut=useCallback(() => {
    clearToken()
    setNotice("")
    setToken(null)
  },[])
  useEffect(()=>onPeerLogout(()=>{
    clearToken(false)
    setToken(null)
    setNotice("这个账号已在其他标签页退出，请重新登录。")
  }),[])

  return token
    ? <AuthenticatedApp token={token} onSignedOut={signedOut} onPasswordChanged={()=>{signedOut();setNotice("密码已修改，请使用新密码重新登录。")}} />
    : <LoginPanel onLoggedIn={setToken} notice={notice} />
}
