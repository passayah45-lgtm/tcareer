"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useEffect,useRef,useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {Activity,BookOpen,Clock,FolderOpen,Users,MessageSquare} from "lucide-react";
import Link from "next/link";
import {lessonPath} from "./LessonIdentity";
import {lesson} from "@/lib/api/lessons";
import api from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import {useAuthStore} from "@/stores/auth.store";
import {Failure,button,input,queryPolicy} from "./Shell";
import styles from "./Attendance.module.css";

const outcomes={attended:"Attended",partial:"Partially attended",absent:"Learner did not join",technical:"Unable to complete due to technical difficulties",
  teacher_absent:"Teacher did not join",not_held:"Lesson not held",early_finish:"Agreed early finish",review:"Review required",unknown:"Unable to determine"};
const states={joined:"Joined",rejoined:"Reconnected",left:"Left classroom",interrupted:"Connection interrupted",
  closed:"Classroom closed",unconfirmed:"Connection unconfirmed",not_verified:"No verified admission"};
type Person={state:keyof typeof states;first_joined:string|null;last_departure:string|null;connected_seconds:number|null;
  interruptions:number;reconnections:number;incomplete:boolean};
type RecordView={local_qa:boolean;minutes:number;extra_minutes:number;closing_time:string|null;learner:Person;teacher?:Person;
  insights:{title:string;start:string;timezone:string;observed_close:string|null;state:string;cancelled:boolean;automatic:keyof typeof outcomes|null;final:keyof typeof outcomes|null;
    teacher_connection:Person;together_seconds:number|null;original_seconds:number|null;extra_seconds:number|null;threshold:number;
    resources:Record<string,number|null>};
  together_seconds?:number|null;outcome:keyof typeof outcomes|null;confirmed_at:string|null;previous?:string|null;explanation?:string;can_confirm?:boolean;correction_state?:"used"|"review_required"|"available";corrected_at?:string|null;
  participation:{started:number;ended:number;completed:number;responses:number;objective_answered:number;correct:number;incorrect:number;
    released_results:number;grammar:number;reading_responses:number;speaking:number;released_feedback:number;
    text_messages:number;files:number;voice:number;video:number;work:{title:string;kind:string;score:{correct:number;possible:number}|null;feedback:string|null}[]}};

function elapsed(seconds:number|null|undefined){
  return seconds==null?"Not established":Math.floor(seconds/60)+" min "+seconds%60+" sec";
}
function when(date:string|null,zone:string){
  return date?new Intl.DateTimeFormat("en",{timeZone:zone,dateStyle:"medium",timeStyle:"medium"}).format(new Date(date)):"Not verified";
}
function Metrics({items,links}:{items:[string,string|number][];links?:Record<string,string>}){
  return <dl className={styles.metrics}>{items.map(([label,value])=><div key={label}><dt>{links?.[label]?<Link href={links[label]}>{label}</Link>:label}</dt><dd>{value}</dd></div>)}</dl>;
}
function Connection({person,label,zone}:{person:Person;label:string;zone:string}){
  return <section aria-label={label}><h4>{label}</h4><p>{states[person.state]}{person.incomplete?" · Incomplete connection evidence":""}</p>
    <dl><dt>First verified join</dt><dd>{when(person.first_joined,zone)}</dd><dt>Time connected</dt><dd>{elapsed(person.connected_seconds)}</dd>
      <dt>Last verified departure</dt><dd>{when(person.last_departure,zone)}</dd><dt>Interruptions / reconnections</dt><dd>{person.interruptions} / {person.reconnections}</dd></dl></section>;
}
export function Attendance({id,zone:providedZone,insights=false}:{id:string;zone?:string;insights?:boolean}){
  const [open,expand]=useState(false),me=useAuthStore(v=>v.user?.id);
  useEffect(()=>{
    if(!insights)return;
    function follow(){if(location.hash==="#lesson-insights")expand(true);}
    follow();window.addEventListener("hashchange",follow);return ()=>window.removeEventListener("hashchange",follow);
  },[insights]);
  const path="/english/lessons/"+id+"/attendance/";
  const q=useQuery({queryKey:["attendance",me,id],queryFn:async({signal})=>(await api.get(path,{signal})).data.data as RecordView,
    ...queryPolicy,enabled:open&&!!me,refetchOnWindowFocus:true,
    refetchInterval:q=>open&&q.state.data?.insights.state==="pending"?60000:false});
  const [choice,choose]=useState<keyof typeof outcomes|"">(""),[note,setNote]=useState(""),[editing,edit]=useState(false);
  const [base,setBase]=useState<string|null>(null),[busy,working]=useState(false),[message,tell]=useState("");
  const attempt=useRef({body:"",key:""}),locked=useRef(false);
  const d=q.data,p=d?.participation,i=d?.insights,zone=providedZone||i?.timezone||"UTC";
  const detail=useQuery({queryKey:["my-lesson",me,id],queryFn:()=>lesson(id),...queryPolicy,enabled:open&&!!me,staleTime:15000});
  const coverage=i?.original_seconds!=null&&d&&d.minutes>0?100*i.original_seconds/(60*d.minutes):null;
  const assessed=p?p.correct+p.incorrect:0;
  const archive=insights?"":lessonPath(!!d?.teacher,id)+"/materials";
  const changing=!!(choice&&d&&i?.automatic&&choice!==i.automatic);
  async function confirm(){
    if(!choice||locked.current)return;
    locked.current=true;working(true);tell("");
    const body=JSON.stringify([base,choice,note]);
    if(attempt.current.body!==body)attempt.current={body,key:crypto.randomUUID()};
    try{
      await api.post(path,{previous:base,client_id:attempt.current.key,outcome:choice,explanation:note});
      edit(false);tell("Attendance confirmed.");await q.refetch();
    }catch(e){tell(friendlyError(e).message);await q.refetch();}
    finally{working(false);locked.current=false;}
  }
  return <details id={insights?"lesson-insights":undefined} open={open} className={styles.record} onToggle={e=>expand(e.currentTarget.open)}><summary>{insights?"Lesson Insights":"Attendance and participation"}</summary>
    {open&&(q.isError?<Failure error={q.error} retry={q.refetch}/>:!d||!p?<p role="status">Loading lesson record...</p>:<>
      <h3><Clock size={19}/>Lesson attendance</h3>{d.local_qa&&<small>Local QA lesson</small>}
      {i&&<><header className={styles.overview}><div><h4>{i.title}</h4><time dateTime={i.start}>{when(i.start,zone)} · {zone}</time></div>
        <div>Booking: {detail.data?.status.replaceAll("_"," ")??"Not available"} · Classroom: {i.observed_close?"Ended":detail.data?.entry_state.replaceAll("_"," ")??"Not available"}</div></header>
        <Metrics items={[["Scheduled duration",d.minutes+" min"],["Time together",elapsed(i.together_seconds)],["Approved extra time",d.extra_minutes+" min"],["Total authorized duration",(d.minutes+d.extra_minutes)+" min"]]}/>
        <div className={styles.coverage}><div><strong>Attendance coverage</strong><span>{coverage===null?"Not established":coverage.toFixed(1)+"%"} · {i.threshold}% required</span></div>
          {coverage!==null&&<progress value={coverage} max={100} aria-label="Attendance coverage" aria-valuetext={coverage.toFixed(1)+" percent"}/>}
          <small>Based on time together during the scheduled lesson, not camera use, messages or exercise scores.</small></div>
        <Metrics items={[["Time together during extra time",elapsed(i.extra_seconds)],["Classroom closing time",when(d.closing_time,zone)],["Verified classroom closure",when(i.observed_close,zone)]]}/>
        <h4>Automatic attendance</h4><p>{i.automatic?outcomes[i.automatic]:"Available after the classroom closes."}</p></>}
      <h4>Attendance outcome</h4><p className={styles.outcome}>{d.outcome?outcomes[d.outcome]:i?.automatic?outcomes[i.automatic]:"Not yet finalized"}{d.confirmed_at?" · "+when(d.confirmed_at,zone):""}</p>
      {d.outcome&&<p>{d.outcome===i?.automatic?"Confirmed by the teacher.":"Updated after teacher review."}</p>}
      {d.correction_state==="used"&&<p>Teacher correction used{d.corrected_at?" · "+when(d.corrected_at,zone):""}. Further changes require authorized review.</p>}
      {d.correction_state==="review_required"&&<p>Earlier attendance records need an authorized review before further changes.</p>}
      <h3><Users size={19}/>Connections</h3>
      <div className={styles.people}>{i&&<Connection person={i.teacher_connection} label="Teacher connection" zone={zone}/>}
      <Connection person={d.learner} label={d.teacher?"Learner connection":"Your connection"} zone={zone}/></div>

      {d.can_confirm&&!editing&&<button className={button} onClick={()=>{choose(d.outcome??i?.automatic??"");setNote("");setBase(d.previous??null);edit(true);tell("");}}>
        {d.outcome?"Correct attendance":"Review attendance"}</button>}
      {editing&&d.can_confirm&&<form onSubmit={e=>{e.preventDefault();void confirm();}}><RequiredFieldsKey/><fieldset disabled={busy}>
        <legend>Teacher review</legend><label><span>Attendance outcome<FieldMark required={true}/></span><select className={input} required value={choice} onChange={e=>choose(e.target.value as typeof choice)}>
          <option value="">Choose an outcome</option>{Object.entries(outcomes).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
        <label><span>Private explanation<FieldMark required={changing}/></span><textarea className={input} required={changing} minLength={changing?8:undefined} value={note} maxLength={600} onChange={e=>setNote(e.target.value)}/></label>
        {changing&&<label key={choice} className="my-3 block"><input type="checkbox" required/><span>I confirm the change from {outcomes[i!.automatic!]} to {outcomes[choice as keyof typeof outcomes]}. This uses my one attendance correction.<FieldMark required={true}/></span></label>}
        <button className={button} type="submit" disabled={!choice}>{busy?"Saving...":"Confirm attendance"}</button>
        <button type="button" onClick={()=>edit(false)}>Cancel review</button></fieldset></form>}
      <p role="status">{message}</p><h3><BookOpen size={19}/>Lesson participation</h3>
      <Metrics links={p.started?{"Activities completed by learner":archive+"#lesson-activities"}:undefined} items={[["Activities started / ended",p.started+" / "+p.ended],["Activities completed by learner",p.completed],["Responses submitted",p.responses],
        ["Objective questions answered",p.objective_answered],[d.teacher?"Correct / incorrect answers":"Released correct / incorrect answers",p.correct+" / "+p.incorrect],
        ["Objective score",assessed?p.correct+" / "+assessed:"Not assessed"],["Objective accuracy",assessed?Math.round(100*p.correct/assessed)+"%":"Not assessed"],
        ["Grammar submissions",p.grammar],["Reading responses",p.reading_responses],["Speaking submissions",p.speaking],["Released results / feedback",p.released_results+" / "+p.released_feedback]]}/>
      <ul>{p.work.map((w,i)=><li key={i}><strong>{w.title}</strong>{w.score&&" · "+w.score.correct+" / "+w.score.possible}{w.feedback&&<p>{w.feedback}</p>}</li>)}</ul>
      {i&&<><h3><FolderOpen size={19}/>Teaching resources</h3>
        <Metrics links={{"Teaching pages":archive+"#teaching-pages",...(i.resources.documents?{"Shared documents":archive+"#shared-resources"}:{})}} items={[["Teaching pages",i.resources.pages??"Not available"],["Pages with drawings",i.resources.drawings??"Not available"],["Pages with notes",i.resources.notes??"Not available"],
          ["Shared documents",i.resources.documents??"Not available"],["Shared images",i.resources.images??"Not available"],["Shared videos",p.video]]}/>
        <h3><Activity size={19}/>Classroom interactions</h3>
        <Metrics items={[["Hands raised",i.resources.raise??"Not available"],["Hands acknowledged",i.resources.acknowledge??"Not available"],["Educational reactions",i.resources.reactions??"Not available"],["Screen-sharing sessions",i.resources.screen_segments??"Not available"],["Time sharing a screen",elapsed(i.resources.screen_seconds)]]}/>
        {!!i.resources.unknown_pages&&<p>Content counts exclude {i.resources.unknown_pages} older saved page(s) without content labels.</p>}
        <p>Quiz submissions: {p.work.filter(w=>w.kind==="quiz").length}. Individual vocabulary card views and speaking time are not measured.</p></>}
      <h3><MessageSquare size={19}/>Shared communication</h3><Metrics links={p.text_messages?{"Text messages":archive+"#lesson-conversation"}:undefined} items={[["Text messages",p.text_messages],["Attachments",p.files],["Voice messages",p.voice],["Videos",p.video]]}/>
    </>)}</details>;
}
