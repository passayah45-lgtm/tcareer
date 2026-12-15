"use client";
import dynamic from "next/dynamic";
import {Component,useEffect,useRef,useState,type ReactNode} from "react";
import {createPortal} from "react-dom";
import {Check,Download,LoaderCircle,Palette,RotateCw,Save} from "lucide-react";
import {boardFile,notesFile,readSnapshot,savedNotes} from "./materialExports";
import TeachingNotes from "./TeachingNotes";
import {useTeachingPage,type Material,type Receipt} from "./useTeachingPage";
import s from "./TeachingPage.module.css";
import {fileName,pageAction,type Workspace} from "./PageNavigator";
import api from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import {boardBackgrounds,type BoardBackground} from "./boardBackground";

const Board=dynamic(async()=>{
  Object.assign(window,{EXCALIDRAW_ASSET_PATH:"/classroom-assets/"});
  return import("./TeachingBoard");
},{ssr:false,loading:()=> <p>Opening whiteboard...</p>});
class Boundary extends Component<{children:ReactNode},{failed:boolean}>{
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true};}
  render(){return this.state.failed?<p role="alert">The teaching page could not open. Your video call is still available.</p>:this.props.children;}
}
type PageProps={endpoint:string;timezone:string;statusHost:HTMLElement|null;saveHost:HTMLElement|null;ws:Workspace;update:(w:Workspace)=>void;teacher:boolean;onDirty:(dirty:boolean)=>void;onRecovery:(page:number,copy:string)=>void;hasDraft:boolean};
const labels={board:["Save whiteboard","Whiteboard saved."],notes:["Save notes","Notes saved."],all:["Save all lesson materials","All lesson materials saved."]} as const;
function SaveAction({kind,save}:{kind:Material;save:(kind:Material)=>Promise<Receipt>}){
  const [state,setState]=useState<Receipt|"idle"|"saving">("idle");
  const lock=useRef(false),mounted=useRef(false),timer=useRef<ReturnType<typeof setTimeout>|undefined>(undefined);
  useEffect(()=>{mounted.current=true;return ()=>{mounted.current=false;clearTimeout(timer.current);};},[]);
  async function click(){
    if(lock.current)return;
    lock.current=true;clearTimeout(timer.current);setState("saving");
    const result=await save(kind).catch(():Receipt=>"failed");lock.current=false;
    if(!mounted.current)return;
    setState(result);
    if(result==="saved"||result==="clean")timer.current=setTimeout(()=>setState("idle"),3000);
  }
  const failed=state==="failed"||state==="board-safe"||state==="notes-safe";
  const label=state==="saving"?"Saving...":state==="saved"?labels[kind][1]:state==="clean"?"Already up to date.":failed?"Save failed. Retry":labels[kind][0];
  const Icon=state==="saving"?LoaderCircle:state==="saved"||state==="clean"?Check:failed?RotateCw:Save;
  const partial=state==="board-safe"?"Whiteboard is saved. Retry notes.":state==="notes-safe"?"Notes are saved. Retry whiteboard.":"";
  return <span className={s.receipt}><button type="button" aria-label={labels[kind][0]} title={labels[kind][0]} disabled={state==="saving"}
    className={s.save} data-feedback={state} onClick={()=>void click()}><Icon aria-hidden="true" size={16}/><span>{label}</span></button>
    {partial&&<small>{partial}</small>}<span className="sr-only" role="status" aria-atomic="true">{state!=="idle"&&labels[kind][0]+": "+label+" "+partial}</span></span>;
}
function MaterialDownload({board,ready,getSnapshot,filename,background}:{board:boolean;ready:boolean;getSnapshot:()=>string;filename:string;background?:BoardBackground}){
  const [busy,setBusy]=useState(false),[notice,setNotice]=useState("");
  const mounted=useRef(false);
  useEffect(()=>{mounted.current=true;return ()=>{mounted.current=false;};},[]);
  async function download(){
    if(busy||!ready)return;
    setBusy(true);setNotice("");
    let doc:ReturnType<typeof readSnapshot>|undefined;
    try{
      const snapshot=getSnapshot();doc=snapshot?readSnapshot(snapshot):undefined;
      const blob=board?await boardFile(doc,background):doc?notesFile(savedNotes(doc)):null;
      if(!mounted.current)return;
      if(!blob){setNotice(board?"No saved drawing to download yet.":"No saved notes to download yet.");return;}
      const url=URL.createObjectURL(blob),link=document.createElement("a");
      link.href=url;link.download=filename;
      document.body.appendChild(link);
      try{link.click();setNotice("Download started.");}
      finally{link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
    }catch{if(mounted.current)setNotice("Unable to download. Please try again.");}
    finally{doc?.destroy();if(mounted.current)setBusy(false);}
  }
  const label=board?"Download whiteboard (PNG)":"Download notes (TXT)";
  return <><button type="button" className={s.save} aria-label={label} title={label} disabled={busy||!ready} onClick={()=>void download()}>
    <Download size={16} aria-hidden="true"/><span className={s.downloadLabel}>{label}</span></button>
    <small hidden={!notice} role="status">{notice}</small></>;
}
export function RecoveryDraft({page,copy,dismiss}:{page:number;copy:string;dismiss:()=>void}){
  return <div role="status"><p>Some edits were not shared. Download your local copy before leaving.</p>
    <MaterialDownload board ready getSnapshot={()=>copy} filename={"page-"+page+"-local-draft.png"}/>
    <MaterialDownload board={false} ready getSnapshot={()=>copy} filename={"page-"+page+"-local-draft.txt"}/>
    <button type="button" onClick={dismiss}>Dismiss local copy</button></div>;
}
function Page({endpoint,timezone,statusHost,saveHost,ws,update,teacher,onDirty,onRecovery,hasDraft}:PageProps){
  const {doc,message,save,savedAt,getSavedSnapshot,policy}=useTeachingPage(endpoint+"document/",ws.active,ws.generation,ws.permissions.version,onRecovery,update);
  const rights=policy&&policy.version>=ws.permissions.version?policy:ws.permissions;
  const boardLocked=!teacher&&!rights.board,notesLocked=!teacher&&!rights.notes;
  const editor=useRef<HTMLDivElement>(null),[attempt,retry]=useState(0),[failedVersion,setFailedVersion]=useState<number|null>(null);
  const {active,version,pending,drained}=ws;
  const failure=failedVersion===version;
  const current=ws.pages.find(p=>p.number===active),title=current?.title??"Teaching page",background=current?.background??"white";
  const [painting,setPainting]=useState(false),[paintMessage,setPaintMessage]=useState("");
  async function paint(color:BoardBackground){
    if(painting||!teacher||pending||color===background)return;
    setPainting(true);setPaintMessage("Saving background...");
    try{update(await pageAction(endpoint,ws,"background",{background:color}));setPaintMessage("Board background saved.");}
    catch(e){setPaintMessage(friendlyError(e).message);}
    finally{setPainting(false);}
  }
  const palette=teacher?<div className={s.palette}><Palette size={17} aria-hidden="true"/><div role="group" aria-label="Board background">{(Object.keys(boardBackgrounds) as BoardBackground[]).map(color=>
    <button key={color} type="button" title={boardBackgrounds[color].label} aria-label={boardBackgrounds[color].label} aria-pressed={color===background} disabled={painting||pending!==null} onClick={()=>void paint(color)}>
      <i style={{backgroundColor:boardBackgrounds[color].color}}>{color===background&&<Check size={14} aria-hidden="true"/>}</i></button>)}</div><small role="status">{paintMessage}</small></div>:null;
  useEffect(()=>{onDirty(message!=="All changes saved.");},[message,onDirty]);
  useEffect(()=>{if(editor.current)editor.current.inert=pending!==null;},[pending]);
  useEffect(()=>{
    if(!pending)return;
    const timer=setTimeout(()=>setFailedVersion(version),15000);
    return ()=>clearTimeout(timer);
  },[pending,version,attempt]);
  useEffect(()=>{
    if(!pending||drained||!doc)return;
    let current=true;
    void (async()=>{
      const receipt=await save("all");
      if(!current)return;
      if(receipt!=="saved"&&receipt!=="clean"){setFailedVersion(version);return;}
      try{const {data}=await api.post(endpoint+"pages/",{version,action:"ready"});if(current){setFailedVersion(null);update(data.data);}}
      catch{if(current)setFailedVersion(version);}
    })();return ()=>{current=false;};
  },[attempt,doc,drained,endpoint,pending,save,update,version]);
  return <div className={s.page}><h3 className={s.pageTitle}>{title}</h3>
    {pending&&<div className={s.switchNotice} data-failed={failure}><p role="status">{failure?"Could not finish switching pages. Your edits are still here.":drained?"Waiting for the other editor to finish saving.":"Saving before switching pages..."}</p>
      {failure&&<button onClick={()=>{setFailedVersion(null);if(teacher)void pageAction(endpoint,ws,"retry").then(update).catch(()=>setFailedVersion(version));else retry(a=>a+1);}}>Retry switch</button>}
      {teacher&&<button onClick={()=>void pageAction(endpoint,ws,"abort").then(update).catch(()=>setFailedVersion(version))}>Keep current page</button>}</div>}
    {saveHost&&doc&&!pending&&createPortal(<SaveAction kind="all" save={save}/>,saveHost)}
    {statusHost&&createPortal(<><small role="status">{pending&&message==="All changes saved."?"Waiting for both editors to finish saving.":hasDraft&&message==="All changes saved."?"Shared changes saved. Your local draft is not shared.":message}</small>{" "}{message==="Unable to save."&&<button type="button" className={s.retry} onClick={()=>void save("all")}>Retry</button>}
      {savedAt&&<small className={s.stamp}>Last saved: <time dateTime={savedAt}>{new Intl.DateTimeFormat("en",{timeZone:timezone,timeStyle:"medium"}).format(new Date(savedAt))} · {timezone}</time></small>}</>,statusHost)}
    {!teacher&&rights.version>1&&<div role="status" aria-live="polite"><p>Your teacher has {boardLocked?"disabled":"enabled"} whiteboard editing.</p><p>Your teacher has {notesLocked?"disabled":"enabled"} notes editing.</p></div>}
    <div ref={editor}>{doc&&<><Board key={doc.guid} readOnly={boardLocked} doc={doc} background={background} backgroundControl={palette} saveButton={<><SaveAction kind="board" save={save}/><MaterialDownload board background={background} filename={fileName(title,"whiteboard",active)} ready={message==="All changes saved."} getSnapshot={getSavedSnapshot}/></>}/>
      <TeachingNotes readOnly={notesLocked} doc={doc} saveButton={<><SaveAction kind="notes" save={save}/><MaterialDownload board={false} filename={fileName(title,"notes",active)} ready={message==="All changes saved."} getSnapshot={getSavedSnapshot}/></>}/></>}</div></div>;
}
export default function TeachingPage(props:PageProps){return <Boundary><Page {...props}/></Boundary>;}
