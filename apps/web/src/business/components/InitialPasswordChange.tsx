// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { Alert, Button, Card, Form, Input, Space, Typography } from "antd"
import { useState } from "react"
import { apiRequest, logout } from "../client"

// 员工首次登录：输入值不落盘；设置成功后原会话全部失效，必须使用新密码重新认证。
export function InitialPasswordChange({token,onExit,onChanged}: {
  token:string; onExit:()=>void; onChanged:()=>void
}) {
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState("")
  async function save(values:{password:string; confirmation:string}) {
    setBusy(true);setError("")
    try {
      await apiRequest<void>("/api/v1/auth/change-initial-password",token,{method:"POST",body:{new_password:values.password}})
      onChanged()
    } catch(e) {setError(e instanceof Error?e.message:"密码未修改，请重试")}
    finally {setBusy(false)}
  }
  async function exit() {
    setBusy(true)
    try { await logout(token) } finally { onExit() }
  }
  return <main className="login-page"><Card className="login-card" variant="borderless">
    <Typography.Title level={2}>设置新密码</Typography.Title>
    <Typography.Paragraph type="secondary">首次登录须更换初始密码。设置成功后，请使用新密码重新登录。</Typography.Paragraph>
    {error && <Alert type="error" showIcon title={error}/>}
    <Form layout="vertical" requiredMark={false} disabled={busy} onFinish={save}>
      <Form.Item name="password" label="新密码" rules={[{required:true,message:"请输入新密码"},{min:12,message:"新密码至少需要 12 个字符"}]}>
        <Input.Password autoComplete="new-password" placeholder="至少 12 个字符"/>
      </Form.Item>
      <Form.Item name="confirmation" label="确认新密码" dependencies={["password"]} rules={[{required:true,message:"请再次输入新密码"},
        ({getFieldValue})=>({validator:(_,value)=>!value||value===getFieldValue("password")?Promise.resolve():Promise.reject(new Error("两次输入的密码不一致"))})]}>
        <Input.Password autoComplete="new-password"/>
      </Form.Item>
      <Space wrap><Button onClick={()=>void exit().catch(()=>undefined)}>退出账号</Button>
        <Button type="primary" htmlType="submit" loading={busy}>确认修改</Button></Space>
    </Form>
  </Card></main>
}
