// Copyright (c) 2026 coreHR 项目贡献者
// 许可证：coreHR Sustainable Use License v1.0（见仓库根目录 LICENSE）。本文件不是 OSI 开源。

// ATS 门户有独立认证边界；不读 HR 管理端 token，也不向管理接口发送候选人的凭据。
const prefix = "/api/v1/ats/portal"
export const sessionKey = "corehr.careers.demo.session"
export interface Opening {
  id:string; position_title:string; recruitment_type_code:string; jd:string; department:string | null
  salary_min:string|number; salary_max:string|number; currency:string; salary_period:string; valid_to:string
  campus_batch_code?:string|null; campus_batch_name?:string|null; published_at?:string|null
  work_locations?:Option[]; requested_count?:number; category_name?:string|null
}
export interface Application {
  id:string; request_id:string; position_title:string; status:string; status_label:string; attempt_no:number; paused:boolean; created_at:string
}
export interface Result {request_id:string;success:boolean;message:string}
export interface Option {code:string;name:string}
export interface CampusBatch extends Option {valid_from?:string;valid_to?:string;season?:string;open_jobs?:number;city_names?:string[]}
export interface Discovery {open_jobs:number;new_this_month:number;cities:number;categories:Option[];locations:Option[];teams?:{name:string;open_jobs:number}[]}
export interface HomeItem {
  id:string; kind:"banner"|"notice"|"faq"; title:string; body:string|null
  desktop_image:string|null; mobile_image:string|null; link_url:string|null
}
export interface PortalMessage {id:string;title:string;position_title:string;body:string;created_at:string;read_at:string|null}
interface Page<T> {items:T[];total:number;limit:number;offset:number}
export class PortalError extends Error {
  constructor(readonly status:number,message:string){super(message)}
}
async function call<T>(path:string,token?:string,method="GET",body?:unknown):Promise<T>{
  const response=await fetch(prefix+path,{
    method,cache:"no-store",credentials:"omit",
    headers:{...(token?{Authorization:"Bearer "+token}:{}),...(body?{"Content-Type":"application/json"}:{})},
    body:body?JSON.stringify(body):undefined,
  })
  if(!response.ok){
    const data=await response.json().catch(()=>null)
    const message=typeof data?.message==="string"?data.message:undefined
    throw new PortalError(response.status,response.status===404 && path==="/login"?"当前环境未开放候选人演示登录。":message ?? "请求失败，请稍后再试。")
  }
  return response.status===204 ? undefined as T : response.json()
}
const pageQuery=(page:number)=>new URLSearchParams({limit:"12",offset:String((page-1)*12)})
export const portalApi={
  login:(phone:string,code:string)=>call<{token:string;expires_at:string}>("/login",undefined,"POST",{phone,code}),
  logout:(token:string)=>call<void>("/logout",token,"POST"),
  passwordLogin:(phone:string,password:string)=>call<{token:string;expires_at:string}>("/password-login",undefined,"POST",{phone,password}),
  discovery:(token:string)=>call<Discovery>("/discovery",token),
  jobs:(token:string,page:number,query:string,type:string,batch="",filters:Record<string,string>={})=>{
    const params=pageQuery(page)
    if(query)params.set("q",query)
    if(type)params.set("type_code",type)
    if(batch)params.set("campus_batch_code",batch)
    for(const [key,value] of Object.entries(filters))if(value)params.set(key,value)
    return call<Page<Opening>&{interview_busy:boolean}>("/jobs?"+params,token)
  },
  batches:(token:string)=>call<{items:CampusBatch[]}>("/campus-batches",token),
  homeContent:(token:string,campus:boolean,batch:string)=>{
    const params=new URLSearchParams({channel:campus?"campus":"social"})
    if(campus&&batch)params.set("campus_batch_code",batch)
    return call<{items:HomeItem[]}>("/home-content?"+params,token)
  },
  messages:(token:string,page:number,limit=12)=>call<Page<PortalMessage>&{unread_count:number}>(
    "/messages?"+new URLSearchParams({limit:String(limit),offset:String((page-1)*limit)}),token),
  read:(token:string,id?:string)=>call<void>(id?"/messages/"+encodeURIComponent(id)+"/read":"/messages/read-all",token,"POST"),
  applications:(token:string,page:number,group="")=>call<Page<Application>&{counts?:Record<string,number>}>("/applications?"+pageQuery(page)+(group?"&group="+encodeURIComponent(group):""),token),
  resumeOptions:(token:string)=>call<{items:{id:string;name:string;is_default:boolean}[]}>("/resume-options",token),
  apply:(token:string,ids:string[],key:string,choices:Record<string,string>,referrer?:string)=>call<{items:Result[]}>("/applications",token,"POST",{
    request_ids:ids,idempotency_key:key,resume_choices:choices,...(referrer?{referrer_number:referrer}:{}),
  }),
  withdraw:(token:string,id:string)=>call<void>("/applications/"+encodeURIComponent(id)+"/withdraw",token,"POST"),
}
