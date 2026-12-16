"use client";
import {MessageSquare} from "lucide-react";
import {useState,useRef,useEffect} from "react";
import {useQuery,useQueryClient} from "@tanstack/react-query";
import api from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import {FeedbackEntries,QuickFeedback,type Content} from "./FeedbackEntries";
import {useAuthStore} from "@/stores/auth.store";
import {FactualReport} from "./FactualReport";
import {Failure,button,queryPolicy,textLink} from "./Shell";

const groups:Record<string,Record<string,string>>={
  "Lesson summary":{topic:"Lesson topic",summary:"Lesson summary",objectives:"Learning objectives",topics:"Topics covered"},
  "Strengths and improvement":{strengths:"Learner strengths",improve:"Areas for improvement",feedback:"General feedback"},
  "Language observations":{vocabulary:"Vocabulary covered",grammar:"Grammar covered",speaking:"Speaking observations",listening:"Listening observations",reading:"Reading observations",writing:"Writing observations",pronunciation:"Pronunciation observations"},
  "Practice and next lesson":{practice:"Recommended practice",next_topic:"Suggested next lesson topic"}
};
type Publication={revision:string;timezone:string;content:Content;published_at:string;updated_at:string|null};
type Report={publication:Publication|null;token?:string|null;draft?:Content;can_write?:boolean;unpublished?:boolean};
function ReportText({content}:{content:Content}){
  return <>{Object.entries(groups).map(([name,fields])=>Object.keys(fields).some(k=>content[k])&&<section key={name} className="my-4">
<h3 className="font-semibold">{name}</h3><dl>{Object.entries(fields).map(([k,label])=>content[k]&&<div key={k} className="my-2"><dt className="text-sm text-slate-600">{label}</dt><dd className="whitespace-pre-wrap break-words">{String(content[k])}</dd></div>)}</dl></section>)}<FeedbackEntries value={content}/></>;
}
// Mounted only while the authorized published report itself is displayed.
function ViewedReceipt({me,endpoint,revision}:{me:string;endpoint:string;revision:string}){
  const qc=useQueryClient();
  const receipt=useQuery({queryKey:["feedback-viewed",me,endpoint,revision],staleTime:Infinity,retry:false,
    queryFn:async()=>{
      await api.post(endpoint+revision+"/viewed/");
      await Promise.all([qc.invalidateQueries({queryKey:["english-dashboard",me]}),
        qc.invalidateQueries({queryKey:["learning-progress",me,"feedback"]})]);
      return true;
    }});
  return receipt.isError?<p role="status">Your feedback is open, but its read status could not be saved. <button className={textLink} onClick={()=>void receipt.refetch()}>Retry</button></p>:null;
}
export function LessonFeedback({id,teacher,zone}:{id:string;teacher:boolean;zone?:string}){
  const me=useAuthStore(s=>s.user?.id),[open,setOpen]=useState(false);
  useEffect(()=>{function follow(){if(location.hash==="#feedback")setOpen(true);}follow();window.addEventListener("hashchange",follow);return()=>window.removeEventListener("hashchange",follow);},[]);
  const endpoint="/english/lessons/"+id+"/feedback/",key=["lesson-feedback",me,id],qc=useQueryClient();
  const q=useQuery({queryKey:key,queryFn:async({signal})=>(await api.get(endpoint,{signal})).data.data as Report,...queryPolicy,enabled:open&&!!me});
  return <><FactualReport id={id} zone={zone}/><details id="feedback" open={open} onToggle={e=>setOpen(e.currentTarget.open)} className="my-4 border-y py-3">
    <summary className="cursor-pointer py-2 font-semibold"><MessageSquare aria-hidden size={17} className="mr-2 inline text-primary"/>Teacher feedback</summary>
    {open&&(q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?<p role="status">Opening feedback...</p>:
      <><Editor key={String(me)+id} report={q.data} teacher={teacher} endpoint={endpoint} zone={zone} update={v=>qc.setQueryData(key,v)}/>
      {!teacher&&me&&q.data.publication&&<ViewedReceipt me={me} endpoint={endpoint} revision={q.data.publication.revision}/>}</>)}</details></>;
}
function Editor({report,teacher,endpoint,zone,update}:{report:Report;teacher:boolean;endpoint:string;zone?:string;update:(v:Report)=>void}){
  const [edit,setEdit]=useState(false),[preview,setPreview]=useState(false),[content,setContent]=useState<Content>({}),
    [base,setBase]=useState<string|null>(null),[busy,setBusy]=useState(""),[msg,tell]=useState("");
  const attempt=useRef({body:"",id:""}),lock=useRef(false);
  function start(){setContent(report.draft??{});setBase(report.token??null);setEdit(true);setPreview(false);tell("");}
  async function save(action:"draft"|"publish"){
    if(lock.current)return;
    if(action==="publish"){
      if(!(Object.values(content).some(v=>typeof v==="string"&&v.trim())||content.words?.length||content.corrections?.length||content.skills?.some(s=>s.assessment!=="Not assessed"||s.explanation?.trim()))){
        tell("Choose an assessment or add feedback before publishing.");return;
      }
      for(const [rows,required] of [[content.words,["word","definition","example"]],[content.corrections,["original","corrected","explanation"]]] as const){
        if(rows?.some(r=>required.some(k=>!r[k]?.trim()))){tell("Complete the fields marked required to publish, or remove the unfinished entry.");setPreview(false);return;}
      }
      if(!preview){setPreview(true);tell("Review the feedback below, then confirm publication.");return;}
    }
    const body=JSON.stringify([base,action,content]);
    if(body!==attempt.current.body)attempt.current={body,id:crypto.randomUUID()};
    lock.current=true;setBusy(action==="draft"?"Saving draft...":report.publication?"Updating...":"Publishing...");tell("");
    try{const {data}=await api.post(endpoint,{action,previous:base,content,request_id:attempt.current.id});
      update(data.data);setBase(data.data.token);tell(action==="draft"?"Draft saved.":report.publication?"Report updated.":"Report published.");
      if(action==="publish"){setEdit(false);setPreview(false);}
    }catch(e){tell(friendlyError(e).message);}finally{lock.current=false;setBusy("");}
  }
  const pub=report.publication;
  return <div className="my-3 space-y-3">
    {edit?<><a href="#automatic-lesson-report" className={textLink}>Review automatic lesson records</a>
      {preview?<><h3 className="font-semibold">Learner preview</h3><ReportText content={content}/></>:
      <fieldset disabled={!!busy}><QuickFeedback value={content} onChange={setContent}/></fieldset>}
      <div className="flex flex-wrap gap-2"><button className={button} disabled={!!busy} onClick={()=>void save("draft")}>Save draft</button>
        <button className={button} disabled={!!busy} onClick={()=>setPreview(!preview)}>{preview?"Continue editing":"Preview report"}</button>
        <button className={button} disabled={!!busy} onClick={()=>void save("publish")}>{pub?"Publish update":"Publish report"}</button></div></>:
      <>{pub?<><p>Published {new Date(pub.published_at).toLocaleString(undefined,{timeZone:zone??pub.timezone})}{pub.updated_at&&" · Updated "+new Date(pub.updated_at).toLocaleString(undefined,{timeZone:zone??pub.timezone})} {zone??pub.timezone}</p><ReportText content={pub.content}/></>:
      <p>{teacher&&report.unpublished?"Private draft saved.":"No teacher feedback has been published for this lesson yet."}</p>}
      {teacher&&report.can_write&&<button className={button} onClick={start}>{report.unpublished?"Continue private draft":pub?"Edit report":"Add personalized feedback"}</button>}</>}
    <p role="status">{busy||msg}</p></div>;
}
