"use client";

import {useState} from "react";
import {useSearchParams} from "next/navigation";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import Link from "next/link";
import {staffUrl} from "./StaffTools";
import {CalendarClock, ChevronRight, UserRoundCheck} from "lucide-react";
import api from "@/lib/api/client";
import {FieldMark,RequiredFieldsKey} from "@/components/shared/FieldMark";
import {useData,usePage} from "@/components/english/StudyData";
import {Failure,Pager,button,input,titleCase} from "@/components/english/Shell";
import ui from "@/components/english/WorkspaceUI.module.css";
import {Lookup,useAction,timeValue,type Appointment,type Person,type Config} from "./StaffTools";

const m="/staff/management/", action=ui.action;
const date=(v:string)=>new Date(v).toLocaleString();
const editorRoles=["academic_author","academic_reviewer","academic_publisher"];
type Leader={acting:boolean;id:string;name:string;department:string;role:string;pathway:string;ends_at?:string};
export type Case={
 id:string;kind:string;name:string;department:string;role:string;scope:string;state:string;
 requester:string;approver?:string;previous?:string;reason:string;decision:string;
 created_at:string;decided_at?:string;deadline?:string;starts_at?:string;ends_at?:string;review_due?:string;
 roles:string[];can_decide:boolean;can_withdraw:boolean;can_revoke:boolean;
};
const labels:Record<string,string>={
 appoint:"New appointment",acting:"Acting leadership",transfer:"Department transfer",
 promote:"Promotion",demote:"Demotion",succession:"Leadership succession",reappoint:"Reappointment",
 renew:"Extend term",reinstate:"Reinstatement",delegate:"Delegate appointment authority",review:"Access review",
 reporting:"Reporting and responsibilities",resignation:"Record resignation",termination:"Record termination",
 offboard:"Offboard staff member"
};
const positive=["approved","active","executed"];

export function CaseRow({item:r}:{item:Case}){
 const [choice,select]=useState("");
 const a=useAction();
 const decisions:Record<string,string>={approve:r.kind==="review"?"Retain access":"Approve",remove:"Remove access",
   reject:"Reject",withdraw:"Withdraw request",revoke:"Revoke delegation"};
 const options=[...(r.can_decide?(r.kind==="review"?["approve","remove"]:["approve","reject"]):[]),
   ...(r.can_withdraw?["withdraw"]:[]),...(r.can_revoke?["revoke"]:[])];
 return <article className="space-y-3 py-4 [overflow-wrap:anywhere]">
  <div className="flex flex-wrap justify-between gap-2">
   <div><h3 className="font-semibold">{r.name} · {labels[r.kind]}</h3>
    <p className="text-sm text-muted-foreground">{r.department} / {titleCase(r.role)}{r.scope&&" / "+titleCase(r.scope)}</p></div>
   <strong className={positive.includes(r.state)?"text-sm text-emerald-700 dark:text-emerald-400":"text-sm text-primary"}>{r.can_decide?"Awaiting your decision":titleCase(r.state)}</strong>
  </div>
  <p>{r.reason}</p>
  {r.previous&&<p>Replaces: {r.previous}</p>}
  {r.roles.length>0&&<p>May propose: {r.roles.map(titleCase).join(", ")}</p>}
  <div className="space-y-1 text-sm text-muted-foreground">
   <p>Requested by {r.requester} · {date(r.created_at)}</p>
   {r.approver&&<p>Decision by {r.approver}{r.decided_at&&" · "+date(r.decided_at)}: {r.decision}</p>}
   {r.starts_at&&<p>Starts: {date(r.starts_at)}</p>}
   {r.ends_at&&<p>Ends: {date(r.ends_at)}</p>}
   {r.review_due&&<p>Next review: {date(r.review_due)}</p>}
   {r.deadline&&r.state==="pending"&&<p>Decision due: {date(r.deadline)}</p>}
  </div>
  {options.length>0&&<div className="flex flex-wrap gap-2">{options.map(k=>
   <button key={k} className={k==="approve"?button:action} aria-pressed={choice===k} onClick={()=>select(k)}>{decisions[k]}</button>)}</div>}
  {choice&&<form key={choice} className="grid gap-3 border-l-2 border-primary pl-3" onSubmit={e=>{
    e.preventDefault();const d=new FormData(e.currentTarget);
    void a.run(async()=>{await api.post(m+"requests/",{pk:r.id,action:choice,reason:d.get("reason")});select("")},"Decision recorded.");
  }}><RequiredFieldsKey/>
   <label>Decision reason<FieldMark required/><textarea name="reason" required maxLength={240} className={input}/></label>
   <div className="flex flex-wrap gap-2"><button disabled={a.busy} className={button}>Confirm: {decisions[choice]}</button>
   <button type="button" className={action} onClick={()=>select("")}>Cancel</button></div>
  </form>}{a.notice}
 </article>;
}

export function Requests({cfg}:{cfg:Config}){
 const params=useSearchParams();
 const [filters,apply]=useState({q:"",department:params.get("department")||"",sort:"recent",kind:""});
 const [queue,set]=useState(params.get("queue")||"pending"),[p,page]=useState(1);
 const list=usePage<Case>(m+"requests/?"+new URLSearchParams({...filters,queue,page:String(p)}));
 return <section className="space-y-3">
  <div className="flex flex-wrap gap-2" role="group" aria-label="Request views">
   {Object.entries({attention:"Your decisions",pending_reviews:"Open reviews",pending:"Pending",...(cfg.root?{delegations:"Delegations",expiring:"Timed delegations"}:{}),reviews:"Access reviews",all:"All decisions"}).map(([k,v])=>
    <button key={k} className={queue===k?button:action} aria-pressed={queue===k} onClick={()=>{set(k);page(1)}}>{v}</button>)}
  </div>
  <form className="flex flex-wrap items-end gap-3 border-y border-border py-3 text-sm" onSubmit={e=>{
   e.preventDefault();const data=new FormData(e.currentTarget);
   apply({q:String(data.get("q")||""),kind:String(data.get("kind")||""),department:String(data.get("department")||""),sort:String(data.get("sort")||"recent")});page(1);
  }}><RequiredFieldsKey/>
  <label>Person or role<FieldMark required={false}/><input className={input} type="search" maxLength={100} name="q"/></label>
  <label>Request type<FieldMark required={false}/><select className={input} name="kind"><option value="">All types</option>
   {Object.entries(labels).filter(([key])=>cfg.root||key!=="delegate").map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
  <label>Department<FieldMark required={false}/><select className={input} name="department" defaultValue={filters.department}><option value="">All in scope</option>{cfg.departments.map(d=><option key={d.code} value={d.code}>{d.name}</option>)}</select></label>
  <label>Sort by<FieldMark required={false}/><select className={input} name="sort"><option value="recent">Most recent</option><option value="oldest">Oldest first</option><option value="name">Staff name</option><option value="due">Decision deadline</option></select></label>
  <button className={button}>Apply filters</button></form>
  {list.isError?<Failure error={list.error} retry={list.refetch}/>:!list.data?<p role="status">Loading requests...</p>:
   <><div className="divide-y divide-border">{list.data.rows.map(r=><CaseRow key={r.id} item={r}/>)}</div>
   {!list.data.count&&<p className="py-4 text-muted-foreground">{queue==="pending"?"No requests awaiting a decision.":"No matching requests."}</p>}
   <Pager page={p} count={list.data.count} set={page}/></>}
 </section>;
}

export function Leaders({cfg}:{cfg:Config}){
 const scopes=useWorkspaceDirectory().data?.navigation.departments;
 const list=useData<{leaders:Leader[];assignments:Record<string,number>;pending:Record<string,number>;reviews:Record<string,number>}>(m+"leadership/");
 if(list.isError)return <Failure error={list.error} retry={list.refetch}/>;
 if(!list.data)return <p>Checking department assignments...</p>;
 return <div className="divide-y divide-border">{cfg.departments.map(d=>{
  const people=list.data.leaders.filter(r=>r.department===d.code);
  const dept="&department="+encodeURIComponent(d.code),info=list.data!;
  return <section key={d.code} className="grid gap-2 py-4 sm:grid-cols-2">
    <div><strong>{d.name}</strong><p className="text-sm text-muted-foreground">{d.archived?"Archived":cfg.roles.some(r=>r.department===d.code&&r.permissions.length)?"Operational roles":"Reserved roles only"}</p></div><div>{d.archived?"Archived":people.length?people.map(p=>
     <p key={p.id}>{p.name}{p.acting?" (acting)":""} · {titleCase(p.role)}{p.pathway&&" / "+titleCase(p.pathway)}{p.ends_at&&" until "+date(p.ends_at)}</p>):
     <span className="text-muted-foreground">{cfg.root?"Leadership vacant":"No leadership in your scope"}</span>}</div>
   <div className="flex flex-wrap items-center gap-2 text-sm sm:col-span-2">
    {scopes?.filter(x=>x.department===d.code).map(x=><Link key={x.key} className={action} href={"/departments?scope="+encodeURIComponent(x.key)}>Open workspace · {x.title}{x.pathway?" / "+titleCase(x.pathway):""}</Link>)}
    <Link className={action} href={staffUrl("access",dept+"&source=current")}>{info.assignments[d.code]||0} current assignments</Link>
    <Link className={action} href={staffUrl("requests",dept)}>{info.pending[d.code]||0} pending appointments</Link>
    <Link className={action} href={staffUrl("requests",dept+"&queue=pending_reviews")}>{info.reviews[d.code]||0} open reviews</Link>
   </div>
  </section>})}</div>;
}

export function Schedule({required=false}:{required?:boolean}){
 return <><label>Effective from (local time)<FieldMark required={false}/><input type="datetime-local" name="starts_at" className={input}/></label>
  <label>End date and time (local)<FieldMark required={required}/><input type="datetime-local" name="ends_at" required={required} className={input}/></label></>;
}

function Actions({row:r,cfg}:{row:Appointment;cfg:Config}){
 const [kind,set]=useState(""),[who,choose]=useState<Person|null>(null);
 const [dept,department]=useState(r.department);
 const a=useAction();
 const leads=useData<{leaders:Leader[];assignments:Record<string,number>;pending:Record<string,number>;reviews:Record<string,number>}>(m+"leadership/");
 const active=r.state==="active",leader=["platform_administrator","academic_director"].includes(r.role);
 const replacement=["transfer","promote","demote","succession","reappoint"].includes(kind);
 const exit=["resignation","termination","offboard"].includes(kind);
 const actions=[
  ...(active?["review",...(r.ends_at?["renew"]:[])]:[]),
  ...(r.state==="suspended"&&r.accepted_at?["reinstate"]:[]),
  ...(cfg.root&&active?["reporting","transfer","promote","demote",...(leader?["succession"]:[]),
    ...(leader&&r.department==="academic"?["delegate"]:[])]:[]),
  ...(cfg.root&&["revoked","expired"].includes(r.state)?["reappoint"]:[]),
  ...(cfg.root&&["active","suspended","scheduled"].includes(r.state)?["resignation","termination","offboard"]:[])
 ];
 if(!actions.length)return null;
 const fixed=["succession","reappoint"].includes(kind);
 return <div className="space-y-3 bg-muted/40 p-3">
  <label>Staff action<select className={input} value={kind} onChange={e=>{set(e.target.value);choose(null);department(r.department)}}>
   <option value="">Select an action</option>{actions.map(k=><option value={k} key={k}>{labels[k]}</option>)}</select></label>
  {kind==="succession"&&<><Lookup onSelect={choose}/>{who&&<p>{who.name} · {who.verified?"Identity attested":"Identity verification needed"}</p>}</>}
  {kind&&<form key={kind} className="grid min-w-0 gap-3" onSubmit={e=>{
    e.preventDefault(); const d=new FormData(e.currentTarget);
    const reason=d.get("reason"),ends_at=timeValue(d,"ends_at"),starts_at=timeValue(d,"starts_at");
    const payload=replacement?{
      kind,reason,account:kind==="succession"?who?.id:r.account,
      predecessor:kind==="reappoint"?undefined:r.id,role:fixed?r.role:d.get("role"),
      department:dept,pathway:fixed?r.pathway:dept==="academic"?d.get("pathway"):"",ends_at
    }:{kind,reason,post:r.id,token:r.token,starts_at,ends_at,review_due:timeValue(d,"review_due"),
       roles:d.getAll("roles"),lead:d.get("lead")||undefined,responsibility:d.get("responsibility")??undefined};
    void a.run(async()=>{await api.post(m+(replacement?"appointments/":"lifecycle/"),payload);set("")},
      exit?"Staff offboarding recorded.":kind==="reporting"?"Reporting updated.":"Request submitted for independent approval.");
  }}>
   <RequiredFieldsKey/>
   {exit&&<p className="text-red-700 dark:text-red-300">This ends all internal appointments for {r.name} and cancels outstanding staff invitations. Their account and independent roles remain.</p>}
   {kind==="transfer"&&<label>Destination department<FieldMark required/><select name="department" required className={input} value={dept===r.department?"":dept} onChange={e=>department(e.target.value)}>
    <option value="">Choose department</option>{cfg.departments.filter(d=>d.code!==r.department&&!d.archived).map(d=><option key={d.code} value={d.code}>{d.name}</option>)}</select></label>}
   {replacement&&!fixed&&<>
    <label>New role<FieldMark required/><select required name="role" key={dept} className={input}>
     <option value="">Choose role</option>{cfg.roles.filter(x=>x.status!=="protected"&&(x.department===dept||x.code==="platform_administrator")&&(kind==="transfer"||x.code!==r.role))
     .map(x=><option key={x.code} value={x.code}>{x.name}{x.status==="reserved"?" (no operational access)":""}</option>)}</select></label>
    {dept==="academic"&&<label>English pathway<FieldMark required={false}/><select className={input} name="pathway" defaultValue={r.pathway}>
     <option value="">All English pathways</option>{Object.entries(cfg.pathways).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select></label>}
   </>}
   {kind==="reporting"&&<>
    <label>Reports to<FieldMark required={false}/><select className={input} name="lead" key={String(leads.isSuccess)} defaultValue={r.lead_id??""}>
     <option value="">Unassigned</option>{leads.data?.leaders.filter(l=>l.department===r.department&&l.id!==r.id&&(!l.pathway||l.pathway===r.pathway)).map(l=><option value={l.id} key={l.id}>{l.name} · {titleCase(l.role)}</option>)}</select></label>
    <label>Responsibilities<FieldMark required={false}/><input name="responsibility" maxLength={200} className={input} defaultValue={r.responsibility}/></label></>}
   {kind==="review"&&<label>Next review date (local time)<FieldMark required={false}/><input type="datetime-local" name="review_due" className={input}/></label>}
   {kind==="delegate"&&<><label>May propose appointments for<FieldMark required/><select required name="roles" className={input}><option value="">Choose responsibility</option>
    {editorRoles.map(k=><option key={k} value={k}>{titleCase(k)}</option>)}</select></label><Schedule required/></>}
   {(kind==="renew"||replacement)&&<label>End date and time (local)<FieldMark required={kind==="renew"}/><input required={kind==="renew"} name="ends_at" type="datetime-local" className={input}/></label>}
   <label>Business reason<FieldMark required/><textarea required name="reason" className={input} maxLength={240}/></label>
   <div><button className={button} disabled={a.busy||(kind==="reporting"&&!leads.isSuccess)||(kind==="succession"&&!who?.verified)}>{exit?"Confirm departure":kind==="reporting"?"Save reporting":"Submit for approval"}</button></div>
  </form>}{a.notice}
 </div>;
}

export function Terms({row,cfg}:{row:Appointment;cfg:Config}){
 return <>
  {row.starts_at&&<p className="text-sm">From {date(row.starts_at)}</p>}
  {row.ends_at&&<p className="flex items-center gap-1 text-sm"><CalendarClock size={16} aria-hidden/>Until {date(row.ends_at)}</p>}
  {row.reports_to&&<p>Reports to {row.reports_to}</p>}
  {row.responsibility&&<p>{row.responsibility}</p>}
  {!!row.delegation.length&&<p>May propose: {row.delegation.map(titleCase).join(", ")}</p>}
  {row.can_manage&&!["pending approval","invited"].includes(row.state)&&
    <details className="py-1"><summary className="flex w-fit cursor-pointer items-center gap-2 font-medium text-primary"><UserRoundCheck size={17}/>Manage appointment<ChevronRight size={15}/></summary>
     <Actions row={row} cfg={cfg}/></details>}
 </>;
}
