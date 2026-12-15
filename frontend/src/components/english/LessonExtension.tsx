"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useState} from "react";
import {createPortal} from "react-dom";
import {Clock,CheckCircle,AlertCircle} from "lucide-react";
import styles from "./LiveLesson.module.css";
import api from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import {button,input,textLink} from "./Shell";

const reasons={internet:"Internet connection problems",microphone:"Audio or microphone problems",camera:"Camera or video problems",
  classroom:"Classroom technical problems",interrupted:"Interrupted teaching time",explanation:"Additional explanation required",
  activities:"Unfinished lesson activities",other:"Other"};
export type Extra={status:string;can_act:boolean;original_end:string|null;id?:string;mine?:boolean;minutes?:number;reason?:keyof typeof reasons;explanation?:string;proposed_end?:string;server_now?:string};
type Props={state:Extra;endpoint:string;zone:string;other:string;actionHost:HTMLElement|null;onChange:(e:Extra)=>void};
export function LessonExtension({state,endpoint,zone,other,actionHost,onChange}:Props){
  const [open,setOpen]=useState(false),[minutes,setMinutes]=useState(15),[reason,setReason]=useState(""),[explain,setExplain]=useState("");
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  const format=(ms:number)=>new Intl.DateTimeFormat("en",{timeZone:zone,dateStyle:"medium",timeStyle:"short"}).format(ms)+" · "+zone;
  async function send(decision?:string){
    if(busy)return;setBusy(true);setError("");
    try{const {data}=await api.post(endpoint+(decision?state.id+"/decision/":""),decision?{decision}:
      {minutes,reason,...(reason==="other"?{explanation:explain.trim()}:{})});
      onChange(data.data);setOpen(false);
    }catch(e){setError(friendlyError(e).message);
    }finally{setBusy(false);}
  }
  if(state.status==="unavailable")return null;
  const base=state.original_end?Date.parse(state.original_end):0;
  return <section aria-label="Lesson extension" className="my-2 border-l-2 border-blue-200 pl-3">
    {!state.can_act&&["available","pending"].includes(state.status)&&<small role="status">Checking classroom connection...</small>}
    {state.status==="available"&&!open&&actionHost&&createPortal(<button type="button" title="Request extra time" disabled={!state.can_act} onClick={()=>setOpen(true)}><Clock size={18}/>Request extra time</button>,actionHost)}
    {state.status==="available"&&open&&<form className="grid max-w-lg gap-2" onSubmit={e=>{e.preventDefault();void send();}}>
      <h4>Request extra time</h4><RequiredFieldsKey/><p>Current end: {format(base)}</p>
      <label><span>Extra time<FieldMark required={true}/></span><select aria-required={true} className={input} value={minutes} onChange={e=>setMinutes(Number(e.target.value))}>
        {[15,30,35,40,45].map(m=><option key={m} value={m}>{m} minutes</option>)}</select></label>
      <label><span>Reason<FieldMark required={true}/></span><select className={input} required value={reason} onChange={e=>setReason(e.target.value)}>
        <option value="">Select a reason</option>{Object.entries(reasons).map(([id,label])=><option value={id} key={id}>{label}</option>)}</select></label>
      {reason==="other"&&<label><span>Short explanation<FieldMark required={true}/></span><textarea className={input} required maxLength={240} value={explain} onChange={e=>setExplain(e.target.value)}/></label>}
      <p>Proposed end: {format(base+minutes*60000)}</p><div className="flex flex-wrap gap-3">
        <button className={button} disabled={busy||!state.can_act||(reason==="other"&&!explain.trim())} type="submit">Request extension</button>
        <button className={textLink} disabled={busy} type="button" onClick={()=>{setOpen(false);setError("");}}>Cancel</button></div></form>}
    <div role="status" className={state.status==="accepted"?styles.success:state.status==="pending"?styles.notice:state.status!=="available"?styles.urgent:""}>{state.status==="accepted"?<CheckCircle size={16}/>:state.status==="pending"?<Clock size={16}/>:state.status!=="available"?<AlertCircle size={16}/>:null}{state.status==="pending"?<><p>{state.mine?"Waiting for "+other+" to respond.":other+" requested extra time."} {state.minutes} minutes · {state.reason&&reasons[state.reason]}</p>
      {state.explanation&&<p className="break-words">{state.explanation}</p>}<p>Proposed end: {format(Date.parse(state.proposed_end!))}</p></>:
      state.status==="accepted"?"Lesson extended by "+state.minutes+" minutes.":state.status==="declined"?"The extension was declined. The original end time is unchanged.":
      state.status==="expired"?"The extension request expired without agreement.":state.status==="conflicted"?"That extension is unavailable because of a scheduling conflict.":
      state.status==="used"?"No further extension is available for this lesson.":null}</div>
    {state.status==="pending"&&!state.mine&&<div className="flex flex-wrap gap-3"><button className={button} disabled={busy||!state.can_act} onClick={()=>void send("accept")}>Accept extension</button>
      <button className={textLink} disabled={busy||!state.can_act} onClick={()=>void send("decline")}>Decline extension</button></div>}
    {error&&<p className={styles.urgent} role="alert"><AlertCircle size={16}/>{error}</p>}</section>;
}
