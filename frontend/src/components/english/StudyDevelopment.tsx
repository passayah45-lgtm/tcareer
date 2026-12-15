"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import Link from "next/link";
import {useRef,useState} from "react";
import {useMutation} from "@tanstack/react-query";
import {CalendarDays,RefreshCw,Target,BookCheck,Layers,ChevronRight} from "lucide-react";
import api from "@/lib/api/client";
import {base,root,useData} from "./StudyData";
import {StartPractice} from "./StudyPractice";
import {button,Failure,input,titleCase} from "./Shell";
import ui from "./WorkspaceUI.module.css";

type Word={id:string;word:string;definition:string;example?:string;usage?:string;part_of_speech?:string;pronunciation?:string;source:string;version:number};
type Entry={revision:string;index:number};
type Data={day:string;week_start:string;timezone:string;demo:boolean;daily:null|{id:string;title:string;reason:string;resume:string|null};version:number;
 targets:Record<string,number|string>&{reminders?:boolean};week:{activities:number;reviews:number;days:number};by_skill:Record<string,number>;milestones:string[];
 objective:{correct:number|null;possible:number|null};feedback_skills:{skill:string;assessment:string}[];
 next_steps:Record<string,{objective:string;title:string;resource:string}>;
 curriculum:null|{unavailable:boolean;title?:string;edition?:number;total?:number;finished?:number;blocked?:boolean;newer?:boolean;next?:{module:string;module_objective:string;id:string;href:string|null}};
 due:number;next_word:Word|null;recent_reviews:{term:string;rating:string;reviewed_on:string;next_due:string}[];
 words:(Entry&{word:string;definition:string})[];corrections:(Entry&{original:string;corrected:string;topic?:string;explanation?:string;practice?:string;practice_id?:string})[]};
const path=base+"development/";
const limits=[["minutes_per_day","Study minutes per day",720],["days_per_week","Study days per week",7],
 ["activities_per_week","Practice activities per week",100],["reviews_per_week","Vocabulary reviews per week",700]] as const;

function Workspace({d,refresh}:{d:Data;refresh:()=>Promise<unknown>}){
 const [reveal,setReveal]=useState(""),[notice,say]=useState("");
 const keys=useRef(new Map<string,string>());
 function key(id:string){if(!keys.current.has(id))keys.current.set(id,crypto.randomUUID());return keys.current.get(id)!}
 const m=useMutation({mutationFn:({action,body}:{action:string;body:object;message:string})=>api.post(path+action+"/",body),
   onSuccess:async(_,v)=>{await refresh();say(v.message)}});
 function save(action:string,body:object,message:string){say("");m.mutate({action,body,message})}
 const w=d.next_word, pick=d.daily;
 return <section aria-label="Daily learning" className={ui.plan}>
 <div><div className={ui.heading}><h2><CalendarDays size={18} className="inline" aria-hidden/> Today’s practice</h2><small>{d.day} · {d.timezone}</small></div>
 {pick?<article className={ui.advice}><h3>{pick.title}</h3><p>{pick.reason}</p><div className={ui.tools}>{pick.resume?<Link href={pick.resume} className={button}>Resume activity</Link>:<StartPractice id={pick.id} label="Start today’s practice"/>}
 <button type="button" disabled={m.isPending} className={ui.action} onClick={()=>save("replace",{resource:pick.id},"Practice suggestion updated.")}><RefreshCw size={15} aria-hidden/>Choose another</button></div></article>:<p>No new practice to suggest today. <Link className={ui.action} href={root+"/continue"}>Continue learning</Link></p>}</div>
 <div><h2><Target size={18} className="inline" aria-hidden/> This week</h2><nav aria-label="Weekly learning records" className={ui.weekCards}>{([["days","Study days",d.week.days,"days_per_week",CalendarDays],["activities","Finished activities",d.week.activities,"activities_per_week",BookCheck],["reviews","Vocabulary reviews",d.week.reviews,"reviews_per_week",Layers]] as const).map(([kind,label,value,target,Icon])=><Link key={kind} href={root+"/week/"+kind+"?week="+d.week_start} className={ui.weekCard}><Icon size={18} aria-hidden/><span>{label}</span><strong>{value}{d.targets[target]?" / "+d.targets[target]:""}</strong><ChevronRight size={15} aria-hidden/></Link>)}</nav>
 {d.demo&&<small>Local demonstration activity</small>}
 <details className={ui.group}><summary>Weekly targets</summary><form key={d.version} onSubmit={e=>{e.preventDefault();const values=new FormData(e.currentTarget),targets:Record<string,string|number|boolean>={};values.forEach((v,k)=>{if(String(v).trim())targets[k]=k==="reminders"?true:k==="objective"?String(v).trim():Number(v)});save("targets",{targets,version:d.version},"Study targets saved.")}}>
 <div className={ui.resources}>{limits.map(([k,label,max])=><label key={k}><span>{label}<FieldMark required={false}/></span><input aria-required={false} type="number" min="1" max={max} name={k} defaultValue={d.targets[k]??""} className={input}/></label>)}</div>
 <label><span>Curriculum objective<FieldMark required={false}/></span><input aria-required={false} name="objective" maxLength={180} defaultValue={d.targets.objective??""} className={input}/></label><label className={ui.skill}><input type="checkbox" name="reminders" defaultChecked={!!d.targets.reminders}/>In-app study reminder (at most once a day)</label><button disabled={m.isPending} className={ui.action}>Save study targets</button></form></details></div>
 <div><div className={ui.heading}><h2>My curriculum</h2><Link className={ui.action} href={root+"/curriculum"}>Curriculum library</Link></div>
 {!d.curriculum?<p>Choose a published curriculum to follow.</p>:d.curriculum.unavailable?<p>Your selected curriculum is no longer available. Choose another from the library.</p>:<><h3>{d.curriculum.title}</h3><p>Edition {d.curriculum.edition} · All linked activities finished in {d.curriculum.finished} of {d.curriculum.total} modules.</p>
 {d.curriculum.newer&&<p>A newer edition is available in the library. Your selection has not changed.</p>}{d.curriculum.blocked&&<p>The next required resource is unavailable.</p>}
 {d.curriculum.next&&<article className={ui.advice}><strong>{d.curriculum.next.module}</strong><p>{d.curriculum.next.module_objective}</p>{d.curriculum.next.href?<Link className={ui.action} href={d.curriculum.next.href}>View course</Link>:<StartPractice id={d.curriculum.next.id} label="Open next module activity"/>}</article>}</>}</div>
 <div id="vocabulary"><div className={ui.heading}><h2>Vocabulary revision</h2><Link className={ui.action} href={root+"/vocabulary"}>My vocabulary</Link></div><p>{d.due?d.due+" ready for review":"No vocabulary due today."}</p>
 {w&&<article className={ui.resource}><small>{w.source}</small><h3>{w.word}</h3>{reveal!==w.id?<button className={ui.action} disabled={m.isPending} onClick={async()=>{try{await m.mutateAsync({action:"begin-recall",body:{},message:""});setReveal(w.id)}catch{/* Request error is shown below. */}}}>Reveal meaning</button>:<><p>{w.definition}</p>{[w.part_of_speech,w.example,w.pronunciation,w.usage].filter(Boolean).map((v,i)=><p key={i}>{v}</p>)}<fieldset><legend>How did recall feel?</legend><div className={ui.tools}>{["again","difficult","good","easy"].map(r=><button key={r} disabled={m.isPending} className={ui.action} onClick={()=>save("words/"+w.id+"/recall",{rating:r,version:w.version,key:key(w.id+":"+w.version+":"+r)},"Recall recorded.")}>{titleCase(r)}</button>)}</div></fieldset></>}</article>}
 <details className={ui.group}><summary>Add a personal word</summary><form onSubmit={async e=>{e.preventDefault();const form=e.currentTarget;const vals=Object.fromEntries(new FormData(form));try{await m.mutateAsync({action:"personal",body:{...vals,key:key(JSON.stringify(vals))},message:"Word added."});form.reset()}catch{/* Failure displays the request error. */}}}><RequiredFieldsKey/>
 <label><span>Word or expression<FieldMark required={true}/></span><input className={input} name="word" required maxLength={160}/></label>
 <label><span>Meaning<FieldMark required={true}/></span><textarea className={input} name="definition" required maxLength={1000}/></label><button disabled={m.isPending} className={ui.action}>Add word</button></form></details>
 {!!d.words.length&&<details className={ui.group}><summary>Words from recent feedback</summary>{d.words.filter(v=>v.word&&v.definition).map(v=><div className={ui.heading} key={v.revision+v.index}><span>{v.word}</span><button className={ui.action} disabled={m.isPending} onClick={()=>save("import",{origin:"feedback",revision:v.revision,index:v.index},"Word added.")}>Add {v.word}</button></div>)}</details>}
 {!!d.recent_reviews.length&&<details className={ui.group}><summary>Recent recall history</summary><ul>{d.recent_reviews.map((r,i)=><li className={ui.advice} key={i}><strong>{r.term}</strong>{titleCase(r.rating)} · {r.reviewed_on} · Next review: {r.next_due}</li>)}</ul></details>}</div>
 {!!d.corrections.length&&<details className={ui.group}><summary>Grammar from recent feedback</summary>{d.corrections.map(c=><article className={ui.advice} key={c.revision+c.index}><h3>{c.topic||"Sentence revision"}</h3><p>Original: {c.original}</p><p>Correction: {c.corrected}</p><p>{c.explanation}</p>{c.practice&&<p>{c.practice}</p>}{c.practice_id&&<StartPractice id={c.practice_id} label="Practise this topic"/>}</article>)}</details>}
 <details className={ui.group}><summary>Explore the seven skills</summary><ul className={ui.resources}>{["speaking","listening","reading","writing","grammar","vocabulary","pronunciation"].map(k=>{const n=d.by_skill[k],step=d.next_steps[k],observation=d.feedback_skills.find(v=>v.skill===k&&v.assessment!=="Not assessed");return <li className={ui.advice} key={k}><h3>{titleCase(k)}</h3>{!!n&&<p>{n} finished practice {n===1?"activity":"activities"}</p>}{observation&&<p>Teacher observation: {observation.assessment}</p>}{step&&<><strong>{step.title}</strong><p>{step.objective}</p><StartPractice id={step.resource} label="Practise this objective"/></>}<Link className={ui.action} href={root+"/practice?category="+k}>Explore {k} practice</Link></li>})}</ul>
 <p>{d.objective.possible?d.objective.correct+" of "+d.objective.possible+" objective answers correct.":"No objectively scored answers yet."}</p></details>
 {d.milestones.length>0&&<section><h2>Learning milestones</h2><ul>{d.milestones.map(v=><li key={v}>{v}</li>)}</ul></section>}
 <p role="status">{m.isPending?"Saving...":notice}</p>{m.isError&&<Failure error={m.error} retry={()=>void refresh()}/>}
 </section>
}
export default function StudyDevelopment(){
 const q=useData<Data>(path);
 return q.isError?<Failure error={q.error} retry={q.refetch}/>:q.data?<Workspace d={q.data} refresh={q.refetch}/>:<p role="status">Loading daily practice...</p>;
}
