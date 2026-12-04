// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。
import {Alert, Button, Input, Select, Space, Table} from "antd"
import {useEffect, useState} from "react"
import {businessDate} from "../../../shared/businessDate"
import {apiRequest} from "../../client"

type Row={id:string; relation_type:"primary"|"concurrent"; organization:string|null; job:string|null; work_location_code:string|null; work_location_name:string|null}
type Data={items:Row[];options:{label:string;value:string}[]}

// 同一人不同任职分别维护。选历史日期只读；将来的工作地到生效日才反映到名册。
export function AssignmentLocations({token,person,editable}:{token:string;person:string;editable:boolean}){
  const [day,setDay]=useState(businessDate()),[revision,reload]=useState(0)
  const [data,setData]=useState<Data>(),[error,setError]=useState(""),[busy,setBusy]=useState(false)
  const [edit,setEdit]=useState<Row>(),[code,setCode]=useState<string|null>(null)
  const url="/api/v1/workforce/persons/"+person+"/assignment-work-locations"
  useEffect(()=>{
    let current=true
    setData(undefined);setEdit(undefined);setError("")
    if(day)apiRequest<Data>(url+"?effective_at="+day,token).then(r=>{if(current)setData(r)}).catch(e=>{if(current)setError(e.message)})
    return ()=>{current=false}
  },[url,token,day,revision])
  async function save(){
    if(!edit)return
    setBusy(true);setError("")
    try{await apiRequest(url,token,{method:"PUT",body:{relation_id:edit.id,relation_type:edit.relation_type,effective_from:day,work_location_code:code}})
      reload(n=>n+1)
    }catch(e){setError(e instanceof Error?e.message:"工作地保存失败")}finally{setBusy(false)}
  }
  return <Space orientation="vertical" style={{width:"100%"}}>
    <label>工作地生效日期 <Input type="date" value={day} disabled={busy} onChange={e=>setDay(e.target.value)} /></label>
    {error&&<Alert type="error" title={error} action={<Button onClick={()=>reload(n=>n+1)}>重新读取</Button>}/>}
    <Table rowKey="id" pagination={false} loading={!!day&&!data&&!error} dataSource={data?.items??[]} columns={[
      {title:"任职类型",render:(_,r)=>r.relation_type==="primary"?"主职":"兼岗"},
      {title:"组织",dataIndex:"organization",render:v=>v??"—"},{title:"职位",dataIndex:"job",render:v=>v??"—"},
      {title:"工作地",render:(_,r)=>edit?.id===r.id?<Select aria-label="选择工作地" style={{minWidth:120}} allowClear showSearch={{optionFilterProp:"label"}} value={code} disabled={busy} onChange={v=>setCode(v??null)} options={data?.options}/>:r.work_location_name??"—"},
      {title:"操作",render:(_,r)=>!editable||day<businessDate()?"只读":edit?.id===r.id?<Space><Button onClick={()=>void save()} loading={busy}>保存</Button><Button onClick={()=>setEdit(undefined)} disabled={busy}>取消</Button></Space>:<Button type="link" disabled={!!edit} onClick={()=>{setEdit(r);setCode(r.work_location_code)}}>维护工作地</Button>}
    ]}/>
  </Space>
}
