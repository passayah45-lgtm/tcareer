"use client";
import {useProgramme} from "./Programme";
import {FieldMark} from "@/components/shared/FieldMark";

import {useState} from "react";
import {useMutation} from "@tanstack/react-query";
import Link from "next/link";
import {BookOpen,ChevronRight,Layers,Library,Search,Target} from "lucide-react";
import api from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {Shell,Pager,Failure,input,button,titleCase} from "./Shell";
import {base,root,usePage,useData,type Resource} from "./StudyData";
import {StartPractice} from "./StudyPractice";
import {SaveStudyWord} from "./SaveStudyWord";
import type {Definition} from "./activities/types";
import ui from "./WorkspaceUI.module.css";
export const academic=base+"academic/";
export type Taxonomy={pathways:Record<string,string>;skills:string[];levels:string[]};
export type Entry={id:string;kind:string;title:string;level:string;skills:string[];pathway:string;objective:string;demo:boolean};
type Checkpoint={state:"resume"|"review";attempt:string};
type Detail=Entry&{professional_courses?:{title:string;slug:string}[];description?:string;edition?:string;following?:boolean;checkpoint?:Checkpoint;next_module?:number|null;modules?:{title:string;objective:string;unavailable:number;progress:string;resources:(Resource&{completed:boolean;checkpoint?:Checkpoint})[]}[];
 practice?:string;attachment?:string;instructions?:string;related:Resource[];content?:Definition["content"]};
function PracticeAction({id,point}:{id:string;point?:Checkpoint}){
 const {root}=useProgramme();
 return point?<Link className={ui.action} href={root+"/practice/attempt/"+point.attempt}>{point.state==="resume"?"Resume practice":"Review practice"}</Link>:<StartPractice id={id} label="Start practice"/>;
}
function Member({r,inspect}:{inspect:(id:string)=>void;r:Resource&{checkpoint?:Checkpoint;completed?:boolean}}){return <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-t border-border py-2"><span>{r.title}{r.completed&&<small className="ml-2 text-muted-foreground">Completed</small>}</span><div className="flex flex-wrap items-center gap-2">{r.library_item?<button className={ui.action} onClick={()=>inspect(r.library_item!)}>Preview material</button>:r.href?<Link className={ui.action} href={r.href}>View course</Link>:<PracticeAction id={r.id} point={r.checkpoint}/>}</div></div>}
function Follow({edition}:{edition:string}){
 const q=useData<{version:number}>(base+"development/");
 const m=useMutation({mutationFn:()=>api.post(base+"development/follow/",{edition,version:q.data?.version})});
 return <div className={ui.tools}>{!m.isSuccess&&<button className={button} disabled={!q.data||m.isPending} onClick={()=>m.mutate()}>Follow this curriculum</button>}
 {m.isSuccess&&<Link className={button} href={root+"/plan"}>Continue learning</Link>}
 {q.isError&&<Failure error={q.error} retry={q.refetch}/>} {m.isError&&<Failure error={m.error} retry={q.refetch}/>}</div>
}
export function AcademicMaterial({initial}:{initial:string}){
 const [id,inspect]=useState(initial);
 return <Shell title="Learning material" role="signed-in"><Reader id={id} inspect={inspect}/></Shell>;
}
function Reader({id,inspect}:{id:string;inspect:(id:string)=>void}){
 const {academic,english}=useProgramme();
 const q=useData<Detail>(academic+"library/"+id+"/"),[notice,say]=useState(""),role=useAuthStore(s=>s.user?.role),teacher=role==="instructor";
 if(!q.data)return q.isError?<Failure error={q.error} retry={q.refetch}/>:<p role="status">Loading material...</p>;
 const d=q.data,c=d.content;
 async function download(){try{const {data}=await api.get(academic+"library/"+id+"/file/");const link=new URL(data.data.download_url,location.origin);
 if(link.username||link.password||(link.protocol!=="https:"&&!(link.protocol==="http:"&&link.origin===location.origin)))throw Error();location.assign(link.href)}catch{say("The file is unavailable. Please try again later.")}}
 const field=(key:string)=>{const v=Reflect.get(d,key);return typeof v==="string"?v:""};
 const total=d.modules?.length??0,finished=d.modules?.filter(m=>m.progress==="activities_finished").length??0;
 return <article className="space-y-5">
 <header className="grid gap-3 border-b border-border py-4 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
 <div className="space-y-2"><p className={ui.trail}>{d.demo&&<strong>Local demonstration · </strong>}{d.level} · {titleCase(d.pathway)} · {d.skills.map(titleCase).join(", ")}</p>
 <h2 className="text-2xl font-semibold">{d.title}</h2><p className="max-w-3xl">{d.description}</p></div>
 {teacher&&english&&<div className="flex flex-wrap gap-2"><button className={ui.action} onClick={async()=>{try{await navigator.clipboard.writeText([d.title,d.objective,d.instructions].filter(Boolean).join("\n\n"));say("Copied for your private lesson preparation.")}catch{say("Select and copy the preparation text above.")}}}>Copy preparation prompt</button><Link className={ui.action} href="/instructor/language-teaching/preparation">Lesson preparation</Link></div>}
 {role==="student"&&(d.edition?english&&(d.following?<Link className={button} href={root+"/plan"}>Continue learning</Link>:<Follow edition={d.edition}/>):d.practice&&<PracticeAction id={d.practice} point={d.checkpoint}/>)}</header><p role="status" className="empty:hidden">{notice}</p>
 {!!d.professional_courses?.length&&<section><h3 className="font-semibold">Associated courses</h3>{d.professional_courses.map(c=><Link key={c.slug} className={ui.action} href={"/courses/"+c.slug}>{c.title}</Link>)}</section>}
 <section className="grid gap-x-8 gap-y-3 sm:grid-cols-2"><div><h3 className="flex items-center gap-2 font-semibold"><Target size={17} aria-hidden/>Learning objective</h3><p>{d.objective}</p></div>
 {Object.entries({audience:"Intended learners",entry_level:"Recommended entry level",prerequisite:"Before you start",completion:"Completion requirements",rules:"Rules",examples:"Examples",mistakes:"Common mistakes",corrected:"Corrected examples",part_of_speech:"Part of speech",usage:"Usage notes",related_words:"Related words",preparation:"Preparation"}).map(([k,label])=>field(k)&&<div key={k}><h3 className="font-semibold">{label}</h3><p dir="auto" className="whitespace-pre-line">{field(k)}</p></div>)}</section>
 {d.modules&&<section aria-labelledby="module-title"><div className="flex flex-wrap items-center justify-between gap-3 border-y border-border py-3">
 <h3 id="module-title" className="flex items-center gap-2 text-lg font-semibold"><Layers size={19} aria-hidden/>Curriculum modules</h3>
 {role==="student"&&total>0&&<label className="flex flex-wrap items-center gap-2 text-sm">{finished} of {total} modules finished <progress value={finished} max={total} className="h-2 w-24 accent-primary"/></label>}</div>
 <ol className="divide-y divide-border">{d.modules.map((m,i)=><li key={i} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-3 py-3">
 <span aria-hidden className="grid h-8 place-items-center rounded bg-muted text-sm font-semibold">{i+1}</span>
 <div><div className="flex flex-wrap items-baseline gap-x-3"><h4 className="font-semibold">{m.title}</h4>{role==="student"&&i===d.next_module&&<small className="text-primary">Suggested next module</small>}</div>
 <p className="mb-2 text-sm text-muted-foreground">{m.objective}</p>{m.resources.map(r=><Member key={r.id} r={r} inspect={inspect}/>)}{!!m.unavailable&&<p>Some materials in this edition are no longer available.</p>}</div></li>)}</ol></section>}
 {d.instructions&&<p>{d.instructions}</p>}{c?.passage&&<p className="whitespace-pre-line">{c.passage}</p>}{c?.topic&&<p>{c.topic}</p>}{c?.cards?.map((v,i)=><details key={i}><summary>{v.word}</summary><p>{v.definition}</p><p>{v.example}</p>{english&&role==="student"&&d.practice&&<SaveStudyWord revision={d.practice} index={i}/>}</details>)}
 {d.attachment&&<button className={ui.action} onClick={download}>Open supporting file</button>}

 {d.related.map(r=><Member key={r.id} r={r} inspect={inspect}/>)}<details className="border-t border-border py-3"><summary className="cursor-pointer font-semibold">About this material</summary><dl className="mt-3 grid gap-3 sm:grid-cols-2">{Object.entries({source:"Source",licence:"Licence"}).map(([k,label])=>field(k)&&<div key={k}><dt className="font-semibold">{label}</dt><dd>{field(k)}</dd></div>)}</dl>{d.demo&&<p className="mt-2 text-sm">Published for local demonstration, not independent academic validation.</p>}</details></article>
}
function Browse(){
 const [draft,set]=useState<Record<string,string>>({}),[filters,apply]=useState<Record<string,string>>({}),[p,page]=useState(1),[id,select]=useState("");
 const t=useData<Taxonomy>(academic+"taxonomy/"),q=usePage<Entry>(academic+"library/?"+new URLSearchParams({...filters,page:String(p)}));
 const role=useAuthStore(s=>s.user?.role),[parent,setParent]=useState("");
 if(id)return <><button className={ui.action} onClick={()=>{select(parent);setParent("")}}>{parent?"Back to curriculum":"Back to library"}</button><Reader key={id} id={id} inspect={next=>{setParent(parent||id);select(next)}}/></>;
 const choices=(key:string,label:string,options:Record<string,string>)=><div><label htmlFor={"library-"+key}><span>{label}<FieldMark required={false}/></span></label><select aria-required={false} id={"library-"+key} className={input} value={draft[key]||""} onChange={e=>set({...draft,[key]:e.target.value})}><option value="">All</option>{Object.entries(options).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select></div>;
 const pairs=(vals:string[])=>Object.fromEntries(vals.map(v=>[v,titleCase(v)]));
 return <div className="space-y-5"><nav className="flex flex-wrap gap-3"><Link className={ui.action} href={root+"/courses"}>English courses</Link>{role==="student"&&<><Link className={ui.action} href={root+"/continue"}>Continue learning</Link><Link className={ui.action} href={root+"/practice/history"}>Practice history</Link></>}</nav>
 {t.isError?<Failure error={t.error} retry={t.refetch}/>:t.data&&<form className="grid items-end gap-3 sm:grid-cols-3 lg:grid-cols-6" onSubmit={e=>{e.preventDefault();apply(Object.fromEntries(Object.entries(draft).filter(([,v])=>v)));page(1)}}>
 {choices("kind","Material type",{curriculum:"Curriculum",resource:"Practice resource"})}{choices("pathway","Pathway",t.data.pathways)}{choices("level","CEFR level",pairs(t.data.levels))}{choices("skill","Skill",pairs(t.data.skills))}<label><span>Topic<FieldMark required={false}/></span><input aria-required={false} className={input} maxLength={160} value={draft.topic||""} onChange={e=>set({...draft,topic:e.target.value})}/></label><button className={button}><Search size={16}/>Search</button></form>}
 {q.isError?<Failure error={q.error} retry={q.refetch}/>:q.isPending?<p role="status">Loading library...</p>:<>
 {(["curriculum","resource"] as const).map(kind=>{
  const rows=q.data.rows.filter(r=>r.kind===kind);
  if(!rows.length)return null;
  const Icon=kind==="curriculum"?Library:BookOpen;
  return <section key={kind} aria-labelledby={"library-group-"+kind} className="space-y-2"><h2 id={"library-group-"+kind} className="flex items-center gap-2 text-lg font-semibold"><Icon aria-hidden size={18}/>{kind==="curriculum"?"Curricula":"Practice resources"}</h2><div className="grid gap-3 sm:grid-cols-2">{rows.map(r=><button key={r.id} className="rounded-md border border-border bg-card p-4 text-left hover:border-primary" onClick={()=>select(r.id)}><span className={ui.trail}>{r.level} · {titleCase(r.kind)}{r.demo?" · Demo":""}</span><strong className="my-2 block text-lg">{r.title}</strong><span>{r.objective}</span><ChevronRight aria-hidden size={16}/></button>)}</div></section>
 })}
 {!q.data.count&&<p>No published materials match these filters.</p>}<Pager page={p} set={page} count={q.data.count}/></>}</div>
}
export function AcademicLibrary(){return <Shell title="English curriculum and resources" role="signed-in"><Browse/></Shell>}
