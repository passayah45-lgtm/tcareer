"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useEffect,useRef,useState} from "react";
import Link from "next/link";
import {useQuery} from "@tanstack/react-query";
import axios from "axios";
import {ArrowLeft,CalendarDays,CalendarOff,Check,Clock3,Plus,Trash2} from "lucide-react";
import {useAuthStore} from "@/stores/auth.store";
import {friendlyError} from "@/lib/api/friendly-error";
import {preview,readCalendar,saveCalendar,type Calendar,type WindowPair} from "@/lib/api/teacher-calendar";
import {Failure,Shell,queryPolicy} from "./Shell";
import {CalendarZone} from "./CalendarZone";
import {days,clock,minutes,localHours,checkRules} from "./calendar-rules";
import s from "./Availability.module.css";

export default function Availability(){
  return <Shell role="instructor" title="Teaching availability" header={<header className={s.header}>
    <Link href="/instructor/language-teaching"><ArrowLeft size={16}/>Teacher workspace</Link>
    <h1><CalendarDays/>Teaching availability</h1></header>}><Load/></Shell>;
}
function Load(){
  const id=useAuthStore(st=>st.user?.id);
  const q=useQuery({queryKey:["private-calendar",id],queryFn:readCalendar,...queryPolicy,refetchOnWindowFocus:false});
  if(!q.data) return q.isError?<Failure error={q.error} retry={q.refetch}/>:<p role="status">Loading availability...</p>;
  return <Editor initial={q.data}/>;
}
function Hours({rows,set,scope}:{rows:WindowPair[];set:(v:WindowPair[])=>void;scope:string}){
  function update(i:number,j:number,t:string){
    const n=minutes(t);
    set(rows.map(([a,b],k)=>k!==i?[a,b]:j===0?[n,b]:[a,n===0?1440:n]));
  }
  return <div className={s.hours}><RequiredFieldsKey/>{!rows.length && <p>No teaching hours</p>}
    {rows.map(([a,b],i)=><div className={s.interval} key={i}>
      <label><span>Start<FieldMark required={true}/></span><input aria-required={true} type="time" aria-label={scope+" start "+(i+1)} value={clock(a)} onChange={e=>update(i,0,e.target.value)}/></label>
      <label><span>End<FieldMark required={true}/></span><input aria-required={true} type="time" aria-label={scope+" end "+(i+1)} value={clock(b)} onChange={e=>update(i,1,e.target.value)}/></label>
      <button type="button" aria-label={"Remove "+scope+" window "+(i+1)} title="Remove window" onClick={()=>set(rows.filter((_,k)=>k!==i))}><Trash2 size={17}/></button>
      {(b<a||b===1440)&&b>=0 && <small>Ends the following day</small>}</div>)}
    <button type="button" disabled={rows.length>=16} onClick={()=>{const last=Math.max(480,...rows.map(w=>w[1]));const start=last+60<1380?last+60:540;set([...rows,[start,start+60]]);}}><Plus size={15}/>Add window</button></div>;
}
function Editor({initial}:{initial:Calendar}){
  const [saved,setSaved]=useState(initial),[draft,setDraft]=useState(initial);
  const [day,setDay]=useState(0),[date,setDate]=useState(""),[busy,setBusy]=useState(false),[stale,setStale]=useState(false);
  const [error,setError]=useState(""),[note,setNote]=useState("");
  const [prompt,setPrompt]=useState<"zone"|"discard">("zone");
  const dialog=useRef<HTMLDialogElement>(null);
  const [pickerVersion,setPickerVersion]=useState(0);
  function confirmAction(action:"zone"|"discard"){setPrompt(action);dialog.current?.showModal();}
  const dirty=JSON.stringify(draft)!==JSON.stringify(saved);
  function patch(p:Partial<Calendar>){setDraft(v=>({...v,...p}));setNote("");setError("");}
  useEffect(()=>{if(!dirty)return;const warn=(e:BeforeUnloadEvent)=>e.preventDefault();window.addEventListener("beforeunload",warn);return()=>window.removeEventListener("beforeunload",warn);},[dirty]);
  async function save(confirmed=false){
    const invalid=checkRules(draft);if(invalid){setError(invalid);return;}
    const changed=draft.timezone!==saved.timezone;
    if(changed&&!confirmed){confirmAction("zone");return;}
    setBusy(true);setNote("");setError("");
    try{const record=await saveCalendar(draft,changed);setSaved(record);setDraft(record);setNote("Availability saved.");}
    catch(e){setStale(axios.isAxiosError(e)&&e.response?.status===409);setError(friendlyError(e).message);}
    finally{setBusy(false);}
  }
  async function discard(){
    setBusy(true);try{const record=await readCalendar();setSaved(record);setDraft(record);setPickerVersion(v=>v+1);setStale(false);setError("");setNote("Saved availability restored.");setDate("");}
    catch(e){setError(friendlyError(e).message);}finally{setBusy(false);}
  }
  function addDate(){
    if(!date||!/^\d{4}-\d{2}-\d{2}$/.test(date)){setError("Choose a calendar date.");return;}
    if(draft.overrides.some(x=>x.date===date)){setError("That date is already in your exceptions.");return;}
    const weekday=(new Date(date+"T12:00:00Z").getUTCDay()+6)%7;
    patch({overrides:[...draft.overrides,{date,windows:localHours(draft.weekly,weekday)}].sort((a,b)=>a.date.localeCompare(b.date))});setDate("");
  }
  return <div className={s.page}><form noValidate onSubmit={e=>{e.preventDefault();if(!busy&&!stale&&dirty)void save();}}><RequiredFieldsKey/>
    <fieldset disabled={busy} className={s.contents}><section><div className={s.title}><div><h2>Weekly hours</h2><p>{draft.timezone.replaceAll("_"," ")} · Teaching time</p></div>
    <label className={s.toggle}><input type="checkbox" checked={draft.active} onChange={e=>patch({active:e.target.checked})}/>Availability enabled</label></div>
    <div className={s.grid} aria-label="Weekly calendar"><div aria-hidden="true" className={s.axis}><b>Time</b><span>{["00","06","12","18","24"].map(t=><i key={t}>{t}:00</i>)}</span></div>{days.map((name,i)=><button type="button" key={name} aria-label={"Edit "+name} aria-pressed={day===i} onClick={()=>setDay(i)}>
      <strong>{name.slice(0,3)}</strong><span className={s.track}>{localHours(draft.weekly,i).map(([a,b],j)=><i key={j} style={{top:a/14.4+"%",height:(b-a)/14.4+"%"}}/>)}</span>
      <small>{localHours(draft.weekly,i).map(([a,b])=>clock(a)+"–"+clock(b)).join(" · ")||"Off"}</small></button>)}</div>
    <label className={s.mobile}>Day to edit<select aria-label="Day to edit" value={day} onChange={e=>setDay(Number(e.target.value))}>{days.map((n,i)=><option key={n} value={i}>{n}</option>)}</select></label>
    <h3>{days[day]} hours</h3><Hours scope={days[day]} rows={draft.weekly[day]} set={rows=>patch({weekly:draft.weekly.map((v,i)=>i===day?rows:v)})}/></section>
    <section><h2><CalendarOff/>Date exceptions</h2><p>Extra hours and closures apply to one date only. Each new exception starts with the usual hours for that day.</p>
      <div className={s.controls}><label><span>Date for new exception<FieldMark required={true}/></span><input aria-required={true} type="date" value={date} onChange={e=>setDate(e.target.value)}/></label>
      <button type="button" disabled={draft.overrides.length>=60} onClick={addDate}><Plus size={16}/>Add date</button></div>
      {draft.overrides.map(item=>{const change=(windows:WindowPair[])=>patch({overrides:draft.overrides.map(x=>x===item?{...x,windows}:x)});
        return <fieldset className={s.exception} key={item.date}><legend>{item.date}</legend><strong>{item.windows.length?"Custom hours":"Closed all day"}</strong>
        <Hours scope={item.date} rows={item.windows} set={change}/><div className={s.controls}>
        {!!item.windows.length&&<button type="button" onClick={()=>change([])}>Close all day</button>}
        <button type="button" onClick={()=>patch({overrides:draft.overrides.filter(x=>x!==item)})}>Use weekly hours</button></div></fieldset>;})}</section>
    <section><h2><Clock3/>Scheduling settings</h2><CalendarZone key={pickerVersion} label="Teaching timezone" value={draft.timezone} change={timezone=>patch({timezone})}/>
      <p>Weekly hours follow the local clock. Times skipped or repeated during a daylight-saving change are omitted from the preview.</p>
      <div className={s.policies}><label><span>Minimum notice (hours)<FieldMark required={true}/></span><input aria-required={true} type="number" min={0} max={saved.horizon_days*24} value={Number.isFinite(draft.notice_hours)?draft.notice_hours:""} onChange={e=>patch({notice_hours:e.target.valueAsNumber})}/></label></div></section></fieldset>
      <div className={s.actions}><span role="status">{dirty?"Unsaved changes":note||"No unsaved changes"}</span>
      <button type="button" disabled={busy||(!dirty&&!stale)} onClick={()=>confirmAction("discard")}>Discard changes</button>
      <button className={s.primary} type="submit" disabled={!dirty||busy||stale}><Check size={16}/>{busy?"Please wait...":"Save availability"}</button></div>
      {error&&<p role="alert" className={s.error}>{error}{stale?" Use Discard changes to load the latest calendar.":""}</p>}</form>
    <dialog ref={dialog} className={s.dialog} aria-labelledby="availability-confirm-title" aria-describedby="availability-confirm-detail">
      <h2 id="availability-confirm-title">{prompt==="zone"?"Change teaching timezone?":"Discard unsaved changes?"}</h2>
      <p id="availability-confirm-detail">{prompt==="zone"?
        "Change from "+saved.timezone+" to "+draft.timezone+"? Weekly hours and date exceptions keep their local clock times. Learners may see different times. Existing lessons do not move.":
        "Your edits will be replaced with the latest saved availability."}</p>
      <div className={s.actions}><button type="button" onClick={()=>dialog.current?.close()}>Cancel</button>
        <button type="button" className={s.primary} onClick={()=>{dialog.current?.close();if(prompt==="zone")void save(true);else void discard();}}>
          {prompt==="zone"?"Confirm and save":"Discard edits"}</button></div></dialog>
    <SavedPreview saved={saved}/></div>;
}
function SavedPreview({saved}:{saved:Calendar}){
  const id=useAuthStore(st=>st.user?.id);
  const [zone,setZone]=useState(()=>Intl.DateTimeFormat().resolvedOptions().timeZone||"UTC"),[start,setStart]=useState("");
  const [selection,setSelection]=useState(zone);
  const q=useQuery({queryKey:["private-calendar-preview",id,saved.edit_token,start],queryFn:()=>preview(start||undefined),...queryPolicy});
  const fmt=new Intl.DateTimeFormat("en",{weekday:"short",month:"short",day:"numeric",hour:"numeric",minute:"2-digit",timeZone:zone,timeZoneName:"short"});
  return <section aria-label="Saved availability preview"><h2>Saved availability preview</h2><p>Read-only · Free trial times from your last save.</p>
    <CalendarZone label="Preview timezone" value={selection} change={z=>{setSelection(z);if(z)setZone(z);}}/>
    {!selection&&<p role="status">Preview times remain in {zone} until you choose a timezone.</p>}
    <label>Week starting (teaching timezone)<input type="date" value={start||q.data?.start||""} onChange={e=>setStart(e.target.value)}/></label>
    {q.isPending?<p role="status">Loading saved times...</p>:q.isError?<Failure error={q.error} retry={q.refetch}/>:q.data.state==="available"?
      <ul className={s.slots}>{q.data.slots.map(t=><li key={t.start}><time dateTime={t.start}>{fmt.format(new Date(t.start))}</time>{" to "}<time dateTime={t.end}>{fmt.format(new Date(t.end))}</time></li>)}</ul>:
      <p role="status">{{ineligible:"Free-trial times require a published, eligible free offer. Your calendar stays private.",inactive:"Availability is not enabled in your saved calendar.",empty:"No saved trial times in this week.",available:""}[q.data.state]}</p>}</section>;
}
