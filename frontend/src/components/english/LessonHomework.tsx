"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {ClipboardList} from "lucide-react";
import {useState,useEffect,useRef} from "react";
import {useQuery,useQueryClient} from "@tanstack/react-query";
import api from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import {useAuthStore} from "@/stores/auth.store";
import {Failure,button,input,queryPolicy} from "./Shell";
import css from "./activities/Activities.module.css";
import {isAxiosError} from "axios";
import {ActivityEditor} from "./activities/ActivityEditor";
import {ActivitySheet} from "./activities/ActivitySheet";
import {type Activity,type Answer,type Definition,type Kind,empty,question} from "./activities/types";
import {ComposerFiles,FileMessage,useUploads,type Shared} from "./LessonChatFiles";

const categories:Record<string,[string,Kind]>={grammar:["Grammar practice","grammar"],vocabulary:["Vocabulary practice","flashcards"],quiz:["Interactive quiz","quiz"],reading:["Reading comprehension","reading"],writing:["Writing assignment","grammar"],speaking:["Speaking practice","speaking"],general:["General practice","grammar"]};
const label=(s:string)=>s.replaceAll("_"," ").replace(/^./,v=>v.toUpperCase());
const stamp=(s:string,zone:string)=>new Intl.DateTimeFormat("en",{dateStyle:"medium",timeStyle:"short",timeZone:zone}).format(new Date(s))+" · "+zone;
type Row={id:string;title:string;state:string;category:string;due:string|null;overdue:boolean};
type Event={id:string;action:string;at:string;submission:string|null;released?:boolean;answers?:Answer[];written?:string;files?:Shared[];grade?:Activity["grade"];feedback?:string;assessment?:string};
type Data=Row&{token:string;zone:string;definition:Definition;submission_format:string;guidance:string;editable:boolean;history:Event[];
  resources:(Shared&{room:string})[];work?:{answers?:Answer[];written?:string;files:Shared[]};review_draft?:{feedback?:string;assessment?:string}};
type List={can_assign:boolean;assignments:Row[];activities?:{id:string;definition:Definition}[];resources?:Shared[]};
function initial(category:string){const d=empty(categories[category][1]);if(["general","writing"].includes(category))d.content.questions=[{...question("short"),prompt:"Write your response."}];return d;}
export function LessonHomework({id,teacher}:{id:string;teacher:boolean}){
  const me=useAuthStore(s=>s.user?.id),qc=useQueryClient(),[open,show]=useState(false),[selected,select]=useState(""),[fresh,create]=useState(false),[receipt,confirm]=useState("");
  const path="/english/lessons/"+id+"/homework/",key=["lesson-homework",me,id],detail=[...key,selected];
  useEffect(()=>{const follow=()=>{const m=/^#homework(?:-([a-f0-9-]{36}))?$/.exec(location.hash);if(m){show(true);if(m[1]){select(m[1]);create(false);}document.getElementById("homework")?.scrollIntoView();}};
    follow();window.addEventListener("hashchange",follow);return()=>window.removeEventListener("hashchange",follow);},[]);
  const q=useQuery({queryKey:key,queryFn:async({signal})=>(await api.get(path,{signal,params:teacher?{author:1}:{}})).data.data as List,...queryPolicy,enabled:open&&!!me});
  const d=useQuery({queryKey:detail,queryFn:async({signal})=>(await api.get(path+selected+"/",{signal})).data.data as Data,...queryPolicy,enabled:open&&!!me&&!!selected&&!fresh,refetchOnWindowFocus:false});
  return <details id="homework" open={open} onToggle={e=>show(e.currentTarget.open)} className="my-4 border-y py-3"><summary className="cursor-pointer py-2 font-semibold"><ClipboardList aria-hidden size={17} className="mr-2 inline text-primary"/>Homework</summary>
    {open&&(q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?<p role="status">Opening homework...</p>:<>
      <p role="status">{receipt}</p><nav aria-label="Lesson homework assignments" className="my-3 flex flex-wrap gap-2">{q.data.assignments.map(a=><button className={button} key={a.id} aria-pressed={selected===a.id} onClick={()=>{confirm("");select(a.id);create(false);}}>{a.title||"Untitled assignment"} · {label(a.state)}{a.overdue?" · Overdue":""}</button>)}</nav>
      {!q.data.assignments.length&&<p>No homework has been assigned for this lesson.</p>}
      {q.data.can_assign&&<button className={button} onClick={()=>{confirm("");create(true);select(crypto.randomUUID());}}>New assignment</button>}
      {selected&&(d.isError&&!fresh?<Failure error={d.error} retry={d.refetch}/>:fresh||d.data?<Task key={selected+(fresh?"new":d.data?.token)} teacher={teacher}
        data={fresh?undefined:d.data} list={q.data} endpoint={path+selected+"/"} leave={()=>{select("");create(false);}} done={(v,op)=>{confirm(({draft:"Assignment draft saved.",assign:"Homework assigned.",save_work:"Unfinished work saved.",submit:"Homework submitted.",review:"Private review saved.",release:"Feedback released.",revision:"Revision requested."} as Record<string,string>)[op]);qc.setQueryData(detail,v);create(false);void qc.invalidateQueries({queryKey:key,exact:true});}}/>:<p role="status">Opening assignment...</p>)}</>)}</details>;
}
function Task({teacher,data:a,list,endpoint,leave,done}:{teacher:boolean;data?:Data;list:List;endpoint:string;leave:()=>void;done:(v:Data,op:string)=>void}){
  const [category,cat]=useState(a?.category??"grammar"),[def,defn]=useState<Definition>(a?.definition??initial("grammar")),[guide,guidance]=useState(a?.guidance??""),
    [format,fmt]=useState(a?.submission_format??"responses"),[due,dueAt]=useState(a?.due?new Date(a.due).toISOString().slice(0,16):""),
    [resources,setResources]=useState<string[]>(a?.resources.map(f=>f.id)??[]),[answers,answer]=useState<Answer[]>(a?.work?.answers??[]),
    [written,write]=useState(a?.work?.written??""),[keep,setKeep]=useState(a?.work?.files??[]),[feedback,comment]=useState(a?.review_draft?.feedback??""),
    [assessment,assess]=useState(a?.review_draft?.assessment??""),[busy,pending]=useState(""),[error,fail]=useState(""),[recording,record]=useState(false);
  const [original]=useState(def),[issues,mark]=useState<Record<string,string>>({});
  const locked=useRef(false),attempt=useRef({body:"",id:""}),uploads=useUploads(endpoint);
  async function act(op:string,payload:object){
    if(locked.current)return;locked.current=true;pending(op);fail("");mark({});
    try{
      if(op==="submit"||op==="save_work"){
        const ids=await uploads.ready();if(!ids){fail("Finish or retry the upload before saving.");return;}
        payload={...payload,files:[...keep.map(f=>f.id),...ids]};
      }
      const body=JSON.stringify([a?.token,op,payload]);if(body!==attempt.current.body)attempt.current={body,id:crypto.randomUUID()};
      const result=await api.post(endpoint,{previous:a?.token??null,action:op,request_id:attempt.current.id,payload});
      done(result.data.data,op);
    }catch(e){const fields=isAxiosError(e)?e.response?.data?.errors?.fields:null;
      if(fields&&typeof fields==="object")mark(Object.fromEntries(Object.entries(fields).filter((p):p is [string,string]=>typeof p[1]==="string")));
      fail(friendlyError(e).message);}finally{locked.current=false;pending("");}
  }
  const author=teacher&&(!a||a.state==="draft")&&(!a||a.editable);
  const learner=!!a&&!teacher&&a.editable&&["assigned","in_progress","revision_requested"].includes(a.state);
  const spec=(definition:Definition)=>({definition,category,guidance:guide,submission_format:format,due:due?new Date(due+"Z").toISOString():null,resources});
  const base:Activity={...def,id:a?.id??"",revision:1,page:1,state:"active",response:null,released:false,reviewed:false};
  const files=endpoint+"files/";
  const transferring=uploads.items.some(i=>i.phase==="queued"||i.phase==="uploading");
  return <section aria-label="Homework assignment" className="my-4 space-y-4 border-t py-4">
    <h3 className="text-lg font-semibold">{a?.title||"Prepare homework"}</h3><RequiredFieldsKey/>{a&&<p>{label(a.state)}{a.overdue?" · Overdue":""}{a.due?" · Due "+stamp(a.due,a.zone):""}</p>}
    {author?<><div className="grid gap-3 sm:grid-cols-2">
      <label><span>Assignment type<FieldMark required={true}/></span><select aria-required={true} className={input} value={category} onChange={e=>{cat(e.target.value);defn(initial(e.target.value));fmt(e.target.value==="speaking"?"voice":"responses");}}>{Object.entries(categories).map(([k,[v]])=><option key={k} value={k}>{v}</option>)}</select></label>
      <label><span>Reuse classroom activity<FieldMark required={false}/></span><select aria-required={false} className={input} defaultValue="" onChange={e=>{const source=list.activities?.find(i=>i.id===e.target.value)?.definition;if(source){cat(Object.keys(categories).find(k=>categories[k][1]===source.kind)??"grammar");fmt(source.kind==="speaking"?"voice":"responses");defn(structuredClone(source));}}}><option value="">Choose a completed activity</option>{list.activities?.map(i=><option key={i.id} value={i.id}>{i.definition.title}</option>)}</select></label>
      <label><span>Deadline (UTC, optional)<FieldMark required={false}/></span><input aria-required={false} type="datetime-local" className={input} value={due} onChange={e=>dueAt(e.target.value)}/></label>
      <label><span>Submission format<FieldMark required={false}/></span><select aria-required={false} className={input} value={format} onChange={e=>fmt(e.target.value)}>{["responses","written","file","voice","video"].map(k=><option key={k} value={k}>{label(k)}</option>)}</select></label></div>
      <label><span>Teacher guidance<FieldMark required={false}/></span><textarea aria-required={false} className={input} maxLength={1500} value={guide} onChange={e=>guidance(e.target.value)}/></label>
      {!!list.resources?.length&&<details><summary>Supporting resources</summary>{list.resources.map(f=><label key={f.id} className="block"><input type="checkbox" checked={resources.includes(f.id)} onChange={e=>setResources(e.target.checked?[...resources,f.id]:resources.filter(x=>x!==f.id))}/> {f.name}</label>)}</details>}
      <div className={css.panel} data-homework-editor><ActivityEditor homework reuse={a?undefined:v=>{cat(Object.keys(categories).find(k=>categories[k][1]===v.kind)??"grammar");fmt(v.kind==="speaking"?"voice":"responses");defn(v)}} initial={original} d={def} set={defn} busy={!!busy} issues={issues} retry={null} cancel={leave} save={(v,assign)=>void act(assign?"assign":"draft",spec(v))}/></div></>:
      a&&<><p>{a.guidance}</p><p>Submission format: {label(a.submission_format)}</p>{a.resources.map(f=><FileMessage key={f.id} a={f} path={endpoint.split("/homework/")[0]+"/materials/"+f.room+"/files/"+f.id+"/"}/>)}
        {learner?<><label><span>Additional written response<FieldMark required={a.submission_format === "written" && !answers.some(Boolean)}/></span><textarea aria-required={a.submission_format === "written" && !answers.some(Boolean)} className={input} maxLength={12000} value={written} onChange={e=>write(e.target.value)}/></label>
          {keep.map(f=><div key={f.id}><FileMessage a={f} path={files+f.id+"/"}/><button onClick={()=>setKeep(keep.filter(k=>k!==f))}>Remove {f.name}</button></div>)}
          <ComposerFiles u={uploads} busy={!!busy} onRecord={record}/>
          <ActivitySheet homework a={base} teacher={false} files={files} media={[]} answers={answers} attachment="" busy={!!busy||recording||transferring} retry={!!error} setAnswers={answer} setAttachment={()=>{}} submit={()=>void act("submit",{answers,written})}/>
          <button className={button} disabled={!!busy||recording||transferring} onClick={()=>void act("save_work",{answers,written})}>Save unfinished work</button></>:
          <p>{def.instructions}</p>}
        {a.history.map((e,i)=><section key={e.id} className="my-3 border-l-2 pl-3"><h4 className="font-medium">{e.action==="revision"?"Revision requested":e.action==="release"?"Feedback released":e.action==="resubmit"?"Revised submission":"Submission"} · {stamp(e.at,a.zone)}</h4>
          {e.answers&&<><ActivitySheet homework archive a={{...base,state:"completed",released:!!e.released,grade:e.grade,response:{answers:e.answers,media:null},
            content:e.grade?def.content:{...def.content,questions:def.content.questions?.map(({kind,prompt,choices})=>({kind,prompt,choices}))}}} teacher={teacher} files={files} media={[]} answers={[]} attachment="" busy={false} retry={false} setAnswers={()=>{}} setAttachment={()=>{}} submit={()=>{}}/>
            <p className="whitespace-pre-wrap">{e.written}</p>{e.files?.map(f=><FileMessage a={f} key={f.id} path={files+f.id+"/"}/>)}</>}
          {e.feedback&&<p className="whitespace-pre-wrap">{e.feedback}</p>}{e.assessment&&<p>{e.assessment}</p>}<span className="sr-only">History entry {i+1}</span></section>)}
        {teacher&&a.editable&&["submitted","under_review","reviewed"].includes(a.state)&&<fieldset disabled={!!busy} className="grid gap-2"><legend>Teacher review</legend>
          <label><span>Feedback for release or revision<FieldMark required={true}/></span><textarea aria-required={true} className={input} value={feedback} maxLength={2500} onChange={e=>comment(e.target.value)}/></label>
          <label><span>Qualitative assessment<FieldMark required={false}/></span><select aria-required={false} className={input} value={assessment} onChange={e=>assess(e.target.value)}>{["","Strength demonstrated","Developing","Needs more practice","Not assessed"].map(k=><option key={k} value={k}>{k||"Choose an assessment (optional)"}</option>)}</select></label>
          <div className="flex flex-wrap gap-2">{(a.state==="reviewed"?["revision"]:["review","release","revision"]).map(k=><button className={button} key={k} onClick={()=>void act(k,{feedback,assessment})}>{k==="review"?"Save private review":k==="release"?"Release feedback":"Request revision"}</button>)}</div></fieldset>}</>}
    {busy&&<p role="status">Saving...</p>}{error&&<p role="alert">{error}</p>}</section>;
}
