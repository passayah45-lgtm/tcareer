"use client";
import {useSearchParams} from "next/navigation";
import {useState} from "react";
import Link from "next/link";
import {base,root,usePage,type Result} from "./StudyData";
import {Shell,Failure,Pager,titleCase} from "./Shell";
import ui from "./WorkspaceUI.module.css";

export type WeekKind="days"|"activities"|"reviews";
const titles={days:"Study days",activities:"Finished activities",reviews:"Vocabulary reviews"};
type Row={id?:string;day:string;title?:string;skill?:string;kind?:string;result?:Result;submissions?:number;finished?:number;reviews?:number;word?:string;rating?:string;next?:string;source?:string;curriculum?:string};
function Records({kind,week}:{kind:WeekKind;week:string}){
 const [p,set]=useState(1);
 const params=useSearchParams(),day=params.get("day"),history=params.get("history");
 const q=usePage<Row>(base+"development/week/"+kind+"/?"+new URLSearchParams({week,page:String(p),...(day?{day}:{}),...(history?{history}:{})}));
 return <><nav className={ui.tools}><Link className={ui.action} href={root+"/plan"}>My learning plan</Link>
 {Object.entries(titles).filter(([k])=>k!==kind).map(([k,v])=><Link className={ui.action} key={k} href={root+"/week/"+k+"?week="+week}>{v}</Link>)}</nav>
 {history&&<h2>Attempt history across all weeks</h2>}{day&&<h2>Records for {day}</h2>}<p>Reporting week beginning <time dateTime={week}>{week}</time></p>
 {q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?<p role="status">Loading study records...</p>:!q.data.count?<p>{kind==="days"?"No recorded study days this week.":kind==="activities"?"No activities first completed this week.":"No vocabulary reviews this week."} <Link className={ui.action} href={root+(kind==="reviews"?"/vocabulary":kind==="activities"?"/practice":"/plan")}>{kind==="reviews"?"Open My Vocabulary":kind==="activities"?"Explore practice activities":"Today's practice"}</Link></p>:<>
 <ul>{q.data.rows.map(r=><li key={r.id??r.day} className={ui.advice}><h2>{r.title??r.word??r.day}</h2>
 {kind==="days"?<p>{r.submissions} practice submissions · {r.finished} first completions · {r.reviews} vocabulary reviews</p>:<time dateTime={r.day}>{r.day}</time>}
 {kind==="days"&&<div className={ui.tools}><Link className={ui.action} href={root+"/week/activities?week="+week+"&day="+r.day}>Practice submissions</Link><Link className={ui.action} href={root+"/week/reviews?week="+week+"&day="+r.day}>Vocabulary reviews</Link></div>}
 {kind==="activities"&&<><p>{titleCase(r.skill??"")} · {titleCase(r.kind??"Practice")}{r.result?.possible?" · "+r.result.correct+"/"+r.result.possible+" objective answers correct":""}</p>
 {r.curriculum&&<p>Followed curriculum: {r.curriculum}</p>}{!history&&<Link className={ui.action} href={root+"/week/activities?week="+week+"&history="+r.id}>Attempt history</Link>} <Link className={ui.action} href={root+"/practice/attempt/"+r.id}>Review activity</Link></>}
 {kind==="reviews"&&<p>{r.source} · Self-reported recall: {titleCase(r.rating??"")} · Next review: {r.next}</p>}</li>)}</ul>
 <Pager page={p} set={set} count={q.data.count}/></>}</>
}
export function StudyWeek({kind,week}:{kind:WeekKind;week:string}){return <Shell role="student" title={titles[kind]}><Records key={kind+week} kind={kind} week={week}/></Shell>}
