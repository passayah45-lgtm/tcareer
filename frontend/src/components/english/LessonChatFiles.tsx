"use client";
import {useEffect,useRef,useState} from "react";
import {Download,Eye,FileText,Mic,Paperclip,Play,RotateCw,Square,X} from "lucide-react";
import api from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import s from "./ClassroomChat.module.css";

export type Shared={id:string;name:string;type:string;size:number;duration_ms:number|null;pages:number|null};
type Item={key:string;file:File;voice:boolean;phase:"local"|"queued"|"uploading"|"ready"|"failed";progress:number;id?:string;error?:string;duration?:number};
const accept=".pdf,.png,.jpg,.jpeg,.docx,.pptx,.xlsx,.txt,.mp4,.webm";
const size=(n:number)=>n<1048576?Math.max(1,Math.ceil(n/1024))+" KB":(n/1048576).toFixed(1)+" MB";
const clock=(secs:number)=>Math.floor(secs/60)+":"+String(Math.floor(secs)%60).padStart(2,"0");
function useLocalUrl(blob?:Blob){
  const [handle,set]=useState<{blob:Blob;url:string}>();
  useEffect(()=>{if(!blob)return;let active=true;const url=URL.createObjectURL(blob);
    queueMicrotask(()=>{if(active)set({blob,url});});
    return()=>{active=false;URL.revokeObjectURL(url);};},[blob]);
  return handle&&handle.blob===blob?handle.url:"";
}
export function useUploads(endpoint:string){
  const [items,set]=useState<Item[]>([]),current=useRef<Item[]>([]),[notice,notify]=useState("");
  const controllers=useRef(new Map<string,AbortController>());
  const videos=useRef<Promise<unknown>>(Promise.resolve()),queued=useRef(new Set<string>());
  function change(next:Item[]){current.current=next;set(next);}
  function patch(key:string,values:Partial<Item>){change(current.current.map(i=>i.key===key?{...i,...values}:i));}
  useEffect(()=>{const jobs=controllers.current,waiting=queued.current;return()=>{waiting.clear();jobs.forEach(c=>c.abort());jobs.clear();};},[endpoint]);
  async function transfer(item:Item){
    if(controllers.current.has(item.key))return;
    const c=new AbortController();controllers.current.set(item.key,c);patch(item.key,{phase:"uploading",progress:0,error:""});
    try{
      const form=new FormData();form.append("file",item.file);form.append("client_id",item.key);form.append("kind",item.voice?"voice":"file");
      const {data}=await api.post(endpoint+"uploads/",form,{signal:c.signal,timeout:90000,headers:{"Content-Type":"multipart/form-data"},
        onUploadProgress:e=>{if(!c.signal.aborted)patch(item.key,{progress:Math.min(99,Math.round(100*e.loaded/(e.total||item.file.size)))});}});
      if(c.signal.aborted)return;
      patch(item.key,{id:data.data.id,phase:"ready",progress:100,duration:data.data.duration_ms});return data.data.id as string;
    }catch(e){if(!c.signal.aborted)patch(item.key,{phase:"failed",error:friendlyError(e).message});}
    finally{controllers.current.delete(item.key);}
  }
  function upload(item:Item){
    if(item.voice||!(/\.(mp4|webm)$/i.test(item.file.name)))return transfer(item);
    if(queued.current.has(item.key)||controllers.current.has(item.key))return Promise.resolve(undefined);
    queued.current.add(item.key);patch(item.key,{phase:"queued"});
    const next=videos.current.then(()=>queued.current.delete(item.key)?transfer(item):undefined);
    videos.current=next.catch(()=>{});return next;
  }
  function add(files:File[],voice=false){
    notify("");
    for(const file of files){
      if(current.current.length>=5){notify("Choose up to five files per message.");break;}
      const video=!voice&&/\.(mp4|webm)$/i.test(file.name);
      if(!file.size||file.size>(voice?5:video?50:25)*1024**2||(!voice&&!accept.split(",").includes("."+file.name.split(".").pop()?.toLowerCase()))){
        notify("Choose a supported file within the upload limit.");continue;}
      const item:Item={key:crypto.randomUUID(),file,voice,progress:0,phase:"local"};change([...current.current,item]);
      if(!voice)void upload(item);
    }
  }
  function remove(i:Item){queued.current.delete(i.key);controllers.current.get(i.key)?.abort();change(current.current.filter(v=>v.key!==i.key));
    if(i.phase!=="local")void api.delete(endpoint+"uploads/"+i.key+"/").catch(()=>{});}
  async function ready(){
    const ids:string[]=[];
    for(const i of [...current.current]){
      const id=i.id||(i.voice&&i.phase==="local"?await upload(i):undefined);
      if(!id||!current.current.some(x=>x.key===i.key))return null;ids.push(id);
    }return ids;
  }
  return {items,notice,add,remove,upload,ready,clear:()=>change([])};
}
type Uploads=ReturnType<typeof useUploads>;
function exclusivePlayback(active:HTMLAudioElement){
  document.querySelectorAll<HTMLAudioElement>("audio[data-chat-voice]").forEach(a=>{if(a!==active)a.pause();});
}
function LocalAudio({file}:{file:File}){const url=useLocalUrl(file);return url?<audio aria-label="Review voice recording" controls src={url} data-chat-voice onPlay={e=>exclusivePlayback(e.currentTarget)}/>:null;}

function Recorder({done,close,device,practice=false}:{done:(f:File)=>void;close:()=>void;device?:string;practice?:boolean}){
  const [state,set]=useState<"idle"|"asking"|"recording">("idle"),[secs,tick]=useState(0),[error,fail]=useState("");
  const live=useRef(true),rec=useRef<MediaRecorder|null>(null),stream=useRef<MediaStream|null>(null),timer=useRef<ReturnType<typeof setInterval>>();
  function release(){clearInterval(timer.current);stream.current?.getTracks().forEach(t=>t.stop());stream.current=null;}
  useEffect(()=>{live.current=true;return()=>{live.current=false;if(rec.current?.state==="recording")rec.current.stop();release();};},[]);
  async function record(){
    if(state!=="idle")return;set("asking");fail("");
    try{
      const mime=["audio/webm;codecs=opus","audio/ogg;codecs=opus"].find(v=>window.MediaRecorder?.isTypeSupported(v));
      if(!mime){fail(practice?"Voice recording is unavailable in this browser. You can still write a reflection.":"This browser cannot record voice messages. You can still send text or files.");set("idle");return;}
      const input=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,...(device?{deviceId:{ideal:device}}:{})},video:false});
      if(!live.current){input.getTracks().forEach(t=>t.stop());return;}
      stream.current=input;const r=new MediaRecorder(input,{mimeType:mime,audioBitsPerSecond:48000});rec.current=r;
      const chunks:Blob[]=[];let broken=false;
      r.ondataavailable=e=>{if(e.data.size)chunks.push(e.data);};
      r.onerror=()=>{broken=true;release();if(live.current){fail("Recording stopped. Check your microphone and try again.");set("idle");}};
      r.onstop=()=>{release();if(!live.current||broken)return;
        if(!chunks.length){fail("No audio was recorded. Try again.");set("idle");return;}
        done(new File(chunks,mime.includes("ogg")?"Voice message.ogg":"Voice message.webm",{type:mime}));};
      r.start(250);const start=performance.now();tick(0);set("recording");
      timer.current=setInterval(()=>{const elapsed=(performance.now()-start)/1000;tick(Math.floor(elapsed));
        if(elapsed>=119.5&&r.state==="recording")r.stop();},100);
    }catch{release();if(live.current){set("idle");fail(practice?"Microphone unavailable. Check your microphone permission or continue with a written reflection.":"Microphone unavailable. Check permission or use text chat. Your live microphone was not changed.");}}
  }
  return <div className={s.recorder} aria-label="Voice recorder"><strong>{state==="recording"?"Recording "+clock(secs):practice?"Private voice practice":"Voice message"}</strong>
    {state==="recording"?<button type="button" onClick={()=>rec.current?.stop()}><Square size={16}/>Stop recording</button>:
    <button type="button" disabled={state==="asking"} onClick={()=>void record()}><Mic size={16}/>Start recording</button>}
    <button type="button" onClick={close}>Discard</button>{error&&<p role="alert">{error}</p>}</div>;
}
export function PrivateRehearsal(){
  const [open,setOpen]=useState(false),[file,setFile]=useState<File>();
  return <section className="grid justify-items-start gap-2 border-y border-border py-4"><h3 className="flex items-center gap-2 font-semibold"><Mic size={17} aria-hidden/>Voice rehearsal <small>(optional)</small></h3><p className="text-sm text-muted-foreground">Audio stays in this tab and is not submitted or graded.</p>
    {open?<Recorder practice close={()=>setOpen(false)} done={f=>{setFile(f);setOpen(false)}}/>:
    <button className="btn-base btn-secondary" type="button" onClick={()=>setOpen(true)}><Mic size={16} aria-hidden/>Prepare voice rehearsal</button>}
    {file&&<><LocalAudio file={file}/><button className="btn-base btn-secondary" type="button" onClick={()=>setFile(undefined)}>Discard recording</button></>}</section>
}
export function ComposerFiles({u,busy,device,onRecord}:{u:Uploads;busy:boolean;device?:string;onRecord:(b:boolean)=>void}){
  const input=useRef<HTMLInputElement>(null),[record,set]=useState(false);
  useEffect(()=>{onRecord(record);return()=>onRecord(false);},[onRecord,record]);
  return <><div className={s.tools}>
    <input type="file" multiple hidden ref={input} accept={accept} aria-label="Choose lesson files" onChange={e=>{u.add(Array.from(e.target.files||[]));e.target.value="";}}/>
    <button type="button" title="Attach files" aria-label="Attach files" disabled={busy||u.items.length>=5} onClick={()=>input.current?.click()}><Paperclip size={19}/></button>
    <button type="button" title="Record voice message" aria-label="Record voice message" aria-expanded={record} disabled={busy||u.items.length>=5} onClick={()=>set(!record)}><Mic size={19}/></button></div>
    {record&&<Recorder device={device} close={()=>set(false)} done={f=>{u.add([f],true);set(false);}}/>}
    {u.items.map(i=><div key={i.key} className={s.attachment}><strong>{i.file.name}</strong><small>{i.file.name.split(".").at(-1)?.toUpperCase()} · {size(i.file.size)}{i.duration?" · "+clock(Math.ceil(i.duration/1000)):""}</small>
      {i.voice&&<LocalAudio file={i.file}/>}
      {i.phase==="uploading"&&<progress aria-label={"Uploading "+i.file.name} max={100} value={i.progress}/>}
      <small role="status">{i.phase==="ready"?"Ready to send":i.phase==="queued"?"Waiting to upload":i.phase==="local"?"Review before sending":i.phase==="uploading"?i.progress>=99?"Checking file...":i.progress+"% uploaded":i.error}</small>
      {i.phase==="failed"&&<button type="button" onClick={()=>void u.upload(i)}><RotateCw size={15}/>Retry upload</button>}
      <button type="button" disabled={busy&&i.phase!=="uploading"} aria-label={(i.phase==="uploading"?"Cancel upload: ":"Discard: ")+i.file.name} onClick={()=>u.remove(i)}><X size={15}/>{i.phase==="uploading"?"Cancel":"Discard"}</button></div>)}
    {u.notice&&<p role="alert">{u.notice}</p>}</>;
}

export function FileMessage({a,path}:{a:Shared;path:string}){
  const video=a.type.startsWith("video/");
  const [blob,setBlob]=useState<Blob>(),url=useLocalUrl(blob),[page,setPage]=useState(1),[busy,setBusy]=useState(false),[err,fail]=useState("");
  const job=useRef<AbortController|null>(null);
  useEffect(()=>()=>job.current?.abort(),[]);
  async function get(download=false,n=1){
    job.current?.abort();const c=new AbortController();job.current=c;setBusy(true);fail("");
    try{
      const {data}=await api.get<Blob>(path,{responseType:"blob",params:!download&&a.pages?{page:n}:undefined,signal:c.signal});
      if(c.signal.aborted)return;
      if(download){const href=URL.createObjectURL(data),link=document.createElement("a");link.href=href;link.download=a.name;link.click();setTimeout(()=>URL.revokeObjectURL(href),1000);}
      else{setBlob(data);setPage(n);}
    }catch(e){if(!c.signal.aborted)fail(friendlyError(e).message);}
    finally{if(!c.signal.aborted)setBusy(false);}
  }
  return <div className={s.attachment}><strong><FileText size={16}/> {a.name}</strong><small>{a.duration_ms?clock(Math.ceil(a.duration_ms/1000))+" · "+(video?a.type.split("/")[1].toUpperCase():"Opus"):a.name.split(".").at(-1)?.toUpperCase()} · {size(a.size)}</small>
    <div className={s.tools}>{(a.duration_ms||a.pages||a.type.startsWith("image/"))&&
      <button type="button" disabled={busy} onClick={()=>url?setBlob(undefined):void get()}>{a.duration_ms?<Play size={15}/>:<Eye size={15}/>}
        {url?"Close preview":video?"Open video":a.duration_ms?"Open voice message":"Preview"}</button>}
      <button type="button" disabled={busy} onClick={()=>void get(true)}><Download size={15}/>Download</button></div>
    {busy&&<small role="status">Loading file...</small>}{err&&<small role="alert">{err}</small>}
    {url&&(video?<video controls playsInline preload="metadata" aria-label={a.name+" playback"} src={url}
      onError={()=>fail("This video cannot play in this browser. Download the file to view it.")}/>:
      a.duration_ms?<audio controls preload="metadata" aria-label="Voice message playback" src={url} onPlay={e=>exclusivePlayback(e.currentTarget)} data-chat-voice/>:
      <><picture><img alt={a.name+(a.pages?" page "+page:"")} src={url}/></picture>
      {a.pages&&a.pages>1&&<div className={s.tools}><button type="button" disabled={busy||page===1} onClick={()=>void get(false,page-1)}>Previous</button>
        {page}/{a.pages}<button type="button" disabled={busy||page===a.pages} onClick={()=>void get(false,page+1)}>Next</button></div>}</>)}</div>;
}
