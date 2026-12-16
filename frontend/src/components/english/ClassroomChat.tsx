"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useEffect,useRef,useState} from "react";
import {createPortal} from "react-dom";
import {MessageSquare,Send,X} from "lucide-react";
import api from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import s from "./ClassroomChat.module.css";
import {ComposerFiles,FileMessage,useUploads,type Shared} from "./LessonChatFiles";

type Row={id:string;sequence:number;mine:boolean;role:string;name:string|null;body:string;at:string;received:boolean;seen:boolean;attachments?:Shared[];room?:string};
type Batch={messages:Row[];received_through:number;more:boolean;timezone:string};

function Transcript({messages,zone,through,lesson}:{messages:Row[];zone:string;through:number;lesson:string}){
  return <ol aria-label="Lesson messages" className={s.list}>{messages.map(m=><li key={m.id} data-own={m.mine}>
    <strong>{m.name||m.role}</strong>{m.name&&<small> · {m.role}</small>}
    {m.body&&<p>{m.body}</p>}{m.attachments?.map(a=><FileMessage key={a.id} a={a} path={lesson+"/materials/"+m.room+"/files/"+a.id+"/"}/>)}<small><time dateTime={m.at}>{new Intl.DateTimeFormat("en",{timeZone:zone,month:"short",day:"numeric",hour:"numeric",minute:"2-digit",timeZoneName:"short"}).format(new Date(m.at))}</time>
    {m.mine&&(m.received||m.sequence<=through?" · Delivered":" · Sent")}</small></li>)}</ol>;
}

export default function ClassroomChat({host,endpoint,version=0,archive=false,device}:{host?:HTMLElement|null;endpoint:string;version?:number;archive?:boolean;device?:string}){
  const [open,setOpen]=useState(false),[messages,setMessages]=useState<Row[]>([]),[zone,setZone]=useState("UTC");
  const [resources,setResources]=useState(false);
  const [through,setThrough]=useState(0),[attempt,retry]=useState(0),[readError,setReadError]=useState<ReturnType<typeof friendlyError>|null>(null);
  const [loaded,setLoaded]=useState(false),[visible,setVisible]=useState(true);
  const [draft,edit]=useState(""),[sending,setSending]=useState(false),[error,setError]=useState("");
  const [seen,setSeen]=useState(0),cursor=useRef(0),receipt=useRef({seen:0,received:0});
  const uploads=useUploads(endpoint),[recording,setRecording]=useState(false);
  const lock=useRef(false),request=useRef<{client_id:string;body:string;attachments?:string[]}|null>(null);
  const failures=useRef(0);
  const launcher=useRef<HTMLButtonElement>(null),composer=useRef<HTMLTextAreaElement>(null),bottom=useRef<HTMLDivElement>(null);
  useEffect(()=>{const change=()=>setVisible(!document.hidden),resume=()=>{failures.current=0;retry(n=>n+1);};
    change();document.addEventListener("visibilitychange",change);window.addEventListener("online",resume);
    return ()=>{document.removeEventListener("visibilitychange",change);window.removeEventListener("online",resume);};},[]);
  useEffect(()=>{
    if(!readError){failures.current=0;return;}
    if(!readError.retryable||failures.current>=3)return;
    const timer=setTimeout(()=>retry(n=>n+1),1000*2**failures.current++);
    return ()=>clearTimeout(timer);
  },[readError]);
  useEffect(()=>{
    if(archive&&!open&&!resources)return;
    const ctl=new AbortController();
    async function load(){
      try{let more;
        do{
          const {data}=await api.get(endpoint,{params:{after:cursor.current},signal:ctl.signal});
          if(ctl.signal.aborted)return;
          const batch:Batch=data.data;
          setThrough(n=>Math.max(n,batch.received_through));setZone(batch.timezone||"UTC");
          if(batch.messages.length){cursor.current=batch.messages[batch.messages.length-1].sequence;
            setMessages(old=>old.concat(batch.messages));}
          more=batch.more;
        }while(more&&!ctl.signal.aborted);
        setLoaded(true);setReadError(null);
      }catch(e){if(!ctl.signal.aborted)setReadError(friendlyError(e));}
    }void load();return ()=>ctl.abort();
  },[archive,open,resources,endpoint,version,attempt]);
  const incoming=messages.filter(m=>!m.mine),last=incoming.at(-1)?.sequence??0;
  const unread=incoming.filter(m=>!m.seen&&m.sequence>seen).length;
  useEffect(()=>{
    const viewed=open&&visible;
    if(archive||!last||last<=receipt.current[viewed?"seen":"received"])return;
    let active=true;
    void api.post(endpoint,{through:last,viewed}).then(()=>{
      if(!active)return;receipt.current.received=last;
      if(viewed){receipt.current.seen=last;setSeen(last);}
    }).catch(e=>{if(active)setReadError(friendlyError(e));});
    return ()=>{active=false;};
  },[archive,endpoint,last,open,visible,attempt,version]);
  useEffect(()=>{if(open&&!archive)composer.current?.focus();},[open,archive]);
  useEffect(()=>{if(open&&bottom.current)bottom.current.parentElement?.scrollTo({top:bottom.current.parentElement.scrollHeight});},[open,messages.length]);
  useEffect(()=>{
    if(!archive)return;
    const follow=()=>{if(location.hash==="#shared-resources")setResources(true);};
    follow();window.addEventListener("hashchange",follow);return ()=>window.removeEventListener("hashchange",follow);
  },[archive]);
  function close(){setOpen(false);launcher.current?.focus();}
  async function send(){
    const body=draft.trim();if(lock.current||recording||(!body&&!uploads.items.length))return;
    lock.current=true;setSending(true);setError("");
    try{const ids=await uploads.ready();if(!ids){setError("Finish or retry the upload before sending.");return;}
      if(request.current?.body!==body||(request.current?.attachments||[]).join()!==ids.join())
        request.current={client_id:crypto.randomUUID(),body,...(ids.length?{attachments:ids}:{})};
      await api.post(endpoint,request.current);edit("");uploads.clear();request.current=null;retry(n=>n+1);}
    catch(e){setError(friendlyError(e).message);}
    finally{lock.current=false;setSending(false);}
  }
  const renderPanel=(element:React.ReactElement)=>!archive&&host?createPortal(element,host):element;
  return <><button type="button" ref={launcher} aria-label={archive?"Lesson chat history":"Chat"} title={archive?"Lesson chat history":"Classroom chat"} aria-expanded={open} onClick={()=>open?close():setOpen(true)}>
    <MessageSquare size={18}/><span>{archive?"Lesson chat history":"Chat"}</span>{!archive&&unread>0&&<b className={s.count}>{unread}</b>}</button>
    {archive&&<details id="shared-resources" className="my-3 border-y py-2" open={resources} onToggle={e=>setResources(e.currentTarget.open)}>
      <summary className="cursor-pointer font-semibold">Shared attachments</summary>
      {resources&&(readError?<p role="alert">{readError.message} {readError.retryable&&<button onClick={()=>retry(n=>n+1)}>Retry</button>}</p>:!loaded?<p role="status">Loading shared resources...</p>:
        messages.some(m=>m.attachments?.length)?<ul className="grid gap-3 py-2">{messages.flatMap(m=>(m.attachments??[]).map(a=>
          <li key={m.id+a.id}><FileMessage a={a} path={endpoint.replace(/chat\/$/,"files/"+a.id+"/")}/></li>))}</ul>:<p>No shared attachments were added.</p>)}
    </details>}
    {!archive&&<span className="sr-only" role="status">{!open&&unread>0?unread+" unread chat messages":""}</span>}
    {open&&renderPanel(<section className={archive?s.archive:s.panel} aria-label={archive?"Saved lesson chat":"Classroom chat"} onKeyDown={e=>{if(e.key==="Escape")close();}}>
      <header><h3>{archive?"Lesson chat history":"Classroom chat"}</h3><button type="button" aria-label="Close chat" onClick={close}><X size={18}/></button></header>
      <div className={s.history}><Transcript messages={messages} through={through} zone={zone} lesson={endpoint.split(/\/(?:classroom|materials)\//)[0]}/>
        {loaded&&!messages.length&&<p>No messages in this lesson yet.</p>}
        {!loaded&&!readError&&<p role="status">Loading messages...</p>}<div ref={bottom}/></div>
      {readError&&<p role="alert">{readError.message} {readError.retryable&&<button onClick={()=>retry(n=>n+1)}>Reload chat</button>}</p>}
      {!archive&&<form onDragOver={e=>{if(e.dataTransfer.types.includes("Files"))e.preventDefault();}} onDrop={e=>{e.preventDefault();if(!sending)uploads.add(Array.from(e.dataTransfer.files));}} onSubmit={e=>{e.preventDefault();void send();}}><RequiredFieldsKey/>
        <label><span>Message<FieldMark required={!uploads.items.length}/></span><textarea aria-required={!uploads.items.length} ref={composer} rows={2} maxLength={2000} value={draft} readOnly={sending} onChange={e=>{edit(e.target.value);setError("");}} onKeyDown={e=>{
          if(e.key==="Enter"&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void send();}
        }}/></label>{error&&<p role="alert">{error}</p>}
        <ComposerFiles u={uploads} busy={sending} device={device} onRecord={setRecording}/>
        <button type="submit" disabled={sending||recording||uploads.items.some(i=>i.phase==="uploading"||i.phase==="failed")||(!draft.trim()&&!uploads.items.length)}><Send size={16}/>{sending?"Sending...":error?"Retry message":"Send"}</button></form>}
    </section>)}</>;
}
