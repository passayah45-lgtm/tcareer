"use client";
import {useState} from "react";
import Link from "next/link";
import {base,root,usePage} from "./StudyData";
import {Shell,Pager,Failure,input,titleCase} from "./Shell";
import ui from "./WorkspaceUI.module.css";

type Row={id:string;word?:string;definition?:string;example?:string;term?:string;rating?:string;reviewed?:string;source:string;due:string};
function Collection(){
 const [view,select]=useState("all"),[p,set]=useState(1);
 const q=usePage<Row>(base+"development/words/?"+new URLSearchParams({view,page:String(p)}));
 return <div className={ui.plan}><div className={ui.heading}><label>Vocabulary view<select className={input} value={view} onChange={e=>{select(e.target.value);set(1)}}>
 {Object.entries({all:"All words",new:"New words",due:"Due for review",difficult:"Marked again or difficult",history:"Recall history"}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
 <Link className={ui.action} href={root+"/plan#vocabulary"}>Vocabulary revision</Link></div>
 {q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?<p role="status">Loading vocabulary...</p>:<>{q.data.count?<ul>{q.data.rows.map(v=><li className={ui.advice} key={v.id}><h2>{v.word??v.term}</h2><small>{v.source}</small>
 {v.definition&&<p>{v.definition}</p>}{v.example&&<p>{v.example}</p>}{v.rating&&<p>Self-reported recall: {titleCase(v.rating)} · {v.reviewed}</p>}<p>Next review: <time dateTime={v.due}>{v.due}</time></p></li>)}</ul>:<p>No entries in this view.</p>}<Pager page={p} set={set} count={q.data.count}/></>}</div>
}
export default function StudyWords(){return <Shell role="student" title="My vocabulary"><Collection/></Shell>}
