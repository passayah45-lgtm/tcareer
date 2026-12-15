"use client";
import Link from "next/link";
import {useState} from "react";
import {useMutation} from "@tanstack/react-query";
import ui from "./WorkspaceUI.module.css";
import study from "./StudyWorkspace.module.css";
import hub from "./LearningHub.module.css";
import {ArrowUp,ArrowDown,BookOpen,BookMarked,Headphones,Mic,PenLine,AudioLines,SpellCheck,MessageSquare,Target,Flag,GraduationCap,SlidersHorizontal,ClipboardCheck,NotebookPen,ChevronRight,Save,Check,History,type LucideIcon} from "lucide-react";
import api from "@/lib/api/client";
import {Shell,Failure,titleCase,button,textLink} from "./Shell";
import {base,root,useData,type PlanData} from "./StudyData";
import {StartPractice} from "./StudyPractice";
import StudyDevelopment from "./StudyDevelopment";

function Resume({rows}:{rows:PlanData["checkpoints"]}){
 const [kind,select]=useState("");const kinds=[...new Set(rows.map(r=>r.kind))];
 const icons:Record<string,LucideIcon>={"Independent practice":NotebookPen,"Enrolled course":BookOpen,Homework:ClipboardCheck,"Learning plan":Target,"Vocabulary recall":BookMarked,Revision:History};
 const visible=rows.filter(r=>!kind||r.kind===kind);
 return <div className={study.stack} data-study-workspace><div className={study.bar}><h2>Saved activities</h2>
 {rows.length>0&&<label className={study.facts}>Activity type<select className="input" value={kind} onChange={e=>select(e.target.value)}><option value="">All activities</option>{kinds.map(k=><option key={k}>{k}</option>)}</select></label>}</div>
 {visible.length?<ul className={study.rows}>{visible.map(r=>{const Icon=icons[r.kind]??BookOpen;return <li key={r.href}><Link className={study.row} href={r.href} aria-label={"Resume "+r.title}><Icon size={22} aria-hidden/><span className={study.copy}><span className={study.type}>{r.kind}</span><strong>{r.title}</strong><span className={study.facts}>{r.kind==="Learning plan"?"Saved plan":"In progress"}{r.progress&&" · "+r.progress} · Last activity <time dateTime={r.date}>{new Date(r.date).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"})}</time></span></span><span className={study.type}>Resume <ChevronRight size={16} aria-hidden/></span></Link></li>})}</ul>:
 <div><p>No unfinished learning yet.</p><Link href={root+"/practice"} className={ui.action}>Explore independent practice <ChevronRight size={16} aria-hidden/></Link></div>}</div>
}
export function LastCheckpoint(){
  const q=useData<PlanData>(base+"plan/");
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  if(!q.data)return <p>Loading learning activity...</p>;
  const rows=q.data.checkpoints.filter(c=>c.kind!=="Homework"&&c.kind!=="Revision").slice(0,3);
  return rows.length?<ul className={hub.checkpoints}>{rows.map(c=><li key={c.href}>
    <small>{c.kind} · <time dateTime={c.date}>{new Date(c.date).toLocaleDateString()}</time></small><h3>{c.title}</h3>{c.progress&&<p>{c.progress}</p>}
    <Link className={hub.jump} href={c.href} aria-label={"Resume "+c.title}>Resume <ChevronRight aria-hidden size={15}/></Link>
  </li>)}</ul>:<p className={hub.hint}>No unfinished courses or practice to resume.</p>;
}
const skillIcons:Record<string,LucideIcon>={grammar:SpellCheck,vocabulary:BookMarked,reading:BookOpen,listening:Headphones,speaking:Mic,writing:PenLine,pronunciation:AudioLines};
function Sequence({data:d,refresh}:{data:PlanData;refresh:()=>void}){
 const [order,set]=useState(d.priorities),[notice,say]=useState("");
 const m=useMutation({mutationFn:(body:object)=>api.post(base+"plan/",body),onSuccess:()=>{say("Learning plan updated.");refresh()}});
 const move=(i:number,j:number)=>{const next=[...order];[next[i],next[j]]=[next[j],next[i]];set(next);say("")};
 const facts:[string,string,LucideIcon][]=[["Learning objective",d.goal?titleCase(d.goal):"Not selected",Target],["Self-reported level",d.current_level||"Not set",GraduationCap],["Target level",d.target||"Not set",Flag],["Provisional placement",d.placement||"Not assessed",ClipboardCheck],["Learning preferences",d.preferences?.map(titleCase).join(", ")||"Not selected",SlidersHorizontal]];
 const advice=(r:PlanData["teacher_advice"][number])=><article className={ui.advice} key={r.booking}><small>{r.teacher||"Teacher feedback"}{r.published_at&&" · "+new Date(r.published_at).toLocaleDateString(undefined,{dateStyle:"medium"})}</small><h3>{r.title}</h3>{r.practice&&<p>{r.practice}</p>}{r.next_topic&&<p>Next topic: {r.next_topic}</p>}<div className={ui.tools}><Link className={ui.action} href={r.href}><MessageSquare size={15} aria-hidden/>View feedback</Link>{(["words","corrections"] as const).filter(k=>r[k]).map(k=>{const saved=d.revision?.booking===r.booking&&d.revision?.kind===k;return <button className={ui.action} key={k} disabled={m.isPending||saved} onClick={()=>m.mutate({action:"revision",kind:k,booking:r.booking})}>{saved?<Check aria-hidden size={15}/>:<BookMarked aria-hidden size={15}/>} {k==="words"?"Vocabulary revision":"Grammar revision"}{saved?" saved":""}</button>})}</div></article>;
 return <div className={ui.plan}><section><div className={ui.heading}><h2>My learning goals</h2><Link className={ui.action} href={root}><SlidersHorizontal size={16} aria-hidden/>Edit preferences</Link></div><dl className={ui.facts}>{facts.map(([label,value,Icon])=><div key={label}><dt><Icon size={16} aria-hidden/>{label}</dt><dd>{value}</dd></div>)}</dl></section>
 <section><div className={ui.heading}><h2>Study priorities</h2></div><div className={ui.skills}>{d.skills.map(k=>{const Icon=skillIcons[k]??BookOpen;return <label className={ui.skill} key={k}><input type="checkbox" checked={order.includes(k)} onChange={e=>{set(e.target.checked?[...order,k]:order.filter(s=>s!==k));say("")}}/><Icon size={17} aria-hidden/>{titleCase(k)}</label>})}</div>
 <ol className={ui.order} aria-label="Priority order">{order.map((k,i)=><li key={k}>{titleCase(k)}<button title={"Move "+k+" earlier"} aria-label={"Move "+k+" earlier"} disabled={!i} onClick={()=>move(i,i-1)}><ArrowUp size={16}/></button><button title={"Move "+k+" later"} aria-label={"Move "+k+" later"} disabled={i===order.length-1} onClick={()=>move(i,i+1)}><ArrowDown size={16}/></button></li>)}</ol><button className={button} disabled={m.isPending} onClick={()=>m.mutate({action:"sequence",priorities:order})}><Save size={16} aria-hidden/>Save priorities</button></section>
 <section><div className={ui.heading}><h2>Recommended next steps</h2></div>{!d.recommendations.length&&<p className={ui.empty}>No approved courses or practice sets match these preferences yet. <Link className={textLink} href={root+"/courses"}>Browse English courses</Link></p>}<div className={ui.resources}>{d.recommendations.map(r=><article className={ui.resource} key={r.id}><span className={ui.trail}>{r.href?<BookOpen aria-hidden size={17}/>:<NotebookPen aria-hidden size={17}/>} {r.href?"English course":"Independent practice"}</span><h3>{r.title}</h3><small>{titleCase(r.category)}{r.level&&" · "+r.level}{r.demo&&" · Local demo"}</small><p>{r.reason}</p>{d.checkpoints.find(c=>c.resource===r.id)?<Link className={ui.action} href={d.checkpoints.find(c=>c.resource===r.id)!.href}>Continue <ChevronRight size={15}/></Link>:r.href?<Link href={r.href} className={ui.action}>View course<ChevronRight size={15}/></Link>:<StartPractice id={r.id} label="Start practice"/>}</article>)}</div></section>
 <section><div className={ui.heading}><h2>Teacher recommendations</h2><Link className={ui.action} href={root+"/progress?view=feedback"+(d.demo?"&demo=1":"")}><History size={15} aria-hidden/>View all feedback</Link></div>{!d.teacher_advice.length?<p className={ui.empty}>No published teacher recommendations yet.</p>:<><h3>Most recent</h3>{advice(d.teacher_advice[0])}{d.teacher_advice.length>1&&<details className={ui.group}><summary>Previous recommendations ({d.teacher_advice.length-1})</summary>{d.teacher_advice.slice(1).map(advice)}</details>}</>}</section>
 {d.checkpoints.some(c=>c.kind==="Revision")&&<div><button className={ui.action} disabled={m.isPending} onClick={()=>m.mutate({action:"finish_revision"})}><Check size={15}/>Finish saved revision</button></div>}
 <p>{d.completed_practice} finished independent practice attempts{d.demo?" (local demo)":""}</p><p role="status">{notice}</p>{m.isError&&<Failure error={m.error}/>}</div>
}
function Contents({resume}:{resume:boolean}){const q=useData<PlanData>(base+"plan/");return <>{q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?"Loading learning plan...":resume?<Resume rows={q.data.checkpoints}/>:<div className={ui.plan}><StudyDevelopment/><Sequence data={q.data} refresh={q.refetch}/></div>}</>}
export function LearningPlan({resume=false}:{resume?:boolean}){return <Shell role="student" header={resume?<header className="my-6 flex flex-wrap items-end justify-between gap-3"><div><p className={study.type}><BookOpen size={16} aria-hidden/>English workspace</p><h1 className="mt-1 text-2xl font-semibold">Continue learning</h1></div><Link className={ui.action} href={root+"/practice/history"}><History size={16} aria-hidden/>Practice history</Link></header>:undefined} title={resume?"Continue learning":"My learning plan"}><Contents resume={resume}/></Shell>}
