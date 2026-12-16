"use client";

import {useState} from "react";
import Link from "next/link";
import {Award, Download, FileCheck2, Languages, ShieldCheck} from "lucide-react";
import {useMutation} from "@tanstack/react-query";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";
import api from "@/lib/api/client";
import {button, Failure, input, titleCase} from "./Shell";
import {useData} from "./StudyData";

export const endpoint="/certificates/language/";
export type Programme={
 id:string; title:string; edition:number; state:string; available:boolean; description:string;
 category:string; scale:string; level:string; language:string; code:string; attempts:number;
 threshold:number; prerequisite:string; institution:string; register:boolean; ordinal:number;
 skills:{skill:string; weight:number; minimum:number; human:boolean}[];
};
type Attempt={
 id:string; ordinal:number; programme:Programme; status:string; percentage:number|null;
 scores:Record<string,number>|null; number:string|null;
 tasks?:{id:string; prompt:string; skill:string; options?:string[]}[];
};

export function Standards({row}:{row:Programme}){
 return <div className="space-y-2 text-sm">
  <p className="flex flex-wrap items-center gap-2 text-muted-foreground"><Languages size={17} aria-hidden/>
    <bdi>{row.language}</bdi> / <bdi>{row.scale}</bdi> / <bdi>{row.level}</bdi> · Edition {row.edition}</p>
  <h3 dir="auto" className="font-semibold text-lg">{row.title}</h3>
  <p dir="auto">{row.description}</p>
  <p>{row.category?<><bdi>{row.category}</bdi> communication · Not a licence or occupational qualification</>:"Language proficiency · Limited to assessed skills"}</p>
  <ul className="divide-y">{row.skills.map(i=><li key={i.skill} className="py-2 flex justify-between gap-2 flex-wrap">
   <strong>{titleCase(i.skill)} · {i.human?"Human review":"Multiple choice"}</strong>
   <span>{i.weight}% weight · {i.minimum}% minimum</span></li>)}</ul>
  <p>Complete every task, meet each minimum and score at least {row.threshold}% overall. Up to {row.attempts} {row.attempts===1?"attempt":"attempts"}.</p>
  <p>Eligibility: active learner{row.prerequisite?" with a valid award for "+row.prerequisite:" · No prerequisite award"}.</p>
  <p className="text-muted-foreground">{row.institution} · Verify by number or QR after issuance.</p>
 </div>;
}

export function LanguageAwards(){
 const query=useData<{programmes:Programme[]; history:Attempt[]}>(endpoint);
 const [term,search]=useState("");
 const [language,filter]=useState("");
 const [message,notify]=useState("");
 const action=useMutation({mutationFn:async({path,data}:{path:string;data?:unknown})=>{
   notify("");
   if(data){
     await api.post(endpoint+path+"/",data);
     await query.refetch();
     notify(path.startsWith("start")?"Registered. Complete the tasks below.":"Submitted. Check your assessment history.");
   }else{
     const response=await api.get(endpoint+path+"/",{responseType:"blob"});
     const link=document.createElement("a");
     link.href=URL.createObjectURL(response.data);link.download="T-Career-demonstration.pdf";link.click();
     setTimeout(()=>URL.revokeObjectURL(link.href),10000);
   }
 }});
 if(query.isError)return <Failure error={query.error} retry={()=>query.refetch()}/>;
 if(!query.data)return <p role="status">Loading language programmes...</p>;
 const {programmes,history}=query.data;
 const matches=programmes.filter(row=>(!language||row.code===language)&&
   [row.title,row.category,row.language,row.level].join(" ").toLocaleLowerCase().includes(term.trim().toLocaleLowerCase()));
 return <section className="space-y-5 border-b pb-7 mb-7 [overflow-wrap:anywhere]">
  <h2 className="flex items-center gap-2 text-xl font-semibold"><Award className="text-primary" aria-hidden/>Language certification</h2>
  <p className="border-l-4 border-amber-500 pl-3 text-sm">Local demonstration only. No accredited qualifications are issued.</p>
  {!!programmes.length&&<div className="grid sm:grid-cols-2 gap-3">
    <label>Search programmes<FieldMark required={false}/><input type="search" className={input} value={term} onChange={e=>search(e.target.value)}/></label>
    <label>Language<FieldMark required={false}/><select value={language} className={input} onChange={e=>filter(e.target.value)}>
    <option value="">All languages</option>{Array.from(new Map(programmes.map(p=>[p.code,p.language]))).map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
  </div>}
  {!matches.length&&<p>{programmes.length?"No matching programmes.":"No programmes are available."}</p>}
  {matches.map(row=><article key={row.id} className="p-4 border rounded-lg space-y-4">
   <Standards row={row}/>
   {row.register?<button className={button} disabled={action.isPending} onClick={()=>action.mutate({path:"start/"+row.id,data:{ordinal:row.ordinal}})}>
    {row.ordinal===1?"Register and start":"Start next attempt"}</button>:<p className="font-semibold">{!row.available?"Not available for assessment":history.some(h=>h.programme.id===row.id)?"See assessment history below":"Registration unavailable"}</p>}
  </article>)}
  <h2 className="flex items-center gap-2 font-semibold text-lg"><FileCheck2 size={20} aria-hidden/>Assessment history</h2>
  {!history.length&&<p>No language assessments started.</p>}
  <p role="status">{action.isPending?"Working...":message}</p>
  {action.isError&&<Failure error={action.error}/>}
  {history.map(h=><article key={h.id} className="border-t pt-4 space-y-3">
    <h3 className="font-semibold"><bdi>{h.programme.title}</bdi> · Edition {h.programme.edition} · Attempt {h.ordinal}</h3>
    <p>{h.status==="evaluating"?"Awaiting human assessment":h.status==="passed"?"Passed · Awaiting issuance":titleCase(h.status)}
    {h.percentage!==null&&" · "+h.percentage+"% overall"}</p>
    {h.scores&&<p>{Object.entries(h.scores).map(([name,n])=>titleCase(name)+" "+n+"%").join(" · ")}</p>}
    {h.tasks?<form className="space-y-4" onSubmit={e=>{
      e.preventDefault();const fields=new FormData(e.currentTarget);
      const answers=Object.fromEntries(h.tasks!.map(t=>[t.id,t.options?Number(fields.get(t.id)):fields.get(t.id)]));
      action.mutate({path:"submit/"+h.id,data:{answers}});
    }}>
     <RequiredFieldsKey/>
     {h.tasks.map(t=>t.options?<fieldset key={t.id}><legend className="font-medium"><bdi>{t.prompt}</bdi><FieldMark required/></legend>
      {t.options.map((value,i)=><label key={i} className="flex items-center gap-3 min-h-11"><input type="radio" name={t.id} required value={i}/><bdi>{value}</bdi></label>)}</fieldset>:
      <label className="block" key={t.id}><bdi>{t.prompt}</bdi><FieldMark required/><textarea className={input} required name={t.id} maxLength={4000} dir="auto"/></label>)}
     <button className={button} disabled={action.isPending}>Submit assessment</button>
    </form>:h.status==="started"&&<p>This assessment is no longer available.</p>}
    {h.number&&<div className="flex flex-wrap gap-3">
      {h.status==="issued"&&<button className={button} disabled={action.isPending} onClick={()=>action.mutate({path:"pdf/"+h.id})}><Download size={17} aria-hidden/>Download PDF</button>}
      <Link href={"/verify/"+h.number} className="btn-base btn-secondary"><ShieldCheck size={17} aria-hidden/>Verify credential</Link>
    </div>}
  </article>)}
 </section>;
}
