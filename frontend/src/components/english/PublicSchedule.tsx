"use client";
import {useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {CalendarDays,ChevronLeft,ChevronRight} from "lucide-react";
import {useAuthStore} from "@/stores/auth.store";
import {loadLanguage} from "@/lib/api/language.api";
import {publicAvailability,type ScheduleWeek} from "@/lib/api/teacher-calendar";
import type {Teacher} from "@/lib/api/english.api";
import {CalendarZone} from "./CalendarZone";
import {TrialReview,restorePending,type Attempt} from "./TrialReview";
import {Failure,queryPolicy} from "./Shell";
import s from "./PublicSchedule.module.css";

const dateLabel=(date:string,options:Intl.DateTimeFormatOptions)=>
  new Intl.DateTimeFormat("en",{...options,timeZone:"UTC"}).format(new Date(date+"T12:00:00Z"));
const longDate=(d:string)=>dateLabel(d,{weekday:"long",month:"long",day:"numeric",year:"numeric"});

export function PublicSchedule({offer,booking=false}:{offer:Teacher;booking?:boolean}){
  const {user,isLoading}=useAuthStore();
  return <section id="schedule" tabIndex={-1} className={s.schedule} aria-labelledby="schedule-title">
    <h2 id="schedule-title"><CalendarDays size={20} aria-hidden/>Trial lesson schedule</h2>
    {booking&&<p role="status">Choose a date and time, then review your free trial before confirming.</p>}
    {Number(offer.price)!==0?<p>This teacher offers paid trials. Paid trial scheduling is not available in this pilot.</p>:
      isLoading?<p role="status">Loading schedule...</p>:
      <Preferences key={offer.id+":"+(user?.id??"visitor")} offer={offer} learnerId={user?.role==="student"?user.id:undefined}/>}
  </section>;
}
function Preferences({offer,learnerId}:{offer:Teacher;learnerId?:string}){
  const preference=useQuery({queryKey:["schedule-display-preference",learnerId],queryFn:loadLanguage,enabled:!!learnerId,...queryPolicy});
  if(learnerId&&preference.isPending)return <p role="status">Loading your display timezone...</p>;
  const initial=preference.data?.profile?.timezone||Intl.DateTimeFormat().resolvedOptions().timeZone||"UTC";
  return <>{learnerId&&preference.isError&&<p>Your saved timezone could not be loaded. Choose a display timezone below.</p>}
    <Viewer key={initial} offer={offer} initial={initial} learnerId={learnerId}/></>;
}
function Viewer({offer,initial,learnerId}:{offer:Teacher;initial:string;learnerId?:string}){
  const [zone,setZone]=useState(initial),[week,setWeek]=useState(0);
  const storageKey="trial-pending:"+learnerId+":"+offer.id;
  const [attempt,setAttempt]=useState<Attempt|null>(()=>learnerId?restorePending(storageKey):null);
  const q=useQuery({queryKey:["public-trial-week",offer.id,week,zone],queryFn:({signal})=>publicAvailability(offer.id,week,zone,signal),enabled:!!zone,...queryPolicy});
  if(attempt&&learnerId)return <TrialReview attempt={attempt} storageKey={storageKey} back={()=>{setAttempt(null);void q.refetch();}}/>;
  if(q.isSuccess&&q.data.trial==="paid")return <p>This offer is now a paid trial. Paid trial scheduling is not available in this pilot.</p>;
  return <>
    <p>Free trial · {offer.trial_minutes} minutes. Preview times up to 30 days ahead.</p>
    <CalendarZone label="Display timezone" value={zone} change={value=>{setZone(value);setWeek(0);}}/>
    {!zone?<p role="status">Choose a city or timezone to see local lesson times.</p>:
      q.isError?<Failure error={q.error} retry={q.refetch}/>:q.isPending?<p role="status">Loading available times...</p>:
      <Week key={week+":"+zone} data={q.data} zone={zone} week={week} move={setWeek}
        profile={offer.id} review={learnerId&&q.data.terms?(slot)=>setAttempt({key:crypto.randomUUID(),submitted:false,
          selection:{...slot,timezone:zone,offer:offer.id,teacher:offer.display_name,currency:offer.currency,terms:q.data.terms!}}):undefined}/>}
  </>;
}
function Week({data,zone,week,move,review,profile}:{data:ScheduleWeek;zone:string;week:number;move:(n:number)=>void;profile:string;review?:(slot:{start:string;end:string})=>void}){
  const [date,setDate]=useState(""),[selected,setSelected]=useState("");
  const current=data.days.find(d=>d.date===date)??data.days.find(d=>d.slots.length);
  const choice=current?.slots.find(t=>t.start===selected);
  const user=useAuthStore(state=>state.user);
  const clock=new Intl.DateTimeFormat("en",{timeZone:zone,hour:"numeric",minute:"2-digit",timeZoneName:"short"});
  const shortClock=new Intl.DateTimeFormat("en",{timeZone:zone,hour:"numeric",minute:"2-digit"});
  const endDay=new Intl.DateTimeFormat("en",{timeZone:zone,weekday:"short",month:"short",day:"numeric"});
  const localDate=new Intl.DateTimeFormat("en",{timeZone:zone,weekday:"long",month:"long",day:"numeric",year:"numeric"});
  const first=data.days[0],last=data.days.at(-1);
  return <><div className={s.week}>
    <h3>{first&&last?dateLabel(first.date,{month:"short",day:"numeric"})+" – "+dateLabel(last.date,{month:"short",day:"numeric",year:"numeric"}):"Available dates"}</h3>
    <div><button type="button" aria-label="Previous week" title="Previous week" disabled={!week} onClick={()=>move(week-1)}><ChevronLeft/></button>
    <button type="button" aria-label="Next week" title="Next week" disabled={!data.has_next} onClick={()=>move(week+1)}><ChevronRight/></button></div></div>
    <div className={s.dates} role="group" aria-label="Choose a local date">{data.days.map(d=>
      <button type="button" key={d.date} disabled={!d.slots.length} aria-label={longDate(d.date)+", "+d.slots.length+" available times"}
        aria-pressed={d.date===current?.date} onClick={()=>{setDate(d.date);setSelected("");}}>
        <span>{dateLabel(d.date,{weekday:"short"})}</span><strong>{dateLabel(d.date,{day:"numeric"})}</strong></button>)}</div>
    {current?.slots.length?<><h3>{longDate(current.date)}</h3><p className={s.zone}>{zone.replaceAll("_"," ")}</p>
      <div role="group" aria-label={"Preview times for "+longDate(current.date)} className={s.slots}>{current.slots.map(slot=>{
        const a=new Date(slot.start),b=new Date(slot.end);
        const crossed=localDate.format(a)!==localDate.format(b);
        const time=shortClock.format(a)+" – "+clock.format(b)+(crossed?" ("+endDay.format(b)+")":"");
        return <button type="button" key={slot.start} aria-pressed={selected===slot.start} aria-label={localDate.format(a)+", "+clock.format(a)+" to "+(crossed?localDate.format(b)+", ":"")+clock.format(b)}
          onClick={()=>setSelected(slot.start)}><time dateTime={slot.start}>{time}</time></button>;
      })}</div><p role="status">{choice?"Selected for preview only. No lesson has been reserved.":"Select a time to preview. No reservation will be made."}</p>
      {choice&&review&&<button className={s.primary} onClick={()=>review(choice)}>Review free trial</button>}
      {choice&&!user&&<a href={"/login?next="+encodeURIComponent("/language-learning/teachers/"+profile)}>Sign in to review this trial</a>}</>:
      <p role="status">No trial times are available this week.{data.has_next?" Try the next week.":""}</p>}</>;
}
