"use client";
import {FieldMark} from "@/components/shared/FieldMark";

import {LastCheckpoint} from "./StudyPlan";
import CommissionPreview from "./CommissionPreview";

import {BookOpen,CalendarDays,ClipboardList,History as HistoryIcon,Bell,CalendarClock,ChartNoAxesColumn,ChevronRight,ContactRound,GraduationCap,LayoutDashboard,ListChecks,MessageSquare,NotebookPen,Star,Target,Users,Waypoints,type LucideIcon} from "lucide-react";
import Link from "next/link";
import {useEffect,useState,type FormEvent} from "react";
import {useQuery} from "@tanstack/react-query";
import api from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import type {Lesson} from "@/lib/api/lessons";
import {LessonIdentity,lessonPath} from "./LessonIdentity";
import {Shell,Failure,Pager,titleCase,queryPolicy,button,money} from "./Shell";
import {DemoCheckout} from "./DemoCheckout";
import {useDisplayCurrency,EquivalentPrice} from "./DisplayCurrency";
import type {Teacher} from "@/lib/api/english.api";
import s from "./LearningHub.module.css";

const views={overview:"Overview",lessons:"Lesson history",feedback:"Published feedback",skills:"Skill assessments",words:"Vocabulary",corrections:"Grammar corrections",homework:"Homework",people:"Learning partners"};
type View=keyof typeof views;
type Counts={historical:number;upcoming:number;attended:number;verified_seconds:number|null;together_seconds:number|null;extra_minutes:number;activities:{"definition__kind":string;count:number}[];scores:{possible:number|null;correct:number|null;incorrect:number|null};homework:{assigned:number;submitted:number;reviewed:number;revision:number};reports:number;words:number|null;corrections:number|null};
type Row={booking:string;viewed?:boolean;private_draft?:boolean;assignment?:string;feedback_booking?:string;review_booking?:string;name?:string;date?:string;zone?:string;minutes?:number;status?:string;topic?:string;automatic?:string;assessment?:string;activities?:number;feedback?:boolean;homework?:string;title?:string;due?:string;entries?:string|Record<string,string>[];lessons?:number;following?:string};
type Dashboard={totals:{upcoming:number;homework:number;reports:number};qa_available:boolean;clock:string;current:boolean;lesson:(Lesson&{thread?:string;listing:{price:string;currency:string;equivalent?:Teacher["equivalent"]}})|null;upcoming:Row[];messaging:boolean;summaries:{homework:Record<string,number>;feedback:Record<string,number>}};
type History={qa_available:boolean;demo:boolean;rows:Row[];count:number}&Counts;
const root=(teacher:boolean)=>teacher?"/instructor/language-teaching":"/language-learning";
const stamp=(date:string,zone:string)=>new Intl.DateTimeFormat("en",{timeZone:zone,dateStyle:"medium",timeStyle:"short"}).format(new Date(date))+" · "+zone;
const dur=(n:number|null)=>n===null?"Not available":Math.floor(n/60)+"m "+(n%60)+"s";
const href=(t:boolean,v:View,d:boolean)=>root(t)+"/progress?view="+v+(d?"&demo=1":"");
const viewName=(v:View,t:boolean)=>v==="people"?(t?"My learners":"My teachers"):views[v];

function Countdown({lesson,clock,received,refresh}:{lesson:Lesson;clock:string;received:number;refresh:()=>void}){
  const [time,setTime]=useState(received);
  useEffect(()=>{const t=setInterval(()=>setTime(Date.now()),1000);return()=>clearInterval(t);},[]);
  const now=Date.parse(clock)+Math.max(0,time-received),left=Math.ceil((Date.parse(lesson.start)-now)/1000);
  useEffect(()=>{
    if(lesson.local_review)return;
    const start=Date.parse(lesson.start),end=Date.parse(lesson.classroom_until||lesson.end);
    const boundary=[start-600000,start,end].find(v=>v>Date.parse(clock));
    if(!boundary)return;
    const id=setTimeout(refresh,Math.min(2147483000,Math.max(1000,boundary-Date.parse(clock)-(Date.now()-received)+1000)));
    return()=>clearTimeout(id);
  },[lesson,clock,received,refresh]);
  if(lesson.local_review||left<=0)return null;
  return <p>Starts in {left>=86400?Math.floor(left/86400)+"d ":""}{Math.floor(left%86400/3600)}h {Math.floor(left%3600/60)}m {left%60}s</p>;
}

type WorkAction=[string,string,LucideIcon];
function WorkLinks({items,label}:{items:WorkAction[];label:string}){return <nav className={s.workLinks} aria-label={label}>{items.map(([url,name,Icon])=><Link key={url} href={url}><Icon aria-hidden size={17}/>{name}<ChevronRight aria-hidden size={14}/></Link>)}</nav>}
const homeworkLabels={new:"New",in_progress:"In Progress",history:"History",drafts:"Drafts",with_learner:"With learner",awaiting_review:"Awaiting review",reviewed:"Reviewed"};
const feedbackLabels={new:"New",previous:"Previous",drafts:"Drafts",published:"Published"};
function SummaryCard({title,to,counts,labels,Icon,note}:{title:string;to:string;counts:Record<string,number>;labels:Record<string,string>;Icon:LucideIcon;note?:string}){
  return <Link href={to} className={s.summaryCard}><div><Icon size={20} aria-hidden/><h2>{title}</h2><ChevronRight size={17} aria-hidden/></div>
    <dl>{Object.entries(labels).filter(([key])=>Object.hasOwn(counts,key)).map(([key,label])=><div key={key}><dt>{label}</dt><dd>{counts[key]}</dd></div>)}</dl>
    {note&&<small>{note}</small>}</Link>;
}
function RecentLessons({teacher,demo}:{teacher:boolean;demo:boolean}){
  const me=useAuthStore(v=>v.user?.id);
  const q=useQuery({queryKey:["recent-english-records",me,demo],queryFn:async({signal})=>(await api.get("/english/progress/",{params:{view:"lessons",demo:demo?1:0},signal})).data.data as History,...queryPolicy});
  const recent=q.data?.rows.slice(0,3);
  return <section className={s.band}><div className={s.bandHead}><h2>{teacher?"Recent teaching activity":"Recent learning activity"}</h2><Link className={s.jump} href={href(teacher,"lessons",demo)}>Lesson history <ChevronRight aria-hidden size={16}/></Link></div>
    {q.isError?<Failure error={q.error} retry={q.refetch}/>:!recent?<p role="status">Loading lesson history...</p>:recent.length?
      <ul className={s.activityList}>{recent.map(r=><li key={r.booking}><Link href={lessonPath(teacher,r.booking)+"/materials"}>
        <BookOpen aria-hidden size={18}/><span><strong>{r.topic||"English trial lesson"}</strong><small>{teacher?"Learner":"Teacher"}: {r.name||"Name unavailable"}{r.minutes?" · "+r.minutes+" min":""}</small></span>
        <time dateTime={r.date}>{stamp(r.date!,r.zone||"UTC")}</time><small>{r.status==="confirmed"?"Lesson ended":titleCase(r.status||"")}</small><ChevronRight size={16} aria-hidden/></Link></li>)}</ul>:<p className={s.hint}>No lessons in your history yet.</p>}
  </section>;
}
function DashboardView({teacher:t}:{teacher:boolean}){
  const me=useAuthStore(v=>v.user?.id);
  const display=useDisplayCurrency();
  const q=useQuery({queryKey:["english-dashboard",me,display.value],queryFn:async()=>(await api.get("/english/dashboard/",{params:{summary_only:1,display_currency:display.value||undefined}})).data.data as Dashboard,refetchInterval:60000,...queryPolicy});
  if(q.isPending)return <p role="status">Loading your lessons...</p>;
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  const d=q.data,b=d.lesson,r=root(t),demo=d.qa_available;
  const rest=d.upcoming.filter(a=>a.booking!==b?.id);
  const tools:WorkAction[]=t?[
    ["/language-learning/curriculum","Curriculum library",BookOpen],
    [r+"/availability","Manage availability",CalendarClock],...(b?[]:[[r+"/preparation","Lesson preparation",NotebookPen] as WorkAction]),
    [r,"Teaching offer",ContactRound],[href(t,"people",demo),"My learners",Users],[r+"/reviews","My teacher reviews",Star]
  ]:[
    [r+"/plan","Learning plan",Waypoints],[r+"/practice","Independent practice",NotebookPen],
    [r+"/courses","English learning courses",GraduationCap],["/courses","All course subjects",BookOpen],
    [r,"Learning goals",Target],[r+"/reviews","Review your teacher",Star],...(b?[[r+"/teachers","Find an English teacher",Users] as WorkAction]:[])
  ];
  const records:WorkAction[]=[
    [href(t,"overview",demo),"Learning progress",LayoutDashboard],[href(t,"skills",demo),"Skill assessments",ChartNoAxesColumn],
    [href(t,"words",demo),t?"Review vocabulary":"Vocabulary revision",BookOpen],[href(t,"corrections",demo),"Grammar corrections",NotebookPen],
    ...(!t?[[href(false,"people",demo),"My teachers",Users],[r+"/practice/history","Practice history",HistoryIcon],
      [r+"/placement/history","Assessment results",ListChecks]] as WorkAction[]:[])
  ];
  return <div className={s.shell}>
    {demo&&<p className={s.demo}>Local QA workspace · simulated lesson records</p>}
    <nav className={s.summaryGrid} aria-label="Homework and feedback">
      <SummaryCard title={t?"Homework review":"My Homework"} to={href(t,"homework",demo)} counts={d.summaries.homework} labels={homeworkLabels} Icon={ClipboardList}/>
      <SummaryCard title="Lesson Feedback" to={href(t,"feedback",demo)} counts={d.summaries.feedback} labels={feedbackLabels} Icon={MessageSquare} note={t?undefined:"New feedback is feedback you haven't opened yet."}/>
    </nav>
    <section className={s.schedule} aria-labelledby="schedule-title">
      <div className={s.bandHead}><div className={s.scheduleText}><h2 id="schedule-title"><CalendarDays aria-hidden size={20}/>{d.current?"Current lesson":"Upcoming lessons"}</h2>{!b&&<p className={s.hint}>No upcoming lessons.</p>}</div>
        <div className={s.scheduleActions}>{!b&&!t&&<Link className={s.jump} href={r+"/teachers"}>Find an English teacher <ChevronRight aria-hidden size={16}/></Link>}<Link className={s.jump} href={r+"/lessons"}>My Lessons <ChevronRight aria-hidden size={16}/></Link></div></div>
      {b&&<><div className={s.next}><header><span className={s.avatar} aria-hidden>{b.participant.split(" ").slice(0,2).map(x=>x[0]).join("")}</span><h3>English trial with {b.participant}</h3></header>
        <div className={s.lessonFacts}><LessonIdentity b={b}/><div className={s.terms}><p>Agreed price: {money(b.listing.price,b.listing.currency)}{b.listing.currency==="USD"&&" USD"}</p><EquivalentPrice offer={b.listing}/><Countdown lesson={b} clock={d.clock} received={q.dataUpdatedAt} refresh={q.refetch}/></div></div>
        <div className={s.links}>{(b.classroom_open||b.entry_state==="open")&&<Link className={button} href={lessonPath(t,b.id)+"/classroom"}>{b.returning?"Rejoin classroom":"Enter classroom"}</Link>}
        <Link href={lessonPath(t,b.id)}>Lesson details</Link><Link href={t?r+"/preparation":r+"/lessons/device-check"}>{t?"Prepare lesson":"Check devices"}</Link>
        {b.thread&&<Link href={"/language-learning/messages/"+b.thread}>Message {t?"learner":"teacher"}</Link>}</div></div>
        {!!rest.length&&<ul className={s.upcomingList}>{rest.map(a=><li key={a.booking}><Link href={lessonPath(t,a.booking)}><strong>{a.name||"Lesson details"}</strong><span>{stamp(a.date!,a.zone!)}</span><small>{a.minutes} min</small><ChevronRight size={15} aria-hidden/></Link></li>)}</ul>}</>}
    </section>
    {!t&&<section className={s.band}><div className={s.bandHead}><h2>Continue learning</h2><Link className={s.jump} href={r+"/continue"}>All unfinished learning <ChevronRight aria-hidden size={16}/></Link></div><LastCheckpoint/></section>}
    <section className={s.band}><div className={s.bandHead}><h2>{t?"Teaching workspace":"Learning tools"}</h2></div><WorkLinks label={t?"Manage teaching":"Learning shortcuts"} items={tools}/></section>
    {t&&process.env.NEXT_PUBLIC_LESSON_TERMS_PREVIEW==="1"&&<CommissionPreview/>}
    <RecentLessons teacher={t} demo={demo}/>
    <section className={s.band}><div className={s.bandHead}><h2>Learning records</h2></div><WorkLinks label="Learning records" items={records}/></section>
    <div className={s.settings}><WorkLinks label="Account and communication" items={[...(d.messaging?[["/language-learning/messages","Marketplace messages",MessageSquare] as WorkAction]:[]),["/settings/notifications","Notification settings and email history",Bell]]}/>{display.control}</div>{demo&&!t&&<DemoCheckout/>}
  </div>;
}
export function LearningDashboard({teacher=false}:{teacher?:boolean}){
  return <Shell role={teacher?"instructor":"student"} title={teacher?"English teaching dashboard":"English learning dashboard"} header={<header className={s.mast}><span>{teacher?<NotebookPen aria-hidden/>:<GraduationCap aria-hidden/>}</span><div><small>{teacher?"Teacher workspace":"Learner workspace"}</small><h1>{teacher?"English teaching dashboard":"English learning dashboard"}</h1></div></header>}><DashboardView teacher={teacher}/></Shell>;
}

function Overview({d}:{d:Counts}){
  const m:(readonly [string,string|number])[]=[["Lessons attended",d.attended],["Historical lessons",d.historical],["Upcoming",d.upcoming],["Verified learner time",dur(d.verified_seconds)],["Time together",dur(d.together_seconds)],["Approved extra time",d.extra_minutes+" min"],["Published reports",d.reports],["Vocabulary entries",d.words??0],["Grammar corrections",d.corrections??0]];
  const scores=d.scores;
  return <><h2>Lesson record</h2><dl className={s.stats}>{m.map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    <section><h2>Learning activities</h2>{d.activities.length?<ul>{d.activities.map(a=><li key={a["definition__kind"]}>{titleCase(a["definition__kind"])}: {a.count} completed</li>)}</ul>:<p>No completed activities yet.</p>}
    <p>{scores.possible? scores.correct+" correct · "+scores.incorrect+" incorrect · "+scores.possible+" assessed questions ("+Math.round(100*(scores.correct??0)/scores.possible)+"%)":"No released objective scores."}</p></section>
    <section><h2>Homework</h2><dl className={s.stats}>{Object.entries(d.homework).map(([k,v])=><div key={k}><dt>{k==="revision"?"Revision requested":titleCase(k)}</dt><dd>{v}</dd></div>)}</dl></section></>;
}
function HistoryView({t,view,demo,relationship}:{t:boolean;view:View;demo:boolean;relationship?:string}){
  const me=useAuthStore(v=>v.user?.id),[page,setPage]=useState(1),[params,setParams]=useState<Record<string,string>>({});
  const q=useQuery({queryKey:["learning-progress",me,view,demo,relationship,page,params],queryFn:async()=>(await api.get("/english/progress/",{params:{view,demo:demo?1:0,page,relationship,...params}})).data.data as History,...queryPolicy});
  function filter(e:FormEvent<HTMLFormElement>){e.preventDefault();const data=new FormData(e.currentTarget),out:Record<string,string>={};
    for(const [k,v] of data.entries())if(typeof v==="string"&&v.trim())out[k]=k==="since"?new Date(v+"T00:00:00Z").toISOString():v.trim();
    setPage(1);setParams(out);}
  return <div className={s.shell}><div className={s.links}><Link href={root(t)+"/dashboard"}>Back to dashboard</Link>
    {q.data?.qa_available&&<Link href={href(t,view,!demo)}>{demo?"View real progress":"View simulated QA history"}</Link>}</div>
    {demo&&<p className={s.demo}>Simulated QA history · not real learning progress</p>}
    <nav className={s.nav} aria-label="Learning records">{(Object.keys(views) as View[]).map(v=><Link key={v} href={href(t,v,demo)} aria-current={view===v?"page":undefined}>{viewName(v,t)}</Link>)}</nav>
    <h2>{view==="feedback"?"Lesson Feedback":view==="homework"?(t?"Homework review":"My Homework"):viewName(view,t)}</h2>
    {view!=="overview"&&<form className={s.filters} onSubmit={filter}><label><span>{view==="lessons"||view==="people"?(t?"Learner name":"Teacher name"):"Search"}<FieldMark required={false}/></span><input aria-required={false} name="search" maxLength={100}/></label>
      {view==="feedback"&&t&&<label><span>Feedback status<FieldMark required={false}/></span><select aria-required={false} name="feedback_state"><option value="published">Published</option><option value="draft">Private drafts</option></select></label>}
      {view==="lessons"&&<><label><span>From (UTC)<FieldMark required={false}/></span><input aria-required={false} name="since" type="date"/></label><label><span>Booking status<FieldMark required={false}/></span><select aria-required={false} name="status"><option value="">All</option>{["confirmed","completed","cancelled","no_show"].map(k=><option key={k} value={k}>{titleCase(k)}</option>)}</select></label></>}
      <button type="submit">Apply filters</button><button type="reset" onClick={()=>{setPage(1);setParams({});}}>Clear filters</button></form>}
    {q.isPending?<p role="status">Loading records...</p>:q.isError?<Failure error={q.error} retry={q.refetch}/>:view==="overview"?<Overview d={q.data}/>:<>
    {!q.data.rows.length&&<p>No {viewName(view,t).toLowerCase()} records match this view.</p>}
    {q.data.rows.map((r,i)=>{const path=lessonPath(t,r.booking);
      return <article className={s.row} key={r.booking+":"+i}><h3>{r.title||r.topic||r.name||"English trial lesson"}</h3>
      {r.date&&<small>{stamp(r.date,r.zone||"UTC")}{r.topic&&r.name&&" · "+r.name}</small>}
      {view==="feedback"&&!t&&typeof r.viewed==="boolean"&&<small>{r.viewed?"Previous":"New"}</small>}
      {r.minutes&&<p>{r.minutes} min · {titleCase(r.status||"")} · Automatic attendance: {titleCase(r.automatic||"not available")}{r.assessment&&" · Teacher assessment: "+titleCase(r.assessment)}</p>}
      {view==="lessons"&&<p>{r.activities} completed activities{r.feedback&&" · Feedback published"}{r.homework&&" · Homework: "+titleCase(r.homework)}</p>}
      {view==="people"&&<p>{r.lessons} lesson records</p>}{view==="homework"&&<p>{titleCase(r.status!)}{r.due&&" · Due "+stamp(r.due,r.zone||"UTC")}{r.due&&Date.parse(r.due)<q.dataUpdatedAt&&["assigned","in_progress","revision_requested"].includes(r.status!)&&" · Overdue"}</p>}
      {typeof r.entries==="string"?<p>{r.entries}</p>:r.entries?.map((obj,j)=><dl key={j} className={s.pairs}>{Object.entries(obj).filter(([,v])=>v).map(([k,v])=><div key={k} className="contents"><dt>{view==="corrections"&&k==="original"?"Original sentence":view==="corrections"&&k==="corrected"?"Corrected sentence":titleCase(k)}</dt><dd>{v}</dd></div>)}</dl>)}
      <div className={s.links}><Link href={path}>Lesson details</Link><Link href={path+"/materials"+(view==="homework"?"#homework-"+r.assignment:view==="feedback"||r.entries?"#feedback":"")}>{view==="homework"?"Open homework":r.private_draft?"Continue private report draft":view==="feedback"||r.entries?"Open published feedback":"Saved materials"}</Link>{view==="people"&&<Link href={href(t,"lessons",demo)+"&relationship="+r.booking}>Lesson history</Link>}{r.feedback_booking&&<Link href={lessonPath(t,r.feedback_booking)+"/materials#feedback"}>Latest published feedback</Link>}{r.review_booking&&<Link href={lessonPath(t,r.review_booking)+"/materials#homework"}>Submitted homework</Link>}{r.following&&<Link href={lessonPath(t,r.following)}>Next lesson</Link>}</div></article>;})}<Pager page={page} set={setPage} count={q.data.count}/></>}
  </div>;
}
export function LearningHistory({teacher=false,section,demo,relationship}:{teacher?:boolean;section?:string;demo:boolean;relationship?:string}){
  const view=section&&Object.hasOwn(views,section)?section as View:"overview";
  return <Shell title="Learning progress" role={teacher?"instructor":"student"}><HistoryView key={view+":"+demo} t={teacher} view={view} demo={demo} relationship={relationship}/></Shell>;
}
