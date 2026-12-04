// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import { Select } from "antd"
import { useEffect, useState } from "react"
import { atsRequestApi } from "./atsRequestApi"
import type { RequestContact } from "./types"

export function contactLabel(person: RequestContact) {
  return person.employee_number ? `${person.name}（${person.employee_number}）` : person.name
}

// ATS-CONTACT-20261203：下拉只查在职，原已选人员独立回显；清空或选择另一组联系人不改变审批链。
export function RequestContactSelect({token, label, initial=[], value=[], onChange, id}:{
  token:string; label:string; initial?:RequestContact[]; value?:string[]; onChange?:(ids:string[])=>void; id?:string
}) {
  const [open,setOpen]=useState(false)
  const [query,setQuery]=useState("")
  const [items,setItems]=useState<RequestContact[]>([])
  const [error,setError]=useState("")
  const [loading,setLoading]=useState(false)
  const [selectedLabels,setSelectedLabels]=useState<Record<string,string>>(
    ()=>Object.fromEntries(initial.map(p=>[p.id,contactLabel(p)])),
  )
  useEffect(()=>{
    if(!open)return
    let active=true
    setItems([]);setLoading(true);setError("")
    const timer=window.setTimeout(()=>{
      atsRequestApi.contacts(token,query.trim()).then(result=>{if(active)setItems(result.items)})
        .catch(()=>{if(active)setError("花名册未加载，请重新搜索或打开下拉框")})
        .finally(()=>{if(active)setLoading(false)})
    },200)
    return ()=>{active=false;window.clearTimeout(timer)}
  },[token,query,open])
  return <Select id={id} aria-label={label} mode="multiple" labelInValue maxCount={3} allowClear
    placeholder="按姓名或工号搜索，最多 3 人" showSearch={{filterOption:false,onSearch:setQuery}} loading={loading}
    onOpenChange={next=>{setOpen(next);if(!next)setQuery("")}}
    options={items.map(p=>({value:p.id,label:contactLabel(p)}))}
    notFoundContent={loading?"正在查询花名册…":error||"无匹配的在职人员"}
    value={value.map(id=>({value:id,label:selectedLabels[id]??"未命名人员"}))}
    onChange={(entries:{value:string;label:string}[])=>{
      setSelectedLabels(Object.fromEntries(entries.map(v=>[v.value,v.label])))
      onChange?.(entries.map(v=>v.value))
    }} />
}
