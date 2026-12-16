"use client";
import {FieldMark} from "@/components/shared/FieldMark";

import Link from "next/link";
import {useEffect,useState} from "react";
import {ArrowLeft,BookOpen,ClipboardList,MessagesSquare} from "lucide-react";
import {getLearningHistory} from "@/lib/api/ai.api";
import type {AILearningHistory} from "@/types/ai.types";
import {StudyPlanSummary} from "@/components/ai/StudyPlanSummary";
import {LearningSources} from "@/components/ai/LearningAvailability";

const tabs=[["sessions","Tutor sessions",MessagesSquare],["plans","Study plans",BookOpen],["feedback","Quiz feedback",ClipboardList]] as const;
type Tab=typeof tabs[number][0];
const dateOf=(s:string)=>new Date(s).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});
const dayOf=(s:string)=>{const d=new Date(s);return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-")};
export default function AILearningHistoryPage(){
 const [history,setHistory]=useState<AILearningHistory|null>(null),[error,fail]=useState(false),[retry,again]=useState(0);
 const [tab,setTab]=useState<Tab>("sessions"),[search,query]=useState(""),[date,setDate]=useState(""),[page,flip]=useState(0);
 useEffect(()=>{function select(){const t=tabs.find(([k])=>"#"+k===location.hash);setTab(t?.[0]??"sessions");query("");setDate("");flip(0)}select();window.addEventListener("hashchange",select);return ()=>window.removeEventListener("hashchange",select)},[]);
 useEffect(()=>{let active=true;getLearningHistory().then(h=>{if(active)setHistory(h)}).catch(()=>{if(active)fail(true)});return ()=>{active=false}},[retry]);
 const rows=!history?[]:tab==="sessions"?history.tutor_sessions.map(s=>({id:s.id,title:s.question||s.lesson_title||s.course_title,context:[s.course_title,s.lesson_title].filter(Boolean).join(" · "),when:s.created_at,sim:s.simulated,action:"Read response",detail:<><p className="whitespace-pre-wrap">{s.answer||"No response saved."}</p><LearningSources sources={s.context?.retrieval?.citations}/></>})):
 tab==="plans"?history.study_plans.map(p=>({id:p.id,title:p.title,context:p.pace+" · "+p.available_minutes_per_day+" minutes per day",when:p.created_at,sim:p.simulated,action:"Review plan",detail:<StudyPlanSummary plan={p}/>})):
 history.quiz_feedback.map(f=>({id:f.id,title:f.course_title,context:"Quiz feedback",when:f.created_at,sim:f.simulated,action:"Read feedback",detail:<div className="space-y-2"><p className="whitespace-pre-wrap">{f.explanation||"No explanation saved."}</p>{f.correct_reasoning.map((v,i)=><p key={i}>{v}</p>)}{f.next_actions.map((v,i)=><p key={i}>{v}</p>)}</div>}));
 const filtered=rows.filter(r=>(!date||dayOf(r.when)===date)&&(r.title+" "+r.context).toLowerCase().includes(search.trim().toLowerCase()));
 return <main className="mx-auto min-h-[65vh] max-w-4xl space-y-5 px-4 py-7"><Link className="btn-base btn-secondary" href="/ai/learning"><ArrowLeft size={16}/>Learning tutor</Link><h1 className="text-2xl font-semibold">AI Learning history</h1>
 <nav className="flex flex-wrap gap-2 border-b pb-3" aria-label="History category">{tabs.map(([k,title,Icon])=><a className={"btn-base "+(k===tab?"btn-primary":"btn-secondary")} key={k} href={"#"+k} aria-current={k===tab?"page":undefined}><Icon size={16} aria-hidden/>{title}</a>)}</nav>
 {error?<p role="alert">We couldn&apos;t load learning history. <button className="btn-base btn-secondary" onClick={()=>{fail(false);again(retry+1)}}>Retry</button></p>:!history?<p role="status">Loading learning history...</p>:<>
 <div className="flex flex-wrap items-end gap-3"><label className="grid grow gap-1 text-sm"><span>Search recent records<FieldMark required={false}/></span><input aria-required={false} className="input" type="search" value={search} onChange={e=>{query(e.target.value);flip(0)}}/></label><label className="grid gap-1 text-sm"><span>Activity date<FieldMark required={false}/></span><input aria-required={false} className="input" type="date" value={date} onChange={e=>{setDate(e.target.value);flip(0)}}/></label></div>
 <section aria-label={tabs.find(t=>t[0]===tab)?.[1]} className="divide-y border-y">{filtered.slice(page*8,page*8+8).map(r=><details key={r.id} className="py-1"><summary className="cursor-pointer rounded p-3 hover:bg-muted focus-visible:ring-2"><strong className="break-words">{r.title}</strong><span className="mt-1 block text-sm text-muted-foreground">{r.context} · <time dateTime={r.when}>{dateOf(r.when)}</time>{r.sim&&" · Simulated"}</span><span className="mt-1 block text-sm text-primary">{r.action}</span></summary><div className="px-4 pb-4">{r.detail}</div></details>)}</section>
 {!filtered.length&&<p role="status">{search||date?"No recent records match these filters.":tab==="sessions"?"No tutor sessions yet.":tab==="plans"?"No study plans yet.":"No quiz feedback yet."}</p>}
 {filtered.length>8&&<nav className="flex items-center gap-3" aria-label="History pages"><button className="btn-base btn-secondary" disabled={!page} onClick={()=>flip(page-1)}>Previous</button>{page+1} of {Math.ceil(filtered.length/8)}<button className="btn-base btn-secondary" disabled={(page+1)*8>=filtered.length} onClick={()=>flip(page+1)}>Next</button></nav>}</>}</main>
}
