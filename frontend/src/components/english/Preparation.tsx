"use client";
import {FieldMark} from "@/components/shared/FieldMark";

import Link from "next/link";
import {useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {BookOpen,NotebookPen} from "lucide-react";
import {useAuthStore} from "@/stores/auth.store";
import {lessons,readNote,writeNote,type PrepNote} from "@/lib/api/lessons";
import {friendlyError} from "@/lib/api/friendly-error";
import {Shell,Failure,Pager,queryPolicy,textLink} from "./Shell";
import {LessonIdentity,lessonPath} from "./LessonIdentity";
import DeviceCheck from "./DeviceCheck";
import s from "./Preparation.module.css";

export function PrivateNotes({id,editable}:{id:string;editable:boolean}){
  const me=useAuthStore(v=>v.user?.id);
  const q=useQuery({queryKey:["lesson-preparation",me,id],queryFn:()=>readNote(id),...queryPolicy});
  return <section id="private-notes"><h3><NotebookPen size={18} className="inline"/> Private preparation notes</h3>
    {q.isPending?<p role="status">Loading notes...</p>:q.isError?<Failure error={q.error} retry={q.refetch}/>:
    <Editor key={id} id={id} initial={q.data} editable={editable}/>}</section>;
}
function Editor({id,initial,editable}:{id:string;initial:PrepNote;editable:boolean}){
  const [saved,setSaved]=useState(initial),[body,setBody]=useState(initial.body),[busy,setBusy]=useState(false),[msg,setMsg]=useState("");
  return <form className={s.notes} onSubmit={async e=>{e.preventDefault();if(busy||!editable)return;setBusy(true);setMsg("");
    try{const result=await writeNote(id,{body,token:saved.token});setSaved(result);setMsg("Notes saved privately.");}
    catch(err){setMsg(friendlyError(err).message);}finally{setBusy(false);}}}>
    <label><span>Only visible to you<FieldMark required={false}/></span><textarea aria-required={false} rows={8} placeholder={editable?"Write or paste your lesson notes here.":undefined} maxLength={4000} value={body} readOnly={!editable} disabled={busy} onChange={e=>{setBody(e.target.value);setMsg("");}}/></label>
    {editable?<button type="submit" disabled={busy||body===saved.body}>{busy?"Saving notes...":"Save private notes"}</button>:<p>Notes for this lesson are read-only.</p>}
    <p role="status">{msg||(body!==saved.body?"Unsaved changes":"")}</p></form>;
}
const views={scheduled:"Upcoming",in_progress:"In progress",ended:"Ended",cancelled:"Cancelled"} as const;
function Schedule(){
  const me=useAuthStore(v=>v.user?.id),[p,page]=useState(1),[view,setView]=useState<keyof typeof views>("scheduled");
  const sort=view==="ended"||view==="cancelled"?"latest":"earliest";
  const q=useQuery({queryKey:["my-lessons",me,view,sort,p],queryFn:()=>lessons(view,sort,p),...queryPolicy,refetchInterval:30000});
  return <div className={s.layout}><section><h2>Assigned lessons</h2>
    <div role="group" aria-label="Preparation schedule" className={s.filters}>{(Object.keys(views) as (keyof typeof views)[]).map(v=>
      <button key={v} aria-pressed={v===view} onClick={()=>{setView(v);page(1);}}>{views[v]}</button>)}</div>
    {q.isPending?<p role="status">Loading lessons...</p>:q.isError?<Failure error={q.error} retry={q.refetch}/>:<>
    {!q.data.count&&<p>{({scheduled:"No upcoming confirmed lessons. You can still review previous lessons or test your devices.",in_progress:"No lessons are in progress.",ended:"No ended lessons to show.",cancelled:"No cancelled lessons to show."})[view]}</p>}
    {q.data.rows.map((b,i)=><article key={b.id} className={s.row}><div><h3>{b.learner_name||"Assigned learner"}</h3><LessonIdentity b={b}/></div>
      <Link className={s.action} href={lessonPath(true,b.id)+"#private-notes"}><BookOpen size={16}/>{view==="ended"?"Review lesson notes":view==="cancelled"?"View lesson":view==="scheduled"&&p===1&&i===0?"Prepare next lesson":"Prepare lesson"}</Link></article>)}
    <Pager page={p} count={q.data.count} set={page}/></>}
    <Link className={textLink} href="/instructor/language-teaching/lessons">View My Lessons</Link></section>
    <section><h2>Private device rehearsal</h2><DeviceCheck/></section>
    <Link className={textLink} href="/instructor/language-teaching">Back to Teacher Workspace</Link></div>;
}
export default function Preparation(){return <Shell role="instructor" title="Lesson preparation"><Link className={textLink} href="/language-learning/curriculum">Browse teaching resources</Link><Schedule/></Shell>;}
