"use client";

import {useState} from "react";
import {useMutation} from "@tanstack/react-query";
import {ClipboardCheck, FilePlus2, History, Plus, Trash2} from "lucide-react";
import {FieldMark,RequiredFieldsKey} from "@/components/shared/FieldMark";
import api from "@/lib/api/client";
import {Shell,button,input,Failure,titleCase} from "./Shell";
import {endpoint,Standards,type Programme} from "./LanguageAwards";
import {useData} from "./StudyData";

type Item={skill:string;prompt:string;weight:number;minimum:number;options?:string[];correct_index?:number;rubric?:string};
type Revision=Programme&{series:string;updated_at:string;owned:boolean;kind:string;items?:Item[];actions:string[];revise?:boolean;category_id?:string;reviewer?:string;prerequisite_id?:string;
 decisions:{action:string;remarks:string;created_at:string}[]};
type Desk={languages:{code:string;name:string;framework:string;levels:string[];reviewers:{id:string;name:string;evaluate:boolean}[]}[];
 responsibilities:{code:string;name:string;actions:string[]}[];
 categories:{id:string;name:string}[];records:Revision[];queue:{id:string;action:string;title:string;edition:number;number?:string;
 percentage:number|null;writing?:{prompt:string;rubric:string;response:string}[]}[]};
const labels:Record<string,string>={submit:"Submit for review",return:"Request changes",approve:"Approve revision",publish:"Publish programme",withdraw:"Withdraw",archive:"Archive",evaluate:"Record evaluation",issue:"Issue demonstration certificate",revoke:"Revoke certificate"};
const skills=["reading","grammar","vocabulary","writing","listening","pronunciation","speaking"];
const grid="grid sm:grid-cols-2 gap-4";
const secondary="btn-base btn-secondary";
type Command=(path:string,data:unknown)=>void;
const choiceName=(i:number,j:number)=>(["first","second"][j]??("choice"+j+"_"))+i;

function Editor({desk,old,save}:{desk:Desk;old?:Revision;save:Command}){
 const [code,choose]=useState(old?.code??desk.languages[0].code);
 const language=desk.languages.find(l=>l.code===code);
 const [tasks,set]=useState(old?.items?.map(t=>t.skill)??["reading"]);
 const [counts,setCounts]=useState<Record<string,number>>(()=>Object.fromEntries((old?.items??[]).map(t=>[t.skill,t.options?.length??2])));
 const [professional,change]=useState(!!old?.category);
 const [error,report]=useState("");
 if(!language)return <p>This language is unavailable.</p>;
 function submit(form:HTMLFormElement){
  const data=new FormData(form);
  const fields=Object.fromEntries(data);
  const items=tasks.map((skill,i)=>{
   const fixed={skill,weight:Number(fields["weight"+i]),minimum:Number(fields["minimum"+i]),prompt:fields["prompt"+i]};
   return skills.indexOf(skill)<3?{...fixed,options:Array.from({length:counts[skill]??2},(_,j)=>String(fields[choiceName(i,j)]).trim()),correct_index:Number(fields["key"+i])}:
    {...fixed,rubric:fields["rubric"+i]};
  });
  const duplicates=items.map(t=>"options" in t?t.options.findIndex((v,j,options)=>options.indexOf(v)<j):-1);
  const invalid=duplicates.findIndex(j=>j>=0);
  const problem=invalid>=0?choiceName(invalid,duplicates[invalid]):items.reduce((n,i)=>n+i.weight,0)!==100?"weight0":"";
  if(problem){
    report(problem==="weight0"?"The skill weights must total 100%.":"Enter two different choices.");
    const field=form.elements.namedItem(problem) as HTMLInputElement;
    field.focus();field.setAttribute("aria-invalid","true");field.setAttribute("aria-describedby","task-error");return;
  }
  save("desk",{language:code,title:fields.title,description:fields.description,level:fields.level,
    reviewer:fields.reviewer,threshold:fields.threshold,attempts:fields.attempts,skills:items,
    ...(professional?{kind:"professional",category:fields.category}:{kind:"proficiency"}),
    ...(old?{previous:old.id}:{}),...(fields.prerequisite?{prerequisite:fields.prerequisite}:{})});
 }
 return <form className="space-y-4 py-4" onSubmit={e=>{e.preventDefault();submit(e.currentTarget)}} onInput={e=>{
  report("");(e.target as HTMLElement).removeAttribute("aria-invalid");
 }}>
  <h2 className="font-semibold text-xl">{old?"Prepare next revision":"New certification programme"}</h2>
  <RequiredFieldsKey/>
  <fieldset className="space-y-3 border-t pt-4"><legend className="font-semibold pr-3">Programme information</legend>
  <div className={grid}>
   <label>Programme title<FieldMark required/><input name="title" dir="auto" required className={input} maxLength={100} defaultValue={old?.title}/></label>
   <label>Credential type<FieldMark required/><select className={input} required value={professional?"professional":"proficiency"} onChange={e=>change(e.target.value==="professional")}>
    <option value="proficiency">Language proficiency</option><option value="professional">Professional communication</option></select></label>
   {professional&&<label>Professional category<FieldMark required/><select required name="category" className={input} defaultValue={old?.category_id??""}><option value="">Choose category</option>
    {desk.categories.map(c=><option value={c.id} key={c.id}>{c.name}</option>)}</select></label>}
  <label className="block">Description<FieldMark required/><textarea required name="description" dir="auto" className={input} maxLength={500} defaultValue={old?.description}/></label>
  </div></fieldset>
  <fieldset className="space-y-3 border-t pt-4"><legend className="font-semibold pr-3">Language and proficiency framework</legend>
  <div className={grid}>
   <label>Language<FieldMark required/><select required className={input} disabled={!!old} value={code} onChange={e=>choose(e.target.value)}>
    {desk.languages.map(l=><option key={l.code} value={l.code}>{l.name}</option>)}</select></label>
   <p className="sm:col-span-2 text-sm">Proficiency framework: <strong>{language.framework}</strong></p>
   <label>Target level<FieldMark required/><select key={code} name="level" required className={input} defaultValue={old?.level??""}>
    <option value="">Choose level</option>{language.levels.map(level=><option key={level}>{level}</option>)}</select></label>
  </div></fieldset>
  <fieldset className="space-y-3 border-t pt-4"><legend className="font-semibold pr-3">Eligibility requirements</legend>
  <div className={grid}>
   <label>Maximum attempts<FieldMark required/><input type="number" name="attempts" required min={1} max={20} className={input} defaultValue={old?.attempts}/></label>
   <label>Prerequisite award<FieldMark required={false}/><select key={code} name="prerequisite" className={input} defaultValue={old?.prerequisite_id??""}><option value="">None</option>
    {desk.records.filter(row=>row.available&&row.code===code&&row.id!==old?.id).map(row=><option key={row.id} value={row.id}>{row.title} · {row.edition}</option>)}</select></label>
  </div></fieldset>
  <h3 className="font-semibold">Assessed skills and tasks</h3>
  {tasks.map((skill,i)=>{
   const task=old?.items?.find(t=>t.skill===skill);
   return <fieldset className="space-y-3 rounded-lg border p-4" key={skill}>
    <legend className="font-semibold pr-3">Assessment {i+1}</legend>
    <div className={grid}>
     <label>Skill<FieldMark required/><select className={input} required value={skill} onChange={e=>set(tasks.map((v,j)=>j===i?e.target.value:v))}>
      {skills.filter(t=>t===skill||!tasks.includes(t)).map(t=><option key={t} value={t}>{titleCase(t)}</option>)}</select></label>
     <label>Task prompt<FieldMark required/><input dir="auto" name={"prompt"+i} required className={input} maxLength={700} defaultValue={task?.prompt}/></label>
     <label>Weight (%)<FieldMark required/><input type="number" name={"weight"+i} required min={1} max={100} className={input} defaultValue={task?.weight}/></label>
     <label>Skill minimum (%)<FieldMark required/><input type="number" name={"minimum"+i} required min={0} max={100} className={input} defaultValue={task?.minimum}/></label>
     {skills.indexOf(skill)<3?<>{Array.from({length:counts[skill]??2},(_,j)=><label key={j}>Choice {j+1}<FieldMark required/><input dir="auto" name={choiceName(i,j)} required className={input} maxLength={180} defaultValue={task?.options?.[j]}/></label>)}
      <label>Correct answer<FieldMark required/><select name={"key"+i} className={input} required defaultValue={task?.correct_index??""}>
       <option value="">Choose answer</option>{Array.from({length:counts[skill]??2},(_,j)=><option value={j} key={j}>Choice {j+1}</option>)}</select></label>
       {(counts[skill]??2)<6&&<button type="button" className={secondary} onClick={()=>setCounts({...counts,[skill]:(counts[skill]??2)+1})}><Plus size={16}/>Add choice</button>}</>:
      <label>Human evaluation rubric<FieldMark required/><textarea name={"rubric"+i} required className={input} maxLength={600} defaultValue={task?.rubric}/></label>}
    </div>
    {skills.indexOf(skill)>3&&<p>Media assessment is unavailable. Learner registration will stay closed.</p>}
    {tasks.length>1&&<button type="button" className={secondary} onClick={()=>set(tasks.filter(t=>t!==skill))}><Trash2 size={16}/>Remove {skill}</button>}
   </fieldset>;
  })}
  {error&&<p id="task-error" role="alert" className="text-red-600 dark:text-red-400">{error}</p>}
  <fieldset className="space-y-3 border-t pt-4"><legend className="font-semibold pr-3">Overall passing requirement</legend>
  <div className={grid}>
   <label>Overall minimum (%)<FieldMark required/><input type="number" name="threshold" required min={1} max={100} className={input} defaultValue={old?.threshold}/></label>
  </div></fieldset>
  <fieldset className="space-y-3 border-t pt-4"><legend className="font-semibold pr-3">Review and submission</legend>
  <div className={grid}>
   <label>Independent reviewer<FieldMark required/><select key={code} name="reviewer" required defaultValue={old?.reviewer??""} className={input}><option value="">Choose reviewer</option>
    {language.reviewers.filter(u=>u.evaluate||tasks.every(t=>skills.indexOf(t)<3)).map(u=><option value={u.id} key={u.id}>{u.name}</option>)}</select></label>
  </div></fieldset>
  <div className="flex gap-3 flex-wrap">
   {tasks.length<skills.length&&<button className={secondary} type="button" onClick={()=>set([...tasks,skills.find(t=>!tasks.includes(t))!])}><Plus size={16}/>Add skill</button>}
   <button className={button}>Save revision</button>
  </div>
 </form>;
}

function Operation({action,id,save,queue=false}:{action:string;id:string;save:Command;queue?:boolean}){
 const reason=["return","withdraw","revoke","evaluate"].includes(action);
 return <form className="space-y-2" onSubmit={e=>{
  e.preventDefault();const fields=new FormData(e.currentTarget);
  save((queue?"outcome/":"decision/")+id,{action,remarks:fields.get("remarks")??"",
    ...(action==="evaluate"?{marks:{writing:Number(fields.get("writing"))}}:{})});
 }}>
  {reason&&<RequiredFieldsKey/>}
  {action==="evaluate"&&<label className="block">Writing score (%)<FieldMark required/><input type="number" name="writing" min={0} max={100} required className={input}/></label>}
  {reason&&<label className="block">{action==="evaluate"?"Evaluation rationale":labels[action]+" reason"}<FieldMark required/>
   <input name="remarks" className={input} required maxLength={600} pattern=".*\S.*"/></label>}
  <button className={["revoke","withdraw","return","archive"].includes(action)?secondary:button}>{labels[action]}</button>
 </form>;
}

function DeskContent(){
 const query=useData<Desk>(endpoint+"desk/");
 const [editing,edit]=useState<Revision|null|"new">(null);
 const [term,search]=useState("");
 const [filters,setFilters]=useState({language:"",kind:"",scale:"",category:"",state:""});
 const action=useMutation({mutationFn:async({path,data}:{path:string;data:unknown})=>{
  await api.post(endpoint+path+"/",data);edit(null);await query.refetch();
 }});
 const send:Command=(path,data)=>action.mutate({path,data});
 if(query.isError)return <Failure error={query.error} retry={()=>query.refetch()}/>;
 if(!query.data)return <p role="status">Loading certification desk...</p>;
 const desk=query.data;
 const states:Record<string,string>={draft:"Drafts",submitted:"Under review",changes:"Changes requested",approved:"Approved",published:"Published",withdrawn:"Withdrawn",archived:"Archived"};
 const matches=desk.records.filter(row=>row.title.toLocaleLowerCase().includes(term.trim().toLocaleLowerCase()) &&
   (["language","kind","scale","category"] as const).every(k=>!filters[k]||row[k]===filters[k]));
 const mine=matches.filter((row,i)=>row.owned&&matches.findIndex(other=>other.owned&&other.series===row.series)===i);
 const filtered=filters.state==="mine"?mine:matches.filter(row=>!filters.state||row.state===filters.state);
 return <fieldset disabled={action.isPending} className="space-y-5 min-w-0 [overflow-wrap:anywhere]">
  <section aria-label="Certification responsibilities" className="border-b pb-4 space-y-2">
   <h2 className="font-semibold text-lg">Your certification responsibilities</h2>
   <p className="text-sm text-muted-foreground">Academic publishing and certification have separate language permissions.</p>
   <dl>{desk.responsibilities.map(r=><div className="flex flex-wrap gap-x-3 text-sm" key={r.code}><dt className="font-semibold">{r.name}</dt>
    <dd>{r.actions.map(a=>({author:"Prepare programmes",review:"Review assigned programmes",evaluate:"Evaluate assigned assessments",publish:"Publish programmes",issue:"Issue specimens",revoke:"Revoke specimens"}[a]??a)).join(" · ")}</dd></div>)}</dl>
  </section>
  <div className="flex flex-wrap gap-3 items-center justify-between">
   <p className="text-sm text-muted-foreground">Local demonstration only · No accreditation or professional licence</p>
   {!!desk.languages.length&&<button className={editing?secondary:button} onClick={()=>edit(editing?null:"new")}><FilePlus2 size={18}/>{editing?"Cancel editing":"New programme"}</button>}
  </div>
  <p role="status">{action.isPending?"Saving...":action.isSuccess?"Saved.":""}</p>
  {action.isError&&<Failure error={action.error}/>}
  {editing?<Editor desk={desk} old={editing==="new"?undefined:editing} save={send}/>:<>
   {desk.queue.length>0&&<h2 className="flex gap-2 items-center text-xl font-semibold"><ClipboardCheck size={20}/>Assessment decisions</h2>}
   {desk.queue.map(q=><article key={q.id} className="space-y-3 border-l-4 border-primary pl-4">
    <h3 className="font-semibold">{q.title} · Edition {q.edition} · {q.percentage!==null?q.percentage+"%":"Awaiting evaluation"}</h3>
    <p className="text-sm">{q.number??"Attempt "+q.id.slice(0,8)}</p>
    {q.writing?.map(w=><div key={w.prompt}><p>{w.prompt}</p><p>Rubric: {w.rubric}</p><p className="whitespace-pre-wrap bg-muted p-3" dir="auto">{w.response}</p></div>)}
    <Operation queue id={q.id} action={q.action} save={send}/>
   </article>)}
   <h2 className="text-xl font-semibold">Programme revisions</h2>
   <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6">{["mine","draft","submitted","changes","approved","published"].map(state=>
    <button key={state} type="button" aria-pressed={filters.state===state} className={"rounded-lg border p-3 text-start focus-visible:ring-2 "+(filters.state===state?"border-primary bg-muted":"")}
     onClick={()=>setFilters({...filters,state})}><span className="block text-sm">{states[state]??"My programmes"}</span>
     <strong className="text-2xl">{state==="mine"?mine.length:matches.filter(row=>row.state===state).length}</strong></button>)}</div>
   <div className="grid sm:grid-cols-3 gap-3">
    <label>Search by programme title<input type="search" value={term} onChange={e=>search(e.target.value)} className={input}/></label>
    {(["language","kind","scale","category","state"] as const).map(k=><label key={k}>
      {{language:"Learning language",kind:"Credential type",scale:"Framework",category:"Professional category",state:"Revision status"}[k]}
      <select className={input} value={filters[k]} onChange={e=>setFilters({...filters,[k]:e.target.value})}><option value="">All</option>
      {(k==="state"?["mine",...Object.keys(states)]:Array.from(new Set(desk.records.map(r=>r[k]).filter(Boolean))).sort()).map(v=><option key={v} value={v}>
      {k==="state"?(states[v]??"My programmes"):k==="kind"?(v==="professional"?"Professional communication":"Language proficiency"):v}</option>)}</select></label>)}
   </div>
   <div className="flex items-center justify-between"><p role="status">{filtered.length} {filtered.length===1?"record":"records"}</p>
    <button className={secondary} type="button" onClick={()=>{search("");setFilters({language:"",kind:"",scale:"",category:"",state:""})}}>Clear filters</button></div>
   {!filtered.length&&<p className="py-4 text-muted-foreground">{desk.records.length?"No programmes match this view.":"No revisions assigned."}</p>}
   {filtered.map(row=><article className="border-t py-4 space-y-3" key={row.id}>
    <p className="text-sm text-muted-foreground">Updated <time dateTime={row.updated_at}>{new Date(row.updated_at).toLocaleDateString()}</time></p>
    <p className="text-primary font-semibold">{row.state==="changes"?"Changes requested":titleCase(row.state)}</p>
    <Standards row={row}/>
    {row.items?.map(t=><div key={t.skill} className="bg-muted p-3 text-sm">
      <p dir="auto">{t.prompt}</p>{t.options?t.options.map((option,i)=><p key={i}>{i+1}. {option}{i===t.correct_index?" (Correct)":""}</p>):<p>Rubric: {t.rubric}</p>}
    </div>)}
    {!!row.decisions.length&&<details><summary className="cursor-pointer"><History size={16} className="inline"/> Decision history</summary>
     {row.decisions.map(d=><p key={d.created_at}>{labels[d.action]} · {new Date(d.created_at).toLocaleString()} {d.remarks}</p>)}</details>}
    {row.revise&&<button className={secondary} onClick={()=>{edit(row);window.scrollTo(0,0)}}>Prepare revision</button>}
    {row.actions.map(a=><Operation action={a} id={row.id} save={send} key={a}/>)}
   </article>)}
  </>}
 </fieldset>;
}

export default function CertificationDesk(){
 return <Shell title="Certification programmes" role="signed-in"><DeskContent/></Shell>;
}
