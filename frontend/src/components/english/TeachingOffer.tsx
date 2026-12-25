"use client";
import {useProgramme} from "./Programme";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {InboxLink} from "./ChatActions";
import {useEffect,useId,useRef,useState} from "react";
import Link from "next/link";
import {useMutation,useQuery} from "@tanstack/react-query";
import {BookOpenCheck, BriefcaseBusiness, ClipboardCheck, Clock3, Coins, Eye, GraduationCap, RefreshCw, UserRound} from "lucide-react";
import {useAuthStore} from "@/stores/auth.store";
import * as api from "@/lib/api/english.api";
import {friendlyError} from "@/lib/api/friendly-error";
import {Shell,Failure,input,button,queryPolicy,textLink} from "./Shell";
import s from "./TeachingOffer.module.css";
import {TrialEstimate} from "./CommissionPreview";

export default function TeachingOffer(){const {name,english}=useProgramme();return <Shell role="instructor" title={"My "+name+" teaching offer"} header={<header className={s.header}><span><GraduationCap aria-hidden="true"/></span><div><p>Teacher workspace</p><h1>My {name} teaching offer</h1></div></header>}>{english&&<><InboxLink/> <Link href="/instructor/language-teaching/preparation" className={textLink+" mr-5"}>Lesson preparation</Link><Link href="/instructor/language-teaching/lessons" className={textLink+" mr-5"}>My Lessons</Link><Link href="/instructor/language-teaching/availability" className={textLink}>Manage teaching availability</Link></>}<Load/></Shell>;}
function Load(){
  const {apiRoot}=useProgramme();
  const id=useAuthStore(s=>s.user?.id);
  const q=useQuery({queryKey:["english-offer",id,apiRoot],queryFn:async()=>Promise.all([api.ownOffer(apiRoot),api.options(apiRoot)]),...queryPolicy});
  if(q.isPending)return <p role="status">Loading teaching offer...</p>;
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  return <>{q.data[0]&&<Link className={s.secondary} href="/instructor/language-teaching/reviews"><ClipboardCheck size={16}/>My teaching feedback</Link>}<Editor current={q.data[0]} opts={q.data[1]}/></>;
}
function applicationGuidance(offer:api.OwnerOffer|null){
  switch(offer?.application_status){
    case "private": return "Your draft is saved privately. Complete your profile, opt in to discovery, and submit your application.";
    case "received": return "Your application has been received. Our team will review it.";
    case "needs_changes": return "Update your profile or trial lesson details, then submit your application again.";
    case "updates_requested": return "Your application needs a few updates before our team can complete the review.";
    case "unavailable": return "Learners cannot see your profile. Contact support for help before resubmitting.";
    case "ready_to_publish": return "Your application has been approved. Publish your offer when you are ready.";
    case "published": return offer.visible_to_learners?"Your teaching profile is visible to learners.":"Your teaching profile is not visible to learners. Check your discovery preferences and trial currency, or contact support.";
    default: return "Complete your profile, opt in to discovery, and submit your application.";
  }
}
function InstructorVerification({offerId,disabled}:{offerId:string;disabled:boolean}){
  const id=useAuthStore(s=>s.user?.id);
  const progress=useQuery({queryKey:["instructor-verification",id,offerId],queryFn:api.instructorProgress,...queryPolicy});
  const submission=useMutation({
    mutationFn:()=>api.requestInstructorReview(offerId),retry:false,
    onSettled:async()=>{await progress.refetch();},
  });
  const labels:Record<string,string>={
    pending:"Not yet requested",submitted:"Submitted for review",under_review:"Under review",
    verified:"Verified",more_info_required:"More information required. Contact support.",
    rejected:"Not approved. Contact support.",suspended:"Suspended. Contact support.",
  };
  const state=progress.isError?undefined:progress.data;
  const pending=state==="pending";
  const busy=progress.isFetching||submission.isPending;
  const message=progress.isPending?"Checking status...":submission.isPending?"Requesting review...":
    state&&Object.hasOwn(labels,state)?labels[state]:"Status unavailable";
  return <div className="mt-3 border-t pt-3">
    <p role="status"><strong>Instructor verification:</strong> {message}</p>
    {submission.isError&&pending&&<p role="alert">Request not confirmed. Check your status before trying again.</p>}
    <div className="mt-2 flex flex-wrap items-center gap-3">
      {pending&&<button type="button" className={button} disabled={disabled||busy}
        onClick={()=>submission.mutate()}><ClipboardCheck size={18} aria-hidden="true"/>Request instructor verification</button>}
      <button type="button" className={textLink+" inline-flex min-h-11 items-center gap-2"} disabled={busy}
        onClick={()=>void progress.refetch()}><RefreshCw size={16} aria-hidden="true"/>Check verification status</button>
    </div>
  </div>;
}
function Editor({current,opts}:{current:api.OwnerOffer|null;opts:api.Options}){
  const {apiRoot,name,framework,english}=useProgramme();
  const blank:api.Draft={display_name:"",biography:"",qualifications:"",experience_years:0,levels:[],specializations:[],exam_codes:[],
    price:"0",currency:opts.currencies.includes("USD")?"USD":opts.currencies[0]??"",timezone:Intl.DateTimeFormat().resolvedOptions().timeZone,trial_minutes:30,opted_in:false};
  const [record,recordSet]=useState(current),[draft,set]=useState<api.Draft>(current??blank),[busy,setBusy]=useState(false),
    [message,say]=useState(""),[error,fail]=useState<unknown>(),[dirty,edit]=useState(false);
  const examId=useId(),examGroup=useRef<HTMLFieldSetElement>(null),revealExams=useRef(false);
  const confirmation=useRef<HTMLDialogElement>(null);
  const status=record?.application_status??"new",published=status==="published";
  const corrections=record?.corrections;
  const [documentsUpdated,setDocumentsUpdated]=useState(false);
  const hasExamPrep=draft.specializations.includes("exam_preparation");
  const validCurrency=opts.currencies.includes(draft.currency);
  const invalidField=error ? friendlyError(error).field : undefined;
  const fieldProps=(field:string)=>invalidField===field?{"aria-invalid":true as const,"aria-describedby":"offer-error"}:{};
  const legacy=record&&!opts.currencies.includes(record.currency);
  const showExamHint=hasExamPrep&&draft.exam_codes.length===0;
  useEffect(()=>{
    if(hasExamPrep&&revealExams.current)examGroup.current?.scrollIntoView({block:"nearest",behavior:"instant"});
    revealExams.current=false;
  },[hasExamPrep]);
  function change<K extends keyof api.Draft>(k:K,v:api.Draft[K]){
    const next={...draft,[k]:v};
    if(k==="currency"&&v!==draft.currency)next.price="";
    if(k==="specializations"){
      const selected=next.specializations.includes("exam_preparation");
      revealExams.current=selected&&!hasExamPrep;
      if(!selected)next.exam_codes=[];
    }
    set(next);edit(true);say("");if(invalidField===k)fail(null);
  }
  async function save(publish:boolean){
    if(busy)return;setBusy(true);fail(null);say("");
    const payload={...Object.fromEntries(Object.keys(blank).map(k=>[k,draft[k as keyof api.Draft]])),edit_token:record?.edit_token} as api.Draft;
    if(corrections&&draft.opted_in)payload.resubmit_corrections=true;
    try{const updated=publish&&record?await api.publishOffer(record.edit_token,apiRoot):await api.saveOffer(payload,apiRoot);
      const savedExams=Object.entries(opts.examinations).filter(([code])=>updated.exam_codes.includes(code)).map(([,label])=>label).join(", ");
      const examFeedback=savedExams?" Exam selections: "+savedExams+".":record?.exam_codes.length?" Exam selections removed.":"";
      recordSet(updated);set(updated);edit(false);setDocumentsUpdated(false);say((updated.application_status==="private"?"Saved privately.":applicationGuidance(updated))+examFeedback);}
    catch(e){fail(e);}finally{setBusy(false);}
  }
  return <form className={s.workspace} onSubmit={e=>{e.preventDefault();if(published){if(dirty)confirmation.current?.showModal();}else void save(false);}}><RequiredFieldsKey/>
    <section className={s.review} aria-labelledby="offer-review"><ClipboardCheck aria-hidden="true"/><div><h2 id="offer-review">Your application</h2>
      <p>{applicationGuidance(record)}</p>
      {corrections&&<div className="mt-3 space-y-2"><h3 className="font-semibold">Requested updates</h3>
        <ul className="list-disc space-y-1 pl-5">{corrections.items.map(i=><li className="break-words" key={i.area}><strong>{i.area}: </strong>{i.instruction}</li>)}</ul>
        {corrections.deadline&&<p>Requested by: <time dateTime={corrections.deadline}>{corrections.deadline}</time></p>}
        <a className={textLink} href="#offer-public-name">Edit application</a></div>}
      {published&&record?.visible_to_learners&&<p>Saving changes will hide your teaching profile from learners until our team approves the changes.</p>}
      <Link className={textLink+" inline-block py-2"} href="/settings/notifications#email-delivery-history" scroll={false}>Email delivery history</Link>
      {english&&record?.application_status==="received"&&<InstructorVerification key={record.id} offerId={record.id} disabled={dirty||busy}/>}
    </div></section>
    <div className={s.columns}>
    <fieldset className={s.group} disabled={busy}><legend><UserRound/>Public teaching profile</legend>
      <label><span>Public teaching name<FieldMark required={true}/></span><input id="offer-public-name" className={input} required maxLength={80} {...fieldProps("display_name")} value={draft.display_name} onChange={e=>change("display_name",e.target.value)}/></label>
      <div><label htmlFor="offer-biography"><span>Biography<FieldMark required={true}/></span></label><textarea id="offer-biography" rows={3} required maxLength={1000} className={input+" !h-auto py-2"} {...fieldProps("biography")} value={draft.biography} onChange={e=>change("biography",e.target.value)}/></div>
    </fieldset>
    <fieldset className={s.group} disabled={busy}><legend><BriefcaseBusiness/>Qualifications and experience</legend>
      <label><span>Years of teaching experience<FieldMark required={true}/></span><input className={input} type="number" required min={0} max={80} {...fieldProps("experience_years")} value={draft.experience_years} onChange={e=>change("experience_years",Number(e.target.value))}/></label>
      <div><label htmlFor="offer-qualifications"><span>Qualifications<FieldMark required={true}/></span></label><textarea id="offer-qualifications" rows={3} required maxLength={400} className={input+" !h-auto py-2"} {...fieldProps("qualifications")} value={draft.qualifications} onChange={e=>change("qualifications",e.target.value)}/></div>
    </fieldset></div>
    <fieldset className={s.group} disabled={busy}><legend><BookOpenCheck/>Teaching focus</legend>
      {(["levels","specializations"] as const).map(k=><fieldset key={k} {...fieldProps(k)} className={s.choices}><legend>{k==="levels"?name+" levels ("+framework+")":"Teaching specializations"}<FieldMark required/></legend><div>
        {opts[k].map(v=><label className="flex min-h-11 items-center gap-2" key={v}><input type="checkbox" checked={draft[k].includes(v)} aria-controls={v==="exam_preparation"?examId:undefined}
          onChange={e=>change(k,e.target.checked?[...draft[k],v]:draft[k].filter(x=>x!==v))}/>{k==="specializations"?opts.specialization_labels[v]:v}</label>)}</div></fieldset>)}
      <fieldset id={examId} ref={examGroup} hidden={!hasExamPrep} disabled={!hasExamPrep} aria-describedby={showExamHint?examId+"-help":undefined}
        className={s.choices}>
        <legend className="px-1 font-semibold">Which English exams do you prepare students for?<FieldMark required={false}/></legend>
        <div className="mt-2 flex flex-wrap gap-x-5">{Object.entries(opts.examinations).map(([code,label])=><label key={code} className="flex min-h-11 cursor-pointer items-center gap-2">
          <input type="checkbox" checked={draft.exam_codes.includes(code)} onChange={e=>change("exam_codes",
            e.target.checked?[...draft.exam_codes,code]:draft.exam_codes.filter(x=>x!==code))}/>{label}</label>)}</div>
        {showExamHint&&<p id={examId+"-help"} className="mb-1 text-sm text-muted-foreground">Choose the preparation you teach. You can select more than one option.</p>}
      </fieldset>
    </fieldset><div className={s.columns}>
    <fieldset disabled={busy} className={s.group}><legend><Coins/>Trial lesson pricing</legend>
      {legacy&&<p className="sm:col-span-2" role="status">Saved trial price: {record.price} {record.currency}. This offer is hidden from discovery. Choose an available currency and enter a new price for review. No conversion is applied.</p>}
      {!opts.currencies.length&&<p role="status">{name} offer pricing is temporarily unavailable.</p>}
      <div><label htmlFor="offer-currency"><span>Currency<FieldMark required={true}/></span></label><select id="offer-currency" required className={input} {...fieldProps("currency")} value={validCurrency?draft.currency:""} onChange={e=>change("currency",e.target.value)}>{!validCurrency&&<option value="" disabled>Choose currency</option>}{opts.currencies.map(c=><option key={c}>{c}</option>)}</select></div>
      <label><span>Trial price<FieldMark required={true}/></span><input type="number" required min={0} disabled={!validCurrency} step={draft.currency==="GNF"?"1":"0.01"} className={input} {...fieldProps("price")} value={validCurrency?draft.price:""} onChange={e=>change("price",e.target.value)}/></label>
    </fieldset><fieldset disabled={busy} className={s.group}><legend><Clock3/>Duration and timezone</legend>
      <label><span>Trial duration (minutes)<FieldMark required={true}/></span><input type="number" required min={5} max={120} className={input} {...fieldProps("trial_minutes")} value={draft.trial_minutes} onChange={e=>change("trial_minutes",Number(e.target.value))}/></label>
      <label><span>Teacher timezone<FieldMark required={true}/></span><input required className={input} {...fieldProps("timezone")} value={draft.timezone} onChange={e=>change("timezone",e.target.value)}/></label></fieldset></div>
    {process.env.NEXT_PUBLIC_LESSON_TERMS_PREVIEW==="1"&&validCurrency&&<section aria-label="Estimated trial earnings">
      <h2>Trial terms &middot; estimate only</h2>
      <TrialEstimate price={draft.price} currency={draft.currency}/>
      {dirty&&record&&<p>Unsaved estimate. Existing bookings keep their original terms.</p>}
    </section>}
    <fieldset className={s.group} disabled={busy}><legend><Eye/>Public discovery preferences</legend>
    <label className={s.optin}><input type="checkbox" checked={draft.opted_in} onChange={e=>change("opted_in",e.target.checked)}/>Opt in to public {name} teacher discovery</label></fieldset>
    {corrections?.document_only&&<label><input type="checkbox" aria-required="true" checked={documentsUpdated}
      onChange={e=>setDocumentsUpdated(e.target.checked)}/> I have addressed the requested document updates through the verification process.<FieldMark required/></label>}
    {!!error&&<div id="offer-error"><Failure error={error}/></div>}<p className={s.feedback} role="status">{message}</p><div className={s.actions}>
      <button disabled={busy||!validCurrency||(!dirty&&!documentsUpdated&&record!==null)} className={button}>{draft.opted_in?(corrections?"Resubmit application":"Submit application"):"Save offer"}</button>
      <button type="button" className={s.secondary} disabled={busy} onClick={async()=>{
        if(dirty&&!window.confirm("Discard unsaved changes and reload the latest offer?"))return;
        setBusy(true);fail(null);try{const latest=await api.ownOffer(apiRoot);recordSet(latest);set(latest??blank);edit(false);say("Latest review status loaded.");}
        catch(e){fail(e);}finally{setBusy(false);}
      }}><RefreshCw size={16}/>Reload review status</button>
      {status==="ready_to_publish"&&!legacy&&<button disabled={dirty||busy} type="button" className={button} onClick={()=>save(true)}>Publish approved offer</button>}</div>
    <dialog ref={confirmation} className={s.dialog} aria-labelledby="confirm-offer" aria-describedby="confirm-detail">
      <h2 id="confirm-offer">Remove this offer from discovery?</h2><p id="confirm-detail">{draft.opted_in?"Saving these changes hides your published offer. It will return only after independent approval and you publish it again.":"Saving privately withdraws your published offer. It will not appear in teacher search."}</p>
      <div className={s.actions}><button type="button" autoFocus className={s.secondary} onClick={()=>confirmation.current?.close()}>Keep editing</button>
      <button type="button" className={button} onClick={()=>{confirmation.current?.close();void save(false);}}>{draft.opted_in?"Hide and submit for review":"Withdraw and save privately"}</button></div>
    </dialog></form>;
}
