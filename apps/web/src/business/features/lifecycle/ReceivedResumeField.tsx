// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { Alert, Button, Popconfirm, Select } from "antd"
import { useEffect, useRef, useState } from "react"

type Entry={id:string;name:string;updated_at:string}
// HR 只能选择该候选人交给 HR 的简历；不会读取本人私存、尚未投递的文件。
export function ReceivedResumeField({token,candidate,value,onChange}:{token:string;candidate:string;value?:string;onChange?:(id:string|undefined)=>void}){
  const [items,setItems]=useState<Entry[]>([]),[error,setError]=useState(""),[busy,setBusy]=useState(true)
  const active=useRef<AbortController|null>(null)
  const url="/api/v1/lifecycle/candidates/"+encodeURIComponent(candidate)+"/received-resumes"
  useEffect(()=>{
    const c=new AbortController();active.current=c
    fetch(url,{signal:c.signal,cache:"no-store",headers:{Authorization:"Bearer "+token}})
      .then(async r=>{if(!r.ok)throw Error("无法读取已接收的简历");return r.json()})
      .then(data=>{if(!c.signal.aborted)setItems(data.items)})
      .catch(e=>{if(!c.signal.aborted)setError(e.message)})
      .finally(()=>{if(!c.signal.aborted)setBusy(false)})
    return ()=>c.abort()
  },[url,token])
  async function upload(file:File){
    const c=active.current
    if(!c||busy)return
    setError("")
    // 替换材料开始即清空旧值，避免新文件上传期间误提交旧版本。
    onChange?.(undefined)
    if(file.size>10*1024*1024){setError("每份简历不能超过 10 MiB");return}
    setBusy(true)
    try{
      const r=await fetch(url+"?"+new URLSearchParams({name:file.name}),{method:"POST",signal:c.signal,headers:{Authorization:"Bearer "+token,"Content-Type":file.type||(/\.pdf$/i.test(file.name)?"application/pdf":"application/vnd.openxmlformats-officedocument.wordprocessingml.document")},body:file})
      if(!r.ok){const problem=await r.json().catch(()=>null);throw Error(problem?.message||"文件未能保存")}
      const added:Entry=await r.json()
      if(!c.signal.aborted){setItems(old=>[...old,added]);onChange?.(added.id)}
    }catch(e){if(!c.signal.aborted)setError(e instanceof Error?e.message:"上传失败")}
    finally{if(!c.signal.aborted)setBusy(false)}
  }
  async function remove(){
    const c=active.current
    if(!value||!c||busy)return
    const id=value
    onChange?.(undefined);setBusy(true);setError("")
    try{
      const r=await fetch(url+"/"+encodeURIComponent(id),{method:"DELETE",signal:c.signal,headers:{Authorization:"Bearer "+token}})
      if(!r.ok)throw Error("未能移除，请刷新后重试")
      if(!c.signal.aborted)setItems(old=>old.filter(i=>i.id!==id))
    }catch(e){if(!c.signal.aborted)setError(e instanceof Error?e.message:"移除失败")}
    finally{if(!c.signal.aborted)setBusy(false)}
  }
  return <div>{error&&<Alert type="error" title={error}/>}
    <Select aria-label="已接收简历版本" value={value} onChange={onChange} disabled={busy} loading={busy}
      placeholder="选择此前接收的版本，或上传新简历" options={items.map(i=>({value:i.id,label:i.name+" · "+i.id}))}/>
    <label>上传新版本 <input type="file" disabled={busy} accept=".pdf,.docx" onChange={e=>{
      const file=e.target.files?.[0];e.target.value="";if(file)void upload(file)
    }}/></label>
    {value&&<Popconfirm title="移除这份代收原件？" description="不能再用它登记新的应聘；已投递的快照保留。" okText="移除" cancelText="取消" onConfirm={remove}><Button type="link" danger size="small" disabled={busy}>移除所选原件</Button></Popconfirm>}</div>
}
