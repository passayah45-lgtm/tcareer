"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useCallback,useEffect,useRef,useState} from "react";
import {createPortal} from "react-dom";
import {ArrowDown,ArrowUp,BookOpenCheck,X} from "lucide-react";
import api from "@/lib/api/client";
import {isAxiosError} from "axios";
import {friendlyError} from "@/lib/api/friendly-error";
import {ActivityEditor} from "./ActivityEditor";
import {ActivitySheet} from "./ActivitySheet";
import {empty,kinds,type Activity,type Answer,type Definition,type EditorDraft,type Kind,type Snapshot} from "./types";
import css from "./Activities.module.css";

type Props={onShow?:()=>void;endpoint:string;teacher:boolean;host?:HTMLElement|null;archive?:boolean;version?:number;chatVersion?:number;
  editor?:EditorDraft|null;setEditor?:(draft:EditorDraft|null)=>void};
export default function ClassroomActivities({onShow,endpoint,teacher,host,archive=false,version=0,chatVersion=0,editor,setEditor}:Props){
  const [snapshot,set]=useState<Snapshot>(),[open,show]=useState(archive),[selected,select]=useState(""),[newKind,kind]=useState<Kind>("flashcards");
  const edit=(draft:EditorDraft|null)=>setEditor?.(draft);
  const [drafts,draft]=useState<Record<string,{answers:Answer[];attachment:string}>>({}),[feedback,comment]=useState<Record<string,string>>({});
  const [busy,working]=useState(false),[error,fail]=useState(""),[failedSubmission,retrySubmission]=useState("");
  const [issues,mark]=useState<Record<string,string>>({}),[status,report]=useState("");
  const [retryAction,setRetryAction]=useState<"save"|"start"|null>(null);
  const [readError,unavailable]=useState<ReturnType<typeof friendlyError>>(),[attempt,retry]=useState(0);
  const locked=useRef(false),lastActive=useRef(""),alive=useRef(false),trigger=useRef<HTMLButtonElement>(null);
  const receive=useCallback((s:Snapshot)=>set(old=>!old||s.version>=old.version?s:old),[]);
  const speaking=snapshot?.activities.some(a=>a.kind==="speaking"&&a.state==="active")&&!teacher;
  const refreshMedia=speaking?chatVersion:0;
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  useEffect(()=>{const c=new AbortController();
    api.get(endpoint,{signal:c.signal}).then(({data})=>{if(!c.signal.aborted){receive(data.data);unavailable(undefined);}})
      .catch(e=>{if(!c.signal.aborted)unavailable(friendlyError(e));});
    return()=>c.abort();
  },[endpoint,version,attempt,refreshMedia,receive]);
  const active=snapshot?.activities.find(a=>a.state==="active")?.id??"";
  useEffect(()=>{if(active!==lastActive.current){lastActive.current=active;
    if(active&&!archive)queueMicrotask(()=>{if(alive.current){show(true);select(active);}});}
  },[active,archive]);
  async function act(action:string,payload:Record<string,unknown>,done?:(s:Snapshot)=>void){
    if(locked.current)return;
    locked.current=true;working(true);fail("");if(action==="submit")retrySubmission("");
    try{const {data}=await api.post(endpoint,{action,...payload});if(alive.current){receive(data.data);done?.(data.data);}}
    catch(e){
      if(!alive.current)return;
      if(action==="submit"){
        // A lost HTTP response does not mean the database rejected the submission.
        try{
          const {data}=await api.get(endpoint);
          if(!alive.current)return;
          const current:Snapshot=data.data,record=current.activities.find(x=>x.id===payload.id);
          receive(current);
          if(record?.response&&JSON.stringify(record.response.answers)===JSON.stringify(payload.answers)
            &&(record.response.media?.id??null)===(payload.attachment??null))return;
        }catch{/* Keep the draft until an authoritative receipt is available. */}
      }
      if(alive.current){const issue=friendlyError(e);fail(issue.message);
        if(action==="submit"&&issue.retryable)retrySubmission(String(payload.id));
        retry(v=>v+1);}
    }
    finally{locked.current=false;if(alive.current)working(false);}
  }
  const rows=snapshot?.activities??[],a=rows.find(x=>x.id===selected),stored=a?drafts[a.id]:undefined;
  const files=endpoint.split(archive?"/materials/":"/classroom/")[0]+"/materials/"+snapshot?.room+"/files/";
  const target=a?{id:a.id,revision:a.revision}:{};
  function close(){show(false);trigger.current?.focus();}
  function editing(source?:Activity){
    const initial=source?{title:source.title,kind:source.kind,instructions:source.instructions,reveal:source.reveal,content:source.content}:empty(newKind);
    edit({source,initial,value:initial,client:crypto.randomUUID()});fail("");mark({});report("");setRetryAction(null);
  }
  async function author(definition:Definition,start:boolean,existing?:Activity,returnToActive=false){
    if(locked.current||(!editor&&!existing))return;
    locked.current=true;working(true);fail("");mark({});setRetryAction(null);
    let row=existing??editor?.source;
    let activating=!!existing;
    try{
      if(!existing&&editor&&(!start||!row||JSON.stringify(definition)!==JSON.stringify(editor.initial))){
        report("Saving draft...");
        const {data}=await api.post(endpoint,row?{action:"edit",id:row.id,revision:row.revision,definition}:
          {action:"create",client_id:editor.client,definition});
        if(!alive.current)return;
        const saved=data.data as Snapshot & {saved_id:string};
        receive(saved);row=saved.activities.find(x=>x.id===saved.saved_id);
        if(!row)throw new Error("Missing activity receipt");
        select(row.id);edit({...editor,source:row,initial:definition,value:definition});report("Draft saved.");
      }
      if(start&&row){
        activating=true;report("Starting activity...");
        const {data}=await api.post(endpoint,{action:"start",id:row.id,revision:row.revision});
        if(!alive.current)return;
        receive(data.data);select(row.id);report("Activity started.");
      }
      edit(null);if(returnToActive&&active)select(active);
    }catch(e){
      if(!alive.current)return;
      // A lost activation receipt must not start a different activity on retry.
      if(activating&&row){
        try{
          const {data}=await api.get(endpoint);if(!alive.current)return;
          const s:Snapshot=data.data;receive(s);
          if(s.activities.some(x=>x.id===row?.id&&x.state==="active")){
            edit(null);select(row.id);report("Activity started.");return;
          }
        }catch{/* Keep the editor until the server confirms the result. */}
      }
      if(!alive.current)return;
      const fields=isAxiosError(e)?e.response?.data?.errors?.fields:undefined;
      if(fields&&Object.values(fields).some(v=>typeof v==="string")){
        if(existing)editing(existing);
        mark(Object.fromEntries(Object.entries(fields).filter((entry):entry is [string,string]=>typeof entry[1]==="string")));
        report(activating?"Draft saved. Complete the marked fields before starting.":"Check the marked fields.");
      }else{
        const err=friendlyError(e);
        report(activating?"Your draft is saved.":"");
        fail(err.retryable?(activating?"Unable to start. Retry.":"Unable to save. Retry."):err.message);
        if(err.retryable)setRetryAction(start?"start":"save");
      }
    }finally{locked.current=false;if(alive.current)working(false);}
  }
  const body=<section className={css.panel} aria-label={archive?"Saved activities":"Lesson activities"}><RequiredFieldsKey/>
    <header><h2>{archive?"Saved activities":"Lesson activities"}</h2>{!archive&&<button type="button" aria-label="Close activities" onClick={close}><X size={18}/></button>}</header>
    {readError&&<p role="alert">{readError.message} {readError.retryable&&<button onClick={()=>retry(n=>n+1)}>Reload activities</button>}</p>}
    {!snapshot&&!readError&&<p role="status">Opening activities...</p>}
    {error&&<p role="alert">{error}</p>}
    {status&&<p role="status">{status}</p>}
    {teacher&&!archive&&active&&(editor||selected!==active)&&<button disabled={busy} onClick={()=>editor?void author(editor.value,false,undefined,true):select(active)}>{editor?"Save draft and return to live activity":"Return to live activity"}</button>}
    {snapshot&&(!editor?<><nav aria-label="Activity library">{rows.map(x=><button type="button" key={x.id} aria-pressed={a?.id===x.id}
      onClick={()=>{select(x.id);fail("");report("");}}>{x.title||"Untitled activity"} <small>{x.state==="active"?"Live":x.state==="draft"?"Draft":"Ended"}</small></button>)}</nav>
      {!rows.length&&<p>{archive?"No completed activities for this session.":teacher?"No activities prepared yet.":"Your teacher has not started an activity yet."}</p>}
      {teacher&&!archive&&<div className={css.actions}><label><span>Activity type<FieldMark required={true}/></span><select aria-required={true} name="activityKind" value={newKind} onChange={e=>kind(e.target.value as Kind)}>{Object.entries(kinds).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
        <button onClick={()=>editing()}>Add activity</button></div>}
      {a&&<><ActivitySheet key={a.id} a={a} teacher={teacher} archive={archive} files={files} media={snapshot.media}
        busy={busy} retry={failedSubmission===a.id} answers={stored?.answers??[]} attachment={stored?.attachment??""}
        setAnswers={answers=>draft(x=>({...x,[a.id]:{answers,attachment:x[a.id]?.attachment??""}}))}
        setAttachment={attachment=>draft(x=>({...x,[a.id]:{attachment,answers:x[a.id]?.answers??[]}}))}
        submit={()=>void act("submit",{...target,answers:stored?.answers??[],attachment:stored?.attachment||null})}/>
        {teacher&&!archive&&<fieldset disabled={busy}><legend>Teacher controls</legend>
          {a.state==="draft"&&<footer><button onClick={()=>editing(a)}>Edit draft</button>
            <button aria-label="Move earlier" disabled={rows[0]===a} onClick={()=>void act("up",target)}><ArrowUp size={16}/></button>
            <button aria-label="Move later" disabled={rows.at(-1)===a} onClick={()=>void act("down",target)}><ArrowDown size={16}/></button>
            <button disabled={!!active} onClick={()=>void author(a,true,a)}>{retryAction==="start"?"Retry start":"Start activity"}</button></footer>}
          {a.state==="active"&&<button onClick={()=>void act("end",target)}>End activity</button>}
          {a.state==="completed"&&a.content.questions&&!a.released&&<button onClick={()=>void act("release",target)}>Release answers</button>}
          {a.response&&<><label><span>Written feedback<FieldMark required={false}/></span><textarea aria-required={false} name="feedback" maxLength={2400} value={feedback[a.id]??a.feedback??""} onChange={e=>comment({...feedback,[a.id]:e.target.value})}/></label>
            <footer><button disabled={!feedback[a.id]?.trim()} onClick={()=>void act("feedback",{...target,text:feedback[a.id]},()=>comment(x=>{const n={...x};delete n[a.id];return n;}))}>Save private feedback</button>
            <button disabled={!a.feedback||feedback[a.id]!==undefined} onClick={()=>void act("share_feedback",target)}>Release feedback</button></footer></>}
        </fieldset>}</>}
    </>:<ActivityEditor reuse={editor.source?undefined:value=>edit({...editor,value})} initial={editor.initial} d={editor.value} set={value=>edit({...editor,value})} busy={busy} issues={issues} retry={retryAction}
      cancel={()=>{edit(null);fail("");report("");mark({});}} save={(d,start)=>void author(d,start)}/>)}
  </section>;
  if(archive)return body;
  return <><button ref={trigger} title="Activities" aria-label="Activities" aria-expanded={open} onClick={()=>{if(!open)onShow?.();show(!open);}}><BookOpenCheck size={18}/><span>Activities</span></button>
    {host&&(open||editor)&&createPortal(<div hidden={!open}>{body}</div>,host)}</>;
}
