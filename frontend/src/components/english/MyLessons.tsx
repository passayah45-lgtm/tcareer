"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useEffect,useRef,useState} from "react";
import {useRouter} from "next/navigation";
import {useQuery,useQueryClient} from "@tanstack/react-query";
import {BookOpen,ChevronRight,Compass,GraduationCap} from "lucide-react";
import {useAuthStore} from "@/stores/auth.store";
import {friendlyError} from "@/lib/api/friendly-error";
import {lessons,lesson,changeLesson,type Detail,type Command} from "@/lib/api/lessons";
import {publicAvailability} from "@/lib/api/teacher-calendar";
import {Shell,Failure,Pager,queryPolicy,button,input,textLink,titleCase} from "./Shell";
import s from "./MyLessons.module.css";
import dynamic from "next/dynamic";
import Link from "next/link";
import {EntryNotice,LessonIdentity,lessonPath} from "./LessonIdentity";
import {PrivateNotes} from "./Preparation";
import DeviceCheck from "./DeviceCheck";
import {Attendance} from "./Attendance";
const LiveLesson=dynamic(()=>import("./LiveLesson"),{ssr:false});

const stamp=(date:string,zone:string)=>new Intl.DateTimeFormat("en",{timeZone:zone,dateStyle:"medium",timeStyle:"short"}).format(new Date(date));
const labels:Record<string,string>={confirmed:"Lesson confirmed",proposed:"New time proposed",accepted:"New time agreed",declined:"Proposal declined",cancelled:"Lesson cancelled",expired:"Proposal expired",conflicted:"Proposed time unavailable"};
export default function MyLessons({teacher=false,bookingId,prejoin=false}:{teacher?:boolean;bookingId?:string;prejoin?:boolean}){
  const router=useRouter();
  const listPath=teacher?"/instructor/language-teaching/lessons":"/language-learning/lessons";
  return <Shell title={prejoin?"Trial classroom":"My Lessons"} role={teacher?"instructor":"student"}>{bookingId===undefined?<List teacher={teacher}/>:
    /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(bookingId)?
    <Details key={bookingId} id={bookingId} teacher={teacher} prejoin={prejoin} back={()=>router.push(listPath)}/>:
    <p role="alert">We couldn&apos;t find that lesson.</p>}</Shell>;
}
function List({teacher}:{teacher:boolean}){
  const me=useAuthStore(v=>v.user?.id),[view,setView]=useState("upcoming"),[sort,setSort]=useState("earliest"),[p,setPage]=useState(1);
  const q=useQuery({queryKey:["my-lessons",me,view,sort,p],queryFn:()=>lessons(view,sort,p),...queryPolicy,
    refetchInterval:query=>{
      if(view==="upcoming")return 15000;
      if(view!=="in_progress")return false;
      const deadlines=(query.state.data?.rows??[]).flatMap(b=>b.server_now&&b.classroom_until?
        [Date.parse(b.classroom_until)-Date.parse(b.server_now)]:[]);
      return Math.max(1000,Math.min(15000,...deadlines));
    },refetchOnWindowFocus:true});
  const [tick,setTick]=useState(0);
  useEffect(()=>{
    if(view!=="in_progress"||!q.data?.rows.length)return;
    const timer=setInterval(()=>setTick(Date.now()),1000);
    return ()=>clearInterval(timer);
  },[view,q.data?.rows.length]);
  const elapsed=Math.max(0,tick-q.dataUpdatedAt);
  return <><Link className={textLink} href={teacher?"/instructor/language-teaching/preparation":"/language-learning/lessons/device-check"}>{teacher?"Lesson preparation":"Check my devices"}</Link><div className={s.toolbar}><div role="group" aria-label="Lesson view">{["upcoming","in_progress","past","cancelled","completed"].map(v=>
    <button key={v} aria-pressed={view===v} onClick={()=>{setView(v);setPage(1);}}>{v==="in_progress"?"In progress":titleCase(v)}</button>)}</div>
    <label>Sort by <select value={sort} onChange={e=>{setSort(e.target.value);setPage(1);}}><option value="earliest">Earliest first</option><option value="latest">Latest first</option></select></label></div>
    {q.isPending?<p role="status">Loading lessons…</p>:q.isError?<Failure error={q.error} retry={q.refetch}/>:<>
      {!q.data.rows.length&&<p className={s.empty}>{view==="in_progress"?"No lessons are in progress.":`No ${view} lessons to show.`}</p>}
      {q.data.rows.map(b=>{
        const remaining=b.classroom_until&&b.server_now?Math.max(0,Math.ceil((Date.parse(b.classroom_until)-Date.parse(b.server_now)-elapsed)/1000)):0;
        return <article key={b.id} className={s.row}><div><small>{teacher?"Learner":"Teacher"}</small><h2>{b.participant}</h2>
        <LessonIdentity b={b}/>
        {view==="in_progress"&&b.classroom_open&&b.classroom_until&&<p>{remaining?`Classroom time remaining: ${Math.floor(remaining/60)}:${String(remaining%60).padStart(2,"0")}`:"Classroom access has ended."}</p>}
        {b.pending&&<strong>Time change proposed</strong>}</div><div className={s.actions}>
        {view==="in_progress"&&b.classroom_open&&remaining>0&&<Link href={lessonPath(teacher,b.id)+"/classroom"} className={button}>{b.returning?"Rejoin Classroom":"Join Classroom"}</Link>}
        <Link href={lessonPath(teacher,b.id)} className={s.link}>Lesson details <ChevronRight size={16}/></Link>
        {["confirmed","completed","cancelled"].includes(b.status)&&<Link href={lessonPath(teacher,b.id)+"/materials"} className={s.link}>Saved materials <ChevronRight size={16}/></Link>}</div></article>;})}
      <Pager page={p} count={q.data.count} set={setPage}/></>}</>;
}
function Details({id,teacher,back,prejoin}:{id:string;teacher:boolean;back:()=>void;prejoin:boolean}){
  const me=useAuthStore(v=>v.user?.id);
  const q=useQuery({queryKey:["my-lesson",me,id],queryFn:()=>lesson(id),...queryPolicy,
    refetchInterval:query=>query.state.data?.status==="confirmed"&&query.state.data.entry_state!=="ended"?15000:false});
  return <><button className={textLink} onClick={back}>Back to My Lessons</button>{q.isPending?<p role="status">Loading lesson…</p>:
    !q.data||(q.isError&&!friendlyError(q.error).retryable)?<Failure error={q.error} retry={q.refetch}/>:prejoin?<section className={s.detail}><LessonIdentity b={q.data}/>
      {q.data.status==="confirmed"&&q.data.classroom_open!==undefined&&<LiveLesson key={q.data.start} booking={q.data} teacher={teacher}/>}
      {q.data.status!=="confirmed"||q.data.classroom_open===undefined?<><EntryNotice b={q.data} teacher={teacher}/><DeviceCheck/></>:null}</section>:<Panel b={q.data} teacher={teacher}/>}</>;
}
function Panel({b,teacher}:{b:Detail;teacher:boolean}){
  const qc=useQueryClient(),[dialog,setDialog]=useState<""|"cancel"|"propose">(""),[busy,setBusy]=useState(false),[notice,note]=useState("");
  const [reason,setReason]=useState(""),[urgent,setUrgent]=useState(false),[start,setStart]=useState("");
  const ref=useRef<HTMLDialogElement>(null),inFlight=useRef(false),attempt=useRef({body:"",key:""});
  const active=b.proposal,z=b.timezone,c=!teacher&&b.continuation;
  const materials=lessonPath(teacher,b.id)+"/materials";
  function show(mode:"cancel"|"propose"){setReason("");setStart("");setUrgent(false);note("");setDialog(mode);}
  useEffect(()=>{if(dialog&&!ref.current?.open)ref.current?.showModal();},[dialog]);
  function close(){ref.current?.close();setDialog("");}
  async function act(data:Command){
    if(inFlight.current)return;
    inFlight.current=true;setBusy(true);note("");
    const body=JSON.stringify([b.edit_token,data]);
    if(attempt.current.body!==body)attempt.current={body,key:crypto.randomUUID()};
    try{
      await changeLesson(b.id,b.edit_token,attempt.current.key,data);
      close();note({cancel:"Your lesson is cancelled.",propose:"Your proposal has been sent.",accept:"The new lesson time is confirmed.",decline:"Proposal declined. The original time is unchanged."}[data.action]);
    }catch(err){close();note(friendlyError(err).message);}
    finally{
      await qc.invalidateQueries({queryKey:["my-lesson"]});
      await qc.invalidateQueries({queryKey:["my-lessons"]});
      await qc.invalidateQueries({queryKey:["public-trial-week"]});
      inFlight.current=false;setBusy(false);
    }
  }
  const cancelled=b.status==="cancelled"?b.activity.find(e=>e.kind==="cancelled"):undefined;
  const self=teacher?"Teacher":"Learner";
  let summary=b.status==="confirmed"?"Your trial lesson is confirmed.":titleCase(b.status);
  if(b.status==="cancelled"){
    summary=cancelled?.by===self?"You cancelled this trial lesson.":
      cancelled?.actor_name?`${cancelled.actor_name} cancelled your trial lesson.`:
      cancelled?.by==="Teacher"?"Your teacher cancelled your trial lesson.":
      cancelled?.by==="Learner"?"Your learner cancelled the trial lesson.":"This trial lesson was cancelled.";
  }
  return <section className={s.detail}><h2>{b.participant_name?`${teacher?"Learner":"Teacher"}: ${b.participant_name}`:"Trial lesson details"}</h2><p>{summary}</p>
    <dl><dt>Lesson</dt><dd>{stamp(b.start,z)} to {stamp(b.end,z)}</dd><dt>Timezone</dt><dd>{z}</dd><dt>Duration</dt><dd>{b.minutes} minutes</dd>
    {b.original_start!==b.start&&<><dt>Originally confirmed</dt><dd>{stamp(b.original_start,z)}</dd></>}</dl>
    {["confirmed","completed","cancelled"].includes(b.status)&&<p><Link href={lessonPath(teacher,b.id)+"/materials"} className={textLink}>
      {teacher?"View saved materials":"Lesson materials"}</Link></p>}
    <p>Teacher: {b.teacher_name||"Name unavailable"} · Learner: {b.learner_name||"Name unavailable"}</p>
    {c&&<section aria-labelledby="post-trial-title" className="my-5 space-y-3 border-y border-border py-4">
      <h3 id="post-trial-title">After your {c.language} trial</h3>
      <div className={s.actions}>
        {c.profile?<Link className={button} href={c.profile}><GraduationCap size={17} aria-hidden/> Continue learning with this teacher</Link>:
          <><p>Your teacher’s profile is no longer available for this language.</p>
          {c.directory&&<Link className={s.link} href={c.directory}>Find another {c.language} teacher</Link>}</>}
        <Link className={s.link} href={materials+"#automatic-lesson-report"}><BookOpen size={16} aria-hidden/>Lesson report</Link>
        {c.feedback&&<Link className={s.link} href={materials+"#feedback"}>Published feedback</Link>}
        {c.homework&&<Link className={s.link} href={materials+"#homework"}>Assigned homework</Link>}
        {c.code==="en"?<Link className={s.link} href="/language-learning/plan"><Compass size={16} aria-hidden/>Recommended learning activities</Link>:
          c.directory&&<Link className={s.link} href={"/language-learning/languages/"+c.code}>Explore {c.language} learning</Link>}
      </div>
      {c.profile&&<p className="text-sm text-muted-foreground">View the teacher’s profile. Regular lessons, packages and subscriptions are not available to purchase.</p>}
      {c.profile&&c.demo_packages&&process.env.NEXT_PUBLIC_L10_DEMO==="1"&&<Link className={s.link} href={"/language-learning/packages?offer="+encodeURIComponent(c.profile.split("/").at(-1)??"")}>View demonstration package options</Link>}
    </section>}
    {b.classroom_open?<Link className={button} href={lessonPath(teacher,b.id)+"/classroom"}>{b.entry_state==="wrap_up"?"Rejoin wrap-up":"Join Classroom"}</Link>:<EntryNotice b={b} teacher={teacher}/>}
    {!b.classroom_open&&<Link className={textLink} href={lessonPath(teacher,b.id)+"/classroom"}>Check devices before class</Link>}
    <Attendance id={b.id} zone={z}/>
    {!c&&<><Link className={textLink} href={lessonPath(teacher,b.id)+"/materials#homework"}>{teacher?"Assign or review homework":"Homework"}</Link>
    <Link className={textLink} href={lessonPath(teacher,b.id)+"/materials#feedback"}>{teacher?"Lesson report":"View teacher feedback"}</Link></>}
    <Link className={textLink} href={lessonPath(teacher,b.id)+"/materials#lesson-insights"}>See lesson insights</Link>
    {teacher&&<PrivateNotes id={b.id} editable={b.status==="confirmed"}/>}
    {active&&<section className={s.pending}><h3>Proposed time</h3><p>{stamp(active.start,z)} to {stamp(active.end,z)} · {z}</p>
      <p>{active.reason}</p><p>Respond by {stamp(active.expires,z)}. Your current time remains confirmed.</p>
      {active.can_decide?<div className={s.actions}><button disabled={busy} className={button} onClick={()=>act({action:"accept",proposal:active.id})}>Accept new time</button>
        <button disabled={busy} onClick={()=>act({action:"decline",proposal:active.id})}>Decline proposal</button></div>:<p>Waiting for the other participant.</p>}</section>}
    <div className={s.actions}>{b.can_propose&&<button disabled={busy} className={button} onClick={()=>show("propose")}>Propose a new time</button>}
      {b.can_cancel&&<button disabled={busy} onClick={()=>show("cancel")}>Cancel lesson</button>}</div>
    <p role="status">{busy?"Updating your lesson…":notice}</p>
    <h3>Lesson activity</h3><ol>{b.activity.map((e,i)=><li key={i}><strong>{labels[e.kind]||"Lesson update"}</strong> · {stamp(e.at,z)}<p>{e.actor_name || (e.by===self?"You":e.by==="Unknown"?"Participant unavailable":e.by)} · {stamp(e.previous,z)}{e.proposed?" → "+stamp(e.proposed,z):""}</p></li>)}</ol>
    {dialog&&<dialog className={s.modal} ref={ref} aria-labelledby="lesson-dialog-title" onCancel={e=>{if(busy)e.preventDefault();}} onClose={()=>setDialog("")}>
      <form onSubmit={e=>{e.preventDefault();void act(dialog==="cancel"?{action:"cancel",reason,urgent}:{action:"propose",reason,start});}}>
        <h2 id="lesson-dialog-title">{dialog==="cancel"?"Cancel this lesson?":"Propose a new time"}</h2><RequiredFieldsKey/>
        <p>{stamp(b.start,z)} · {z}</p>
        {dialog==="propose"?<SlotPicker b={b} start={start} select={setStart}/>:<p>The other participant will be notified. This cannot be undone.</p>}
        <label><span>{dialog==="cancel"?"Private cancellation reason":"Reason shared with the other participant"}<FieldMark required={teacher||dialog==="propose"}/></span><textarea className={input} required={teacher||dialog==="propose"} maxLength={500} value={reason} onChange={e=>setReason(e.target.value)}/></label>
        {dialog==="cancel"&&b.urgent_required&&<label><input required type="checkbox" checked={urgent} onChange={e=>setUrgent(e.target.checked)}/><span>This is an urgent cancellation inside the notice period.<FieldMark required={true}/></span></label>}
        <div className={s.actions}><button type="button" disabled={busy} onClick={close}>{dialog==="cancel"?"Keep lesson":"Back"}</button><button className={button} disabled={busy||(dialog==="propose"&&!start)}>
          {dialog==="cancel"?"Confirm cancellation":"Send proposal"}</button></div></form></dialog>}
  </section>;
}
function SlotPicker({b,start,select}:{b:Detail;start:string;select:(s:string)=>void}){
  const [week,setWeek]=useState(0);
  const q=useQuery({queryKey:["public-trial-week",b.offer,week,b.timezone],queryFn:({signal})=>publicAvailability(b.offer,week,b.timezone,signal),...queryPolicy});
  return <><div><label htmlFor="proposal-week">Week</label><select id="proposal-week" className={input} value={week} onChange={e=>{select("");setWeek(Number(e.target.value));}}>{[0,1,2,3,4].map(n=><option key={n} value={n}>{n===0?"Next seven days":"Week "+(n+1)}</option>)}</select></div>
    {q.isPending?<p role="status">Loading times…</p>:q.isError?<Failure error={q.error} retry={q.refetch}/>:q.data.days.some(d=>d.slots.length)?
      <div><RequiredFieldsKey/><label htmlFor="proposal-time"><span>Available time<FieldMark required={true}/></span></label><select id="proposal-time" className={input} required value={start} onChange={e=>select(e.target.value)}><option value="">Choose a time</option>
        {q.data.days.flatMap(d=>d.slots.map(t=><option key={t.start} value={t.start}>{stamp(t.start,b.timezone)}</option>))}</select></div>:<p>No available times this week.</p>}</>;
}
