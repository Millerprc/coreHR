// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import {useEffect,useRef,useState} from "react"
import {Alert,Button,Input,Modal,Popconfirm,Space,Tag} from "antd"
import {privateRequest,type PrivateAccess} from "./privatePortal"
import { businessDate } from "../shared/businessDate"
type FileRow={id:string;name:string;is_default:boolean;updated_at?:string|null}
const root="resume-files"
export function CandidateResumeFiles({token,onExpired,embedded=false}:PrivateAccess & {embedded?:boolean}){
  const access={token,onExpired},input=useRef<HTMLInputElement>(null)
  const [rows,setRows]=useState<FileRow[]>([]),[rev,setRev]=useState(0),[busy,setBusy]=useState(false),[error,setError]=useState("")
  const [edit,setEdit]=useState<FileRow>(),[name,setName]=useState("")
  useEffect(()=>{const controller=new AbortController()
    privateRequest({token,onExpired},root,{signal:controller.signal}).then(r=>r.json()).then(v=>{if(!controller.signal.aborted)setRows(v.items??[])})
      .catch(e=>{if(!controller.signal.aborted)setError(e.message)})
    return ()=>controller.abort()
  },[token,onExpired,rev])
  async function act(fn:()=>Promise<void>){
    if(busy)return
    setBusy(true);setError("")
    try{await fn();setRev(n=>n+1)}catch(e){setError(e instanceof Error?e.message:"操作失败")}finally{setBusy(false)}
  }
  async function upload(file:File){
    const docx=/\.docx$/i.test(file.name)
    if(!(docx||/\.pdf$/i.test(file.name))||file.size>10*1024*1024)throw Error("请选择不超过 10 MiB 的 PDF 或 DOCX 文件")
    await privateRequest(access,root+"?"+new URLSearchParams({name:file.name}),{method:"POST",body:file,headers:{"Content-Type":docx?"application/vnd.openxmlformats-officedocument.wordprocessingml.document":"application/pdf"}})
  }
  async function download(row:FileRow){
    const res=await privateRequest(access,root+"/"+row.id),url=URL.createObjectURL(await res.blob())
    const link=document.createElement("a");link.href=url;link.download=row.name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <section className={embedded?"cp-resume-files":"candidate-panel"} aria-label="简历附件">{!embedded&&<><h2>简历附件</h2><p>支持 PDF、Word（.docx），单份不超过 10 MiB。</p></>}
    {error&&<Alert type="error" title={error} closable={{onClose:()=>setError("")}}/>}
    {/* 画板里的更新时间来自实际附件清单；不展示没有数据来源的完整度。 */}
    <ul className="candidate-files">{rows.map(row=><li key={row.id}>{embedded?<div className="cp-file-head"><span className="cp-file-icon" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M6 3h8l4 4v14H6z M14 3v5h4 M9 12h6 M9 16h6"/></svg></span><div><strong>{row.name}</strong>{row.updated_at&&<small>最近更新 {businessDate(new Date(row.updated_at))}</small>}</div></div>:<strong>{row.name}</strong>} {(embedded||row.is_default)&&<Tag>{row.is_default?"默认简历":"备用简历"}</Tag>}
      <Space size="small" wrap><Button size="small" disabled={busy} onClick={()=>{setEdit(row);setName(row.name)}}>重命名</Button>
      <Button size="small" disabled={busy} onClick={()=>void act(()=>download(row))}>下载</Button>
      {!row.is_default&&<Button size="small" disabled={busy} onClick={()=>void act(async()=>{await privateRequest(access,root+"/"+row.id+"/default",{method:"POST"})})}>设为默认</Button>}
      <Popconfirm title="删除这份简历附件？" onConfirm={()=>act(async()=>{await privateRequest(access,root+"/"+row.id,{method:"DELETE"})})}><Button danger size="small" disabled={busy}>删除</Button></Popconfirm></Space></li>)}</ul>
    <input type="file" hidden ref={input} aria-label="选择简历附件" accept=".pdf,.docx" onChange={e=>{const f=e.target.files?.[0];e.target.value="";if(f)void act(()=>upload(f))}}/>
    <Button className={embedded?"cp-file-upload":undefined} type={embedded?"dashed":"default"} disabled={busy} onClick={()=>input.current?.click()}>{embedded?<span>＋ 点击上传简历<small>支持 PDF / Word，每份不超过 10 MiB</small></span>:"上传简历附件"}</Button>
    <Modal open={!!edit} title="重命名简历附件" okText="保存" confirmLoading={busy} onCancel={()=>!busy&&setEdit(undefined)}
      onOk={()=>edit&&void act(async()=>{await privateRequest(access,root+"/"+edit.id,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify({name})});setEdit(undefined)})}>
      {error&&<Alert type="error" title={error}/>}<Input aria-label="文件名（含扩展名）" value={name} onChange={e=>setName(e.target.value)} maxLength={150}/>
    </Modal></section>
}
