// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

import { Avatar } from "antd"
import { basic, groups, type Legacy, type Resume } from "./ResumeFields"

type Props={resume:Resume|null;legacy?:Legacy|null;name:string;phone:string;photo:string}
// 预览与维护共用字段表，不把旧版自由文本误当成结构化经历。
export function ResumePreview({resume,legacy,name,phone,photo}:Props){
  return <section className="cp-preview" aria-label="简历预览">
    <div className="cp-preview-id"><Avatar size={48} src={photo||undefined}>{name.slice(0,1)}</Avatar>
      <div><h3>{name}</h3><small>绑定手机：{phone}</small></div></div>
    {resume&&<>
      <section><h3>基础信息</h3><dl>{basic.filter(f=>resume.basic[f.code]).map(f=>
        <div key={f.code}><dt>{f.label}</dt><dd>{resume.basic[f.code]}</dd></div>)}</dl></section>
      {groups.map(group=><section key={group.key}><h3>{group.label}</h3>
        {!(resume[group.key]?.length)&&<p className="cp-preview-empty">未填写</p>}
        {resume[group.key]?.map((row,i)=><div className="cp-preview-row" key={i}>
          <h4>{group.label} {i+1}</h4><dl>{group.fields.map(f=>{
            const v=row[f.code]
            const value=f.kind==="check"?(v===true?"是":"否"):v?String(v):f.start?"至今":""
            return value?<div key={f.code}><dt>{f.start?"结束日期":f.label}</dt><dd>{value}</dd></div>:null
          })}</dl></div>)}</section>)}
    </>}
    {legacy&&<section><h3>旧版简历原文</h3><dl>{([["name","原姓名"],["target","求职意向"],["education","教育经历"],["experience","工作与项目经历"],["skills","专业技能"]] as const)
      .map(([k,label])=>legacy[k]?<div key={k}><dt>{label}</dt><dd>{legacy[k]}</dd></div>:null)}</dl></section>}
  </section>
}
