// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Button, Checkbox, Form, Input } from "antd"
import { configs } from "../business/features/workforce/resumeFieldConfig"

type Row = Record<string,string|boolean|null>
type Group = "work_experiences"|"project_experiences"|"education_records"|"family_members"
export type Resume = {schema_version:2;basic:Record<string,string|null>} & Record<Group,Row[]>
export const blankResume=():Resume=>({schema_version:2,basic:{},work_experiences:[],project_experiences:[],education_records:[],family_members:[]})
export type Legacy = Partial<Record<"name"|"target"|"education"|"experience"|"skills",string>>
type Field = {code:string;label:string;max?:number;min?:number;required?:boolean;kind?:"date"|"long"|"check";start?:string}
export const basic:Field[]=[
  {code:"legal_name",label:"法定姓名",max:200,required:true},{code:"display_name",label:"显示姓名",max:200},{code:"former_name",label:"曾用名",max:200},
  {code:"gender_code",label:"性别代码",max:30},{code:"birth_date",label:"出生日期",kind:"date"},{code:"first_work_date",label:"参加工作时间",kind:"date"},
  {code:"nickname",label:"昵称",max:200},{code:"nationality_code",label:"国籍代码",min:2,max:3},{code:"country_code",label:"国家/地区代码",min:2,max:3},
  {code:"ethnicity_code",label:"民族代码",max:50},{code:"marital_status_code",label:"婚姻状况代码",max:50},
  {code:"political_status_code",label:"政治面貌代码",max:50},{code:"notes",label:"描述",kind:"long",max:1000},
]
function experience(c:typeof configs.work):Field[]{
  const fields=c.fields.map(f=>({code:f.code,label:f.label,max:f.max,required:true,kind:f.long?"long" as const:undefined}))
  return [...fields.filter(f=>!f.kind),{code:c.start,label:"开始日期",kind:"date",required:true},
    {code:c.end,label:"结束日期（至今留空）",kind:"date",start:c.start},...fields.filter(f=>f.kind)]
}
export const groups:{key:Group;label:string;fields:Field[]}[]=[
  {key:"work_experiences",label:configs.work.title,fields:experience(configs.work)},
  {key:"project_experiences",label:configs.project.title,fields:experience(configs.project)},
  {key:"education_records",label:configs.education.title,fields:experience(configs.education)},
  {key:"family_members",label:"家庭成员",fields:[{code:"relationship_code",label:"家庭成员关系",max:50,required:true},{code:"name",label:"姓名",max:200,required:true},{code:"phone",label:"联系方式",max:50},{code:"occupation",label:"职业",max:200},{code:"notes",label:"备注",max:3000,kind:"long"},{code:"is_emergency_contact",label:"是否紧急联系人",kind:"check"}]},
]
function field(f:Field,prefix:(string|number)[],group?:Group){
  const path=[...prefix,f.code],startPath=group&&f.start?[group,...prefix,f.start]:null
  if(f.kind==="check")return <Form.Item key={f.code} name={path} valuePropName="checked"><Checkbox>{f.label}</Checkbox></Form.Item>
  return <Form.Item key={f.code} className={f.kind==="long"?"cp-wide":undefined} name={path} label={f.label}
    dependencies={startPath?[startPath]:undefined}
    rules={[{required:!!f.required,whitespace:!!f.required,message:"请填写"+f.label},...(f.min?[{min:f.min,message:f.label+"至少 "+f.min+" 位"}]:[]),
      ...(startPath?[({getFieldValue}:{getFieldValue:(p:(string|number)[])=>string})=>({validator:(_:unknown,v:string)=>v&&v<getFieldValue(startPath)?Promise.reject(new Error("结束日期不能早于开始日期")):Promise.resolve()})]:[])]}>
    {f.kind==="long"?<Input.TextArea maxLength={f.max} rows={3} showCount/>:<Input type={f.kind==="date"?"date":"text"} maxLength={f.max}/>}
  </Form.Item>
}
// 手机号来自登录身份而非表单；家庭成员的电话属于亲属，仍可单独维护。
export function ResumeFields({legacy,phone}:{legacy?:Legacy|null;phone:string}){
  return <>
    {legacy&&<details className="cp-legacy"><summary>旧版简历原文（只读参考）</summary>
      <p>请核对后填写下方字段，旧文本不会自动拆分或转入员工档案。</p>
      {([["name","原姓名"],["target","求职意向"],["education","教育经历"],["experience","工作与项目经历"],["skills","专业技能"]] as const).map(([k,label])=>legacy[k]&&<p key={k}><strong>{label}：</strong>{legacy[k]}</p>)}
    </details>}
    <section className="cp-group" aria-label="基础信息"><h3>基础信息</h3><div className="cp-fields">{basic.map(f=>field(f,["basic"]))}</div></section>
    <section className="cp-group" aria-label="联系方式"><h3>联系方式</h3><p>绑定手机：<strong>{phone}</strong>（随账号绑定，不可编辑）</p></section>
    {groups.map(g=><section key={g.key} className="cp-group" aria-label={g.label}><h3>{g.label}</h3>
      <Form.List name={g.key}>{(entries,{add,remove})=><>
        {entries.map((e,i)=><div key={e.key} className="cp-repeat"><div className="cp-repeat-heading"><strong>{g.label} {i+1}</strong><Button type="text" danger aria-label={`移除${g.label} ${i+1}`} onClick={()=>remove(e.name)}>移除</Button></div>
          <div className="cp-fields">{g.fields.map(f=>field(f,[e.name],g.key))}</div></div>)}
        <Button disabled={entries.length>=100} onClick={()=>add(g.key==="family_members"?{is_emergency_contact:false}:{})}>新增{g.label}</Button>
      </>}</Form.List>
    </section>)}
  </>
}
