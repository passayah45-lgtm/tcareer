"use client";
import {useState} from "react";
import {useSearchParams} from "next/navigation";
import {Search} from "lucide-react";
import {Failure,Pager,titleCase} from "@/components/english/Shell";
import {useData} from "@/components/english/StudyData";
import {FieldMark,RequiredFieldsKey} from "@/components/shared/FieldMark";
import s from "../center.module.css";

type State=boolean|number|string|null|Record<string,string|boolean>;
type Event={id:string;actor_id:string;actor_email:string;organization_id:string;action:string;created_at:string;target_id:string;target_type:string;metadata:{previous?:State;result?:State;outcome?:string;correlation?:string}};
function format(state?:State):string{
 if(state==null)return "Unavailable";
 if(typeof state==="object")return Object.entries(state).map(([k,v])=>titleCase(k)+": "+String(v)).join(", ")||"Unavailable";
 return String(state);
}
const fields={actor:"Actor ID",target_type:"Target type",target_id:"Target ID",organization:"Organization ID",department:"Department code",correlation:"Correlation ID"};
function Audit({action}:{action:string}){
 const [q,apply]=useState(new URLSearchParams({action})),[page,set]=useState(1);
 const url="/platform/audit/?limit=12&page="+page+"&"+q;
 const query=useData<{total:number;results:Event[]}>(url);
 const d=query.data;
 return <main><header className={s.heading}><div><h1>Audit center</h1><p>Administrative events · Read only · Dates in UTC</p></div></header>
 <form className={s.filters} onSubmit={e=>{
  e.preventDefault();const data=new URLSearchParams();
  new FormData(e.currentTarget).forEach((v,k)=>{if(String(v).trim())data.set(k,String(v).trim())});
  set(1);apply(data);
 }}>
  <RequiredFieldsKey/>
  <label>Action or target<FieldMark required={false}/><input name="q" type="search" maxLength={100}/></label>
  <label>From date<FieldMark required={false}/><input name="start" type="date"/></label>
  <label>Through date<FieldMark required={false}/><input name="end" type="date"/></label>
  <label>Outcome<FieldMark required={false}/><select name="outcome"><option value="">All outcomes</option><option value="success">Successful</option><option value="failed">Failed</option><option value="denied">Denied</option></select></label>
  <details className="w-full" open={!!action||undefined}><summary>Actor, action, scope and correlation</summary><div className={s.filters}>
  <label>Action prefix<FieldMark required={false}/><input name="category" maxLength={40}/></label>
  <label>Action contains<FieldMark required={false}/><input name="action" defaultValue={action} maxLength={100}/></label>
  {Object.entries(fields).map(([k,v])=><label key={k}>{v}<FieldMark required={false}/><input name={k} maxLength={100} pattern={["correlation","actor","organization"].includes(k)?"[a-fA-F0-9]{8}(-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}":undefined} title={["correlation","actor","organization"].includes(k)?"Use the full UUID from an audit event":undefined}/></label>)}
  </div></details>
  <label>Sort events<FieldMark required={false}/><select name="sort"><option value="recent">Newest first</option><option value="oldest">Oldest first</option></select></label>
  <button className="btn-base btn-primary"><Search size={16}/>Search audit</button>
 </form>
 {query.isError?<Failure error={query.error} retry={query.refetch}/>:!d?<p role="status">Checking history...</p>:<>
 <p role="status" className={s.sub}>{d.total?d.total+" matching events":"No events match these filters."}</p>
 {d.results.map(r=><details key={r.id} className="border-b border-border py-2">
 <summary><span>{titleCase(r.action.replaceAll("."," "))}</span> <span className="text-sm font-normal text-muted-foreground">{r.target_type} · {new Date(r.created_at).toISOString().slice(0,19).replace("T"," ")} UTC · {r.metadata.outcome||"Outcome unavailable"}</span></summary>
 <dl>{Object.entries({Actor:r.actor_email||"Not recorded","Actor ID":r.actor_id,"Target ID":r.target_id,"Organization ID":r.organization_id,"Correlation ID":r.metadata.correlation,"Previous state":format(r.metadata.previous),"Resulting state":format(r.metadata.result)}).map(([key,v])=><div className="grid gap-1 py-1 sm:grid-cols-[11rem_1fr]" key={key}><dt className={s.sub}>{key}</dt><dd>{v||"Unavailable"}</dd></div>)}</dl>
 </details>)}
 <Pager page={page} count={d.total} set={set}/></>}
 </main>;
}
export default function AuditPage(){
 const action=useSearchParams().get("action")||"";
 return <Audit key={action} action={action}/>;
}
