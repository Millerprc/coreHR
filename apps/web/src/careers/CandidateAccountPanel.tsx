// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { useEffect,useState } from "react"
import { Alert,Button,Form,Input,Modal } from "antd"
import { privateRequest,type PrivateAccess } from "./privatePortal"
type Kind="password"|"phone"|"email"
type Account={phone:string;email:string|null;has_password:boolean;email_demo_enabled:boolean}
export function CandidateAccountPanel({token,onExpired}:PrivateAccess){
  const [account,setAccount]=useState<Account>(),[kind,setKind]=useState<Kind>(),[busy,setBusy]=useState(false),[error,setError]=useState("")
  const [refresh,setRefresh]=useState(0),[form]=Form.useForm()
  useEffect(()=>{const controller=new AbortController()
    privateRequest({token,onExpired},"account",{signal:controller.signal}).then(r=>r.json()).then(a=>{if(!controller.signal.aborted)setAccount(a)})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message)})
    return ()=>controller.abort()
  },[token,onExpired,refresh])
  const labels={password:account?.has_password?"修改密码":"设置密码",phone:"换绑手机",email:"绑定邮箱"}
  function open(k:Kind){setError("");form.resetFields();setKind(k)}
  async function save(values:Record<string,string>){
    if(!kind||busy)return
    setBusy(true);setError("")
    try{await privateRequest({token,onExpired},"account",{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({...values,kind})})
      setKind(undefined);onExpired()
    }catch(e){setError(e instanceof Error?e.message:"未保存")}finally{setBusy(false)}
  }
  return <section className="candidate-panel"><h2>账号安全</h2>
    {!kind&&error&&<Alert type="error" title={error} action={<Button onClick={()=>{setError("");setRefresh(n=>n+1)}}>重试</Button>}/>}
    {account&&<div className="account-settings-list">{(["password","phone","email"] as const).map(k=>
      <button key={k} onClick={()=>open(k)}><span>{labels[k]}</span>
        <small>{k==="phone"?account.phone:k==="email"?account.email??"未绑定":""}</small><span aria-hidden="true">›</span></button>)}</div>}
    <Modal title={kind&&labels[kind]} open={!!kind} okText="验证并保存" onOk={()=>form.submit()} onCancel={()=>!busy&&setKind(undefined)}
      confirmLoading={busy} okButtonProps={{disabled:kind==="email"&&!account?.email_demo_enabled}} forceRender>
      <p>使用演示验证码验证身份，不会发送短信或邮件。保存后需重新登录。</p>
      {kind==="email"&&!account?.email_demo_enabled&&<Alert type="info" title="尚未配置演示邮箱及验证码，请联系管理员。"/>}
      {error&&<Alert type="error" title={error}/>}
      <Form form={form} layout="vertical" onFinish={save} preserve={false}>
        <Form.Item name="current_code" label="当前手机验证码" rules={[{required:true}]}><Input.Password autoComplete="off"/></Form.Item>
        <Form.Item key={kind} name="value" label={kind==="password"?"新密码":kind==="phone"?"新手机号":"新邮箱"}
          rules={[{required:true},kind==="password"?{min:12,max:128,message:"请输入 12 至 128 个字符"}:kind==="email"?{type:"email"}:{pattern:/^\d{11}$/,message:"请输入11位演示手机号"}]}>
          {kind==="password"?<Input.Password autoComplete="new-password"/>:<Input autoComplete="off"/>}
        </Form.Item>
        {kind!=="password"&&<Form.Item name="new_code" label={kind==="phone"?"新手机验证码":"新邮箱验证码"} rules={[{required:true}]}><Input.Password autoComplete="off"/></Form.Item>}
      </Form></Modal></section>
}
