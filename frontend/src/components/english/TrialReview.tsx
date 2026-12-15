"use client";
import axios from "axios";
import {useEffect,useRef,useState} from "react";
import {checkTrial,confirmTrial,type Receipt,type Selection} from "@/lib/api/trial-booking";
import s from "./PublicSchedule.module.css";

export type Attempt={key:string;selection:Selection;submitted:boolean};
export function restorePending(storageKey:string):Attempt|null{
  try{
    const a=JSON.parse(sessionStorage.getItem(storageKey)||"null");
    if(a?.submitted&&typeof a.key==="string"&&typeof a.selection?.timezone==="string"&&Number.isFinite(Date.parse(a.selection.start))&&Number.isFinite(Date.parse(a.selection.end))){
      new Intl.DateTimeFormat("en",{timeZone:a.selection.timezone});
      return a;
    }
  }catch{}
  return null;
}
const reasons:Record<string,string>={
  slot_taken:"That time was just booked. Please choose another.",
  terms_changed:"This offer has changed. Reload the profile and review the details.",
  unavailable:"This time is no longer available. Please choose another.",
  key_changed:"Please review your selected lesson again.",
};
export function TrialReview({attempt,storageKey,back}:{attempt:Attempt;storageKey:string;back:()=>void}){
  const [phase,setPhase]=useState<"review"|"working"|"unknown"|"done"|"closed">(attempt.submitted?"unknown":"review");
  const [message,setMessage]=useState(""),[receipt,setReceipt]=useState<Receipt|null>(null);
  const busy=useRef(false),heading=useRef<HTMLHeadingElement>(null);
  useEffect(()=>{heading.current?.focus();},[]);
  const details=receipt||attempt.selection;
  const format=(value:string)=>new Intl.DateTimeFormat("en",{timeZone:details.timezone,dateStyle:"medium",timeStyle:"short"}).format(new Date(value));
  const forget=()=>sessionStorage.removeItem(storageKey);
  function success(r:Receipt){setReceipt(r);setMessage("");setPhase("done");forget();}
  function closed(reason:string){setMessage(reasons[reason]||"This lesson could not be confirmed. Please review the available times.");setPhase("closed");forget();}
  async function reconcile(){
    try{
      const row=await checkTrial(attempt.key);
      if(row.outcome==="confirmed")success(row);else closed(row.outcome);
    }catch(err){
      if(axios.isAxiosError(err)&&err.response?.status===404){
        setMessage("No confirmation was found. You can try confirming the same lesson again.");setPhase("review");
      }else{
        setMessage("We couldn't check the outcome yet. Check your booking status before trying again.");setPhase("unknown");
      }
    }
  }
  async function submit(checkOnly:boolean){
    if(busy.current)return;
    busy.current=true;setPhase("working");setMessage("");
    try{
      if(checkOnly){await reconcile();return;}
      try{sessionStorage.setItem(storageKey,JSON.stringify({...attempt,submitted:true}));}
      catch{setMessage("Please allow browser session storage before confirming.");setPhase("review");return;}
      try{success(await confirmTrial(attempt.key,attempt.selection));}
      catch(err){
        if(axios.isAxiosError(err)&&err.response&&err.response.status<500){
          if(err.response.status===409){closed(String(err.response.data?.errors?.code||"").replace(/^trial_/,""));return;}
          setMessage(err.response.status===429?"Please wait a moment before trying again.":err.response.status===403?"You need an authorized learner account to confirm.":"The lesson could not be confirmed. Please review your selection.");setPhase("closed");forget();
        }else await reconcile();
      }
    }finally{busy.current=false;}
  }
  return <div className={s.review}>
    <h3 ref={heading} tabIndex={-1} aria-live="polite">{receipt?"Your trial lesson is confirmed.":"Review your free trial"}</h3>
    <dl><dt>Teacher</dt><dd>{details.teacher}</dd><dt>Lesson time</dt><dd>{format(details.start)} to {format(details.end)}</dd>
      <dt>Your timezone</dt><dd>{details.timezone}</dd><dt>Duration</dt><dd>{receipt?.minutes??(Date.parse(details.end)-Date.parse(details.start))/60000} minutes</dd>
      <dt>Trial price</dt><dd>Free Trial · 0 {details.currency}</dd></dl>
    <p role="status">{phase==="working"?"Checking your booking…":message||(phase==="unknown"?"Check the outcome of your previous confirmation.":phase==="review"?"Your time is not reserved until you confirm.":"")}</p>
    {phase==="review"&&<button className={s.primary} onClick={()=>submit(false)}>Confirm free trial</button>}
    {phase==="unknown"&&<button className={s.primary} onClick={()=>submit(true)}>Check booking status</button>}
    {["review","closed","done"].includes(phase)&&<button className={s.secondary} onClick={()=>{forget();back();}}>Back to availability</button>}
  </div>;
}
