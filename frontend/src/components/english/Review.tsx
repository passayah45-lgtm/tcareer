"use client";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import {useProgramme} from "./Programme";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {useAuthStore} from "@/stores/auth.store";
import * as api from "@/lib/api/english.api";
import {Shell,Failure,Pager,button,input,queryPolicy,titleCase,money,textLink} from "./Shell";

export default function EnglishReview(){return <Shell title="English pilot reviews" role="signed-in"><Workbench/></Shell>;}
function Workbench(){
  const rights=useWorkspaceDirectory().data?.navigation.reviews;
  const views=[...(rights?.offers?["offers"]:[]),...(rights?.author||rights?.review?["assessments"]:[])];
  const [selected,setView]=useState("");
  const view=views.includes(selected)?selected:views[0];
  if(!view)return null;
  return <><div className="flex gap-5 border-b border-border pb-3">
    {views.map(v=><button key={v} aria-pressed={view===v} className={v===view?"font-semibold text-primary":"underline"} onClick={()=>setView(v)}>{titleCase(v)}</button>)}</div>
    {view==="offers"?<Offers/>:<Banks/>}</>;
}
export function Offers(){
  const {apiRoot,name}=useProgramme();
  const id=useAuthStore(s=>s.user?.id),[p,setPage]=useState(1);
  const q=useQuery({queryKey:["offer-reviews",id,p,apiRoot],queryFn:()=>api.reviewOffers(p,apiRoot),...queryPolicy});
  const [busy,setBusy]=useState(false),[error,fail]=useState<unknown>();
  const [reasons,setReasons]=useState<Record<string,string>>({});
  async function decide(o:api.Offer,action:string){setBusy(true);fail(null);try{await api.decideOffer(o.id,o.revision,action,action==="reject"?reasons[o.id+":"+o.revision]:undefined,apiRoot);await q.refetch();}catch(e){fail(e);}finally{setBusy(false);}}
  if(q.isPending)return <p role="status">Loading offers...</p>;
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  return <>{!!error&&<Failure error={error}/>}<ul className="divide-y divide-border">{q.data.rows.map(o=><li className="space-y-2 py-5" key={o.id}>
    <h2 className="text-lg font-semibold">{o.display_name}</h2><p>{titleCase(o.state)} &middot; Revision {o.revision}</p>
    <p>{o.biography}</p><p>{o.qualifications} &middot; {o.experience_years} years</p><p>{o.levels.join(", ")} &middot; {o.teaching_focus.join(", ")}</p>
    <p>{money(o.price,o.currency)} / {o.trial_minutes} min &middot; {o.timezone}</p><p className="break-all text-xs">Instructor profile: {o.instructor_profile_id}</p>
    <div className="flex flex-wrap gap-4"><RequiredFieldsKey/>{["draft","suspended"].includes(o.state)&&<button className={button} disabled={busy} onClick={()=>decide(o,"approve")}>Approve {name} capability and offer</button>}
      {o.state==="draft"&&<div className="grid w-full max-w-xl gap-2">
        <label htmlFor={"reason-"+o.id}><span>Reason shared with the teacher if rejected<FieldMark required={true}/></span></label>
        <select aria-required={true} className={input+" w-full min-w-0"} id={"reason-"+o.id} value={reasons[o.id+":"+o.revision]??""}
          onChange={e=>setReasons({...reasons,[o.id+":"+o.revision]:e.target.value})}>
          <option value="">Choose a reason</option>
          {Object.entries(o.rejection_reasons).map(([key,label])=><option key={key} value={key}>{label}</option>)}
        </select>
        {reasons[o.id+":"+o.revision]&&<p className="text-sm">{o.rejection_reasons[reasons[o.id+":"+o.revision]]}</p>}
        <button className={textLink+" justify-self-start"} disabled={busy||!reasons[o.id+":"+o.revision]} onClick={()=>decide(o,"reject")}>Reject offer</button>
      </div>}
      {["approved","published"].includes(o.state)&&<button className={textLink} disabled={busy} onClick={()=>decide(o,"suspend")}>Suspend offer</button>}</div>
      {o.state==="draft"&&<CorrectionForm key={o.id+":"+o.revision} areas={o.correction_areas} busy={busy}
        submit={async data=>{setBusy(true);fail(null);try{await api.requestOfferChanges(o.id,o.revision,data,apiRoot);await q.refetch();}catch(e){fail(e);}finally{setBusy(false);}}}/>}
      {o.state==="updates"&&<p>Waiting for the teacher to resubmit.</p>}</li>)}</ul>
    {!q.data.count&&<p className="my-4">No opted-in offers to review.</p>}<Pager count={q.data.count} page={p} set={setPage}/></>;
}
function CorrectionForm({areas,busy,submit}:{areas:Record<string,string>;busy:boolean;submit:(data:api.CorrectionDecision)=>Promise<void>}){
  const [items,setItems]=useState<Record<string,string>>({}),[deadline,setDeadline]=useState(""),[note,setNote]=useState("");
  return <details className="max-w-xl border-t border-border py-2">
    <summary className="cursor-pointer py-2 font-medium text-primary">Request changes</summary>
    <form className="grid gap-4 py-3" onSubmit={e=>{e.preventDefault();void submit({
      items:Object.entries(items).map(([area,instruction])=>({area,instruction})),deadline:deadline||null,confidential_note:note});}}><RequiredFieldsKey/>
      <fieldset disabled={busy} className="grid gap-2"><legend>Updates the teacher will see<FieldMark required/></legend>
        {Object.entries(areas).map(([key,label])=><div key={key}><label className="flex items-center gap-2 py-2">
          <input type="checkbox" checked={key in items} onChange={e=>{const next={...items};if(e.target.checked)next[key]="";else delete next[key];setItems(next);}}/>{label}</label>
          {key in items&&<label className="block"><span>Instructions for {label.toLowerCase()}<FieldMark required={true}/></span><textarea required maxLength={500} rows={2}
            className={input+" !h-auto"} value={items[key]} onChange={e=>setItems({...items,[key]:e.target.value})}/></label>}</div>)}
      </fieldset>
      <label><span>Requested by<FieldMark required={false}/></span><input aria-required={false} className={input} type="date" value={deadline} onChange={e=>setDeadline(e.target.value)}/></label>
      <label><span>Confidential reviewer note (not shared)<FieldMark required={false}/></span><textarea aria-required={false} maxLength={1500} rows={2} className={input+" !h-auto"} value={note} onChange={e=>setNote(e.target.value)}/></label>
      <button className={button} disabled={busy||!Object.keys(items).length||Object.values(items).some(t=>!t.trim())}>Send request for changes</button>
    </form></details>;
}
function Banks(){
  const rights=useWorkspaceDirectory().data?.navigation.reviews;
  const id=useAuthStore(s=>s.user?.id),[p,setPage]=useState(1),[selected,select]=useState("");
  const q=useQuery({queryKey:["form-reviews",id,p],queryFn:()=>api.reviewForms(p),...queryPolicy});
  if(q.isPending)return <p role="status">Loading assessment versions...</p>;
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  const done=()=>{select("");void q.refetch();};
  if(selected==="new"&&rights?.author)return <BankEditor done={done}/>;
  if(selected)return <Version key={selected} id={selected} done={done}/>;
  return <>{rights?.author&&<button className={button+" my-4"} onClick={()=>select("new")}>New assessment draft</button>}
    {!q.data.count&&<p>No assessment versions have been authored.</p>}
    <ul className="divide-y divide-border">{q.data.rows.map(r=><li key={r.id} className="py-3">
      <button className={textLink} onClick={()=>select(r.id)}>{r.version}</button> &middot; {titleCase(r.state)} &middot; Revision {r.revision}</li>)}</ul>
    <Pager page={p} count={q.data.count} set={setPage}/></>;
}
function Version({id,done}:{id:string;done:()=>void}){
  const rights=useWorkspaceDirectory().data?.navigation.reviews;
  const uid=useAuthStore(s=>s.user?.id),q=useQuery({queryKey:["review-form",uid,id],queryFn:()=>api.formDetail(id),...queryPolicy});
  const [editing,edit]=useState(false),[checked,check]=useState(false),[error,fail]=useState<unknown>(),[busy,setBusy]=useState(false);
  if(q.isPending)return <p role="status">Loading questions...</p>;
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  const r=q.data;
  if(editing&&r.own_draft&&rights?.author)return <BankEditor initial={r} done={done}/>;
  async function decide(){setBusy(true);fail(null);try{if(r.state==="active")await api.retireBank(id);else await api.approveBank(id,r.revision);done();}catch(e){fail(e);}finally{setBusy(false);}}
  return <section className="max-w-3xl space-y-4 py-4"><button className={textLink} onClick={done}>Back to versions</button><h2 className="text-xl font-semibold">{r.version} &middot; {titleCase(r.state)}</h2>
    <p>Answer key: {r.answer_key_approved?"approved":"not approved"}{r.reviewed_at&&" on "+new Date(r.reviewed_at).toLocaleDateString()}</p>
    {r.reviewer&&<p className="break-all text-sm">Reviewer ID: {r.reviewer}</p>}
    <ol className="space-y-4">{r.items.map((i,n)=><li key={i.id}><h3 className="font-semibold">{n+1}. {titleCase(i.skill)}</h3><p className="whitespace-pre-line">{i.prompt}</p>
      <ul>{i.options.map((v,j)=><li key={j}>{v}{j===i.key?" (answer key)":""}</li>)}</ul></li>)}</ol>
    <p>Minimum raw score: {r.bands.map(b=>b.minimum+" = "+b.level).join("; ")}</p>
    {r.state==="draft"&&r.own_draft&&rights?.author&&<button className={textLink} onClick={()=>edit(true)}>Edit my draft</button>}
    {((r.state==="active"&&rights?.review)||(r.state==="draft"&&rights?.activate&&!r.own_draft))&&<><label className="flex gap-3"><input type="checkbox" checked={checked} onChange={e=>check(e.target.checked)}/>
      {r.state==="active"?"Close this version to new starts and pending submissions.":"I independently reviewed the questions, answer key and placement thresholds and approve this version for learners."}</label>
      <button className={button} disabled={!checked||busy} onClick={decide}>{r.state==="active"?"Retire version":"Approve and activate"}</button></>}
    {!!error&&<Failure error={error}/>}</section>;
}
const emptyItem=(skill="grammar"):api.BankItem=>({id:crypto.randomUUID(),skill,prompt:"",options:["",""],key:0});
function BankEditor({initial,done}:{initial?:api.Bank & api.Review;done:()=>void}){
  const [bank,set]=useState<api.Bank>(()=>initial?{version:initial.version,items:initial.items,bands:initial.bands,revision:initial.revision}:
    {version:"",items:["grammar","vocabulary","reading"].map(emptyItem),bands:[{minimum:0,level:"A1"},{minimum:1,level:"A2"}]});
  const [error,fail]=useState<unknown>(),[busy,setBusy]=useState(false);
  function item(n:number,patch:Partial<api.BankItem>){set({...bank,items:bank.items.map((i,j)=>j===n?{...i,...patch}:i)});}
  return <form className="max-w-3xl space-y-5 py-4" onSubmit={async e=>{e.preventDefault();setBusy(true);fail(null);
    try{await api.saveBank(bank,initial?.id);done();}catch(err){fail(err);}finally{setBusy(false);}}}><RequiredFieldsKey/>
    <button type="button" className={textLink} onClick={done}>Back to versions</button>
    <label className="block"><span>Version identifier<FieldMark required={true}/></span><input className={input} required disabled={!!initial} maxLength={40} pattern="[A-Za-z0-9_-]+" value={bank.version} onChange={e=>set({...bank,version:e.target.value})}/></label>
    {bank.items.map((i,n)=><fieldset key={i.id} className="space-y-2 border-t border-border py-3"><legend>Question {n+1}</legend>
      <label className="block"><span>Skill<FieldMark required={true}/></span><select aria-required={true} className={input} value={i.skill} onChange={e=>item(n,{skill:e.target.value})}>{["grammar","vocabulary","reading"].map(v=><option key={v} value={v}>{titleCase(v)}</option>)}</select></label>
      <label className="block"><span>Prompt and reading material<FieldMark required={true}/></span><textarea className={input} required maxLength={2400} value={i.prompt} onChange={e=>item(n,{prompt:e.target.value})}/></label>
      {i.options.map((v,j)=><label key={j} className="block"><span>Choice {j+1}<FieldMark required={true}/></span><input required maxLength={400} className={input} value={v} onChange={e=>item(n,{options:i.options.map((o,k)=>k===j?e.target.value:o)})}/></label>)}
      <div className="flex flex-wrap gap-4"><button type="button" disabled={i.options.length>=5} className={textLink} onClick={()=>item(n,{options:[...i.options,""]})}>Add choice</button>
      <button type="button" className={textLink} onClick={()=>set({...bank,items:bank.items.filter(x=>x.id!==i.id)})}>Remove question</button></div>
      <label className="block"><span>Correct choice<FieldMark required={true}/></span><select aria-required={true} className={input} value={i.key} onChange={e=>item(n,{key:Number(e.target.value)})}>{i.options.map((_,j)=><option key={j} value={j}>{j+1}</option>)}</select></label></fieldset>)}
    <button className={textLink} type="button" disabled={bank.items.length>=48} onClick={()=>set({...bank,items:[...bank.items,emptyItem()]})}>Add question</button>
    <fieldset className="space-y-2"><legend>Provisional score bands</legend>{bank.bands.map((b,n)=><div className="flex flex-wrap gap-2" key={n}>
      <label><span>Minimum raw score<FieldMark required={true}/></span><input className={input} type="number" min={0} max={bank.items.length} required value={b.minimum} onChange={e=>set({...bank,bands:bank.bands.map((v,i)=>i===n?{...v,minimum:Number(e.target.value)}:v)})}/></label>
      <label><span>Level<FieldMark required={true}/></span><select aria-required={true} className={input} value={b.level} onChange={e=>set({...bank,bands:bank.bands.map((v,i)=>i===n?{...v,level:e.target.value}:v)})}>{["A1","A2","B1","B2","C1","C2"].map(v=><option key={v}>{v}</option>)}</select></label></div>)}
      <div className="flex gap-4"><button className={textLink} type="button" disabled={bank.bands.length>=6} onClick={()=>set({...bank,bands:[...bank.bands,{minimum:bank.bands.at(-1)!.minimum+1,level:"C2"}]})}>Add band</button>
        <button className={textLink} type="button" disabled={bank.bands.length<=2} onClick={()=>set({...bank,bands:bank.bands.slice(0,-1)})}>Remove last band</button></div></fieldset>
    {!!error&&<Failure error={error}/>}<button disabled={busy} className={button}>Save unpublished draft</button></form>;
}
