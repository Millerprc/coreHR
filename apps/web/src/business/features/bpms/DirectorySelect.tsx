// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// BPMS-20261201: only server-owned allowlisted HR directories are queried.
import { Alert, Input, Select, Space } from "antd"
import { useEffect, useRef, useState } from "react"
import { apiRequest } from "../../client"
type DirectorySelectProps = {token:string;kind:string;personId?:string;disabled?:boolean;label?:string;ariaLabel?:string} & (
  {multiple:true;value:string[];onChange:(value:string[])=>void} |
  {multiple?:false;value:string|undefined;onChange:(value:string)=>void}
)
export function DirectorySelect(props:DirectorySelectProps) {
  const { token, kind, value, disabled, label, ariaLabel, personId } = props
  const [query,setQuery]=useState("")
  const [options,setOptions]=useState<{value:string;label:string}[]>([])
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState<string|null>(null)
  const sequence=useRef(0)
  useEffect(()=>{
    if(disabled)return
    const request=++sequence.current
    const abort=new AbortController()
    const timer=window.setTimeout(()=>{
      setLoading(true)
      // BPMS-SCENARIOS-20261201: relation choices are scoped to the selected person.
      apiRequest<{items:{value:string;label:string}[]}>(`/api/v1/bpms/options/${kind}?q=${encodeURIComponent(query)}${personId?`&person_id=${encodeURIComponent(personId)}`:""}`,token,{signal:abort.signal})
        .then(result=>{if(sequence.current===request){setOptions(result.items);setError(null)}})
        .catch(e=>{if(!abort.signal.aborted && sequence.current===request)setError(e instanceof Error?e.message:"目录加载失败")})
        .finally(()=>{if(sequence.current===request)setLoading(false)})
    },250)
    return ()=>{window.clearTimeout(timer);abort.abort()}
  },[kind,query,token,disabled,personId])
  if(disabled)return <Input readOnly value={label ?? (Array.isArray(value)?value.join("、"):value) ?? ""}/>
  // BPMS-ACTIVATE-20261201: fixed approvers select real accounts, never free-text employee IDs.
  // BPMS-SCENARIOS-20261201: optional mutually exclusive links must be clearable after a mistaken choice.
  return <Space orientation="vertical" style={{width:"100%"}}><Select aria-label={ariaLabel} allowClear mode={props.multiple?"multiple":undefined} style={{width:"100%"}} showSearch filterOption={false} onSearch={setQuery} loading={loading} options={options} value={value} disabled={disabled} onChange={(next:string|string[]|undefined)=>{if(props.multiple)props.onChange(Array.isArray(next)?next:next?[next]:[]);else props.onChange(typeof next==="string"?next:"")}} placeholder="输入名称搜索"/>{error&&<Alert type="error" title={error}/>}</Space>
}
