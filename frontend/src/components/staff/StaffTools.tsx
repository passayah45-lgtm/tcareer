"use client";
import {useState} from "react";
import {useQueryClient} from "@tanstack/react-query";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";
import {useData} from "@/components/english/StudyData";
import {Failure,input} from "@/components/english/Shell";
import ui from "@/components/english/WorkspaceUI.module.css";
const action=ui.action, m="/staff/management/";
export type Dept={code:string;name:string;archived:boolean};
export type Role={code:string;name:string;department:string;status:string;permissions:string[]};
export type Config={departments:Dept[];roles:Role[];permissions:Record<string,string>;root:boolean;pathways:Record<string,string>;delegation:{department_id:string;role:string;pathway:string;delegate_roles:string[]}[]};
export type Appointment={id:string;name:string;role:string;department:string;scope:string;state:string;token:string;source:string;permissions:string[];effective_permissions:string[];needs_review:boolean;account?:string;pathway:string;starts_at?:string;ends_at?:string;responsibility:string;reports_to?:string;lead_id?:string;delegation:string[];appointed_by:string|null;can_manage?:boolean;accepted_at:string|null};
export type Person={id:string;name:string;email:string;verified:boolean};
export const tabs={overview:"Staff overview",directory:"Staff directory",appointments:"Appointments",requests:"Approvals",expiring:"Expiring terms",invitations:"Invitations",access:"Access reviews",restricted:"Suspended and revoked",catalog:"Roles and permissions",departments:"Departments",academic:"Academic oversight",identities:"Identity checks",audit:"Staff history"};
export type Section=keyof typeof tabs;
export function sections(c:Config){
 return (Object.keys(tabs) as Section[]).filter(k=>k!=="identities"||c.root).filter(k=>k!=="academic"||c.root||c.delegation.some(d=>d.role==="academic_director"&&d.department_id==="academic"));
}
export type Summary={expiring:number;staff:number;appointments:number;invited:number;suspended:number;revoked:number;departments:number;root:boolean;active:number;legacy:number;pending:number;reviews:number;attention:number;delegations:number;as_of:string};
export const staffUrl=(section:Section,params="")=>"/platform/staff?section="+section+params;

export const timeValue=(d:FormData,k:string)=>d.get(k)?new Date(String(d.get(k))).toISOString():undefined;
export function useAction(){
 const [busy,set]=useState(false),[error,fail]=useState<unknown>(),[message,say]=useState("");const cache=useQueryClient();
 async function run(fn:()=>Promise<unknown>,success:string,refresh=true){if(busy)return;set(true);fail(null);say("");try{await fn();if(refresh)await cache.invalidateQueries();say(success)}catch(e){fail(e)}finally{set(false)}}
 return {busy,run,notice:<>{error!=null&&<Failure error={error}/>}<p role="status">{message}</p></>};
}
export function Lookup({onSelect}:{onSelect:(p:Person|null)=>void}){
 const [text,set]=useState(""),[q,search]=useState("");
 const result=useData<{accounts:Person[]}>(m+"accounts/?q="+encodeURIComponent(q));
 return <section className="space-y-2"><form className="flex flex-wrap items-end gap-2" onSubmit={e=>{e.preventDefault();onSelect(null);if(q===text.trim())void result.refetch();else search(text.trim())}}><RequiredFieldsKey/>
 <label><span>Account email or name<FieldMark required={true}/></span><input className={input} type="search" value={text} required minLength={3} onChange={e=>{set(e.target.value);onSelect(null)}}/></label><button className={action}>Find account</button></form>
 {q&&(result.isError?<Failure error={result.error}/>:result.isPending?<p role="status">Finding accounts...</p>:result.data?.accounts.length?result.data.accounts.map(p=><button type="button" className={action} key={p.id} onClick={()=>onSelect(p)}>{p.name} · {p.email}</button>):<p>No matching accounts.</p>)}</section>
}
