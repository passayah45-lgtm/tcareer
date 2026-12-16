"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useState} from "react";
import {ArrowDown,ArrowUp,Copy,FileText,Plus,Trash2} from "lucide-react";
import api from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import s from "./LiveLesson.module.css";
import type {BoardBackground} from "./boardBackground";
import {isAxiosError} from "axios";
import {useQuery} from "@tanstack/react-query";
import {readSnapshot,savedNotes} from "./materialExports";

function Preview({endpoint,page}:{endpoint:string;page:PageInfo}){
  const q=useQuery({queryKey:["classroom-page-preview",endpoint,page.number,page.revision],gcTime:0,staleTime:Infinity,retry:false,queryFn:async({signal})=>{
    const {data}=await api.get(endpoint.split("/classroom/")[0]+"/materials/",{params:{workspace:1,page:page.number},signal});
    if(!data.data.snapshot)return "Blank page";
    const doc=readSnapshot(data.data.snapshot);
    try{const notes=savedNotes(doc)?.textContent.trim().slice(0,120);const count=doc.getMap("drawing").size;
      return [notes,count?count+" drawing "+(count===1?"element":"elements"):""].filter(Boolean).join(" · ")||"Blank page";}
    finally{doc.destroy();}
  }});
  return <small>{q.isPending?"Opening preview...":q.isError?"Preview unavailable.":q.data}</small>;
}

export type PageInfo={number:number;title:string;revision:number;modified_at:string|null;background?:BoardBackground};
export type EditPolicy={board:boolean;notes:boolean;version:number};
export type Workspace={active:number;generation:number;version:number;pending:number|null;drained:boolean;pages:PageInfo[];permissions:EditPolicy};
export function fileName(title:string,kind:"whiteboard"|"notes",number:number){
  return "English-trial-lesson-"+number+"-"+(title.normalize("NFC").replace(/[<>:"/\\|?*\u0000-\u001f]/g,"-").trim()||"Page")+"-"+kind+(kind==="notes"?".txt":".png");
}
export async function pageAction(endpoint:string,ws:Workspace,action:string,extra:Record<string,unknown>={}){
  const {data}=await api.post(endpoint+"pages/",{version:ws.version,page:ws.active,action,...extra});
  return data.data as Workspace;
}
export function PageNavigator({ws,teacher,endpoint,update,dirty,close}:{ws:Workspace;teacher:boolean;endpoint:string;update:(w:Workspace)=>void;dirty:boolean;close:()=>void}){
  const [selected,select]=useState<number|null>(null),[title,setTitle]=useState(""),[confirm,setConfirm]=useState(false);
  const [busy,setBusy]=useState(false),[error,setError]=useState("");
  const [retryAdd,setRetryAdd]=useState<number|null>(null);
  const [retrySelect,setRetrySelect]=useState<{version:number;page:number}|null>(null);
  const [opening,setOpening]=useState<number|null>(null);
  async function act(action:string,extra:Record<string,unknown>={}){
    if(busy)return;setBusy(true);setError("");setRetryAdd(null);setRetrySelect(null);setOpening(action==="select"?Number(extra.page):null);
    try{update(await pageAction(endpoint,ws,action,extra));select(null);setConfirm(false);if(action==="add")close();}
    catch(e){setError(friendlyError(e).message);
      if(action==="select"&&friendlyError(e).retryable)setRetrySelect({version:ws.version,page:Number(extra.page)});
      if(action==="add"&&isAxiosError(e)&&(!e.response||e.response.status>=500))setRetryAdd(ws.version);
    }finally{setBusy(false);setOpening(null);}
  }
  const blocked=busy||ws.pending!==null;
  async function keep(){
    if(!retrySelect||busy)return;
    setBusy(true);
    try{
      const {data}=await api.get(endpoint+"pages/");let current:Workspace=data.data;
      if(current.version===retrySelect.version+1&&current.pending===retrySelect.page&&current.active===ws.active)
        current=await pageAction(endpoint,current,"abort");
      update(current);setRetrySelect(null);setError(current.active===ws.active?"":"The teaching page has changed. Check the active page.");
    }catch(e){setError(friendlyError(e).message);}finally{setBusy(false);}
  }
  return <aside aria-label="Teaching pages" className={s.pagePanel}><header><h3>Teaching pages</h3><button type="button" onClick={close}>Close</button></header>
    <ol>{ws.pages.map((p,i)=><li key={p.number} data-active={ws.active===p.number}><div className={s.pageRow}>
      {opening===p.number&&<small role="status">Opening page...</small>}
      <button disabled={!teacher||blocked||p.number===ws.active} aria-current={p.number===ws.active?"page":undefined} onClick={()=>void act("select",{page:p.number})}>
        <FileText size={17}/><span><b>{i+1}. {p.title}</b><small>{ws.active===p.number?"Active · ":""}{dirty&&ws.active===p.number?"Changes pending":p.revision?"Saved materials":"Blank page"}</small></span></button>
      {teacher&&<button aria-label={"Manage "+p.title} aria-expanded={selected===p.number} disabled={blocked} onClick={()=>{select(selected===p.number?null:p.number);setConfirm(false);setTitle(p.title);}}>Manage</button>}</div>
      {p.revision>0&&<PagePreview endpoint={endpoint} page={p}/>}
      {teacher&&selected===p.number&&<fieldset disabled={blocked}><RequiredFieldsKey/><label><span>Page title<FieldMark required={true}/></span><input aria-required={true} maxLength={80} value={title} onChange={e=>setTitle(e.target.value)}/></label>
        <button disabled={!title.trim()} onClick={()=>void act("rename",{page:p.number,title})}>Rename</button>
        <button disabled={ws.pages.length>=12} onClick={()=>void act("duplicate",{page:p.number})}><Copy size={16}/>Duplicate</button>
        {[-1,1].map(d=><button key={d} aria-label={d<0?"Move page up":"Move page down"} disabled={!ws.pages[i+d]} onClick={()=>{
          const order=ws.pages.map(x=>x.number);[order[i],order[i+d]]=[order[i+d],order[i]];void act("reorder",{order});
        }}>{d<0?<ArrowUp size={16}/>:<ArrowDown size={16}/>}</button>)}
        {!confirm?<button disabled={ws.pages.length===1} onClick={()=>setConfirm(true)}><Trash2 size={16}/>Delete</button>:
          <div role="group" aria-label="Confirm page deletion"><p>Remove {p.title} from this lesson?</p><button onClick={()=>void act("delete",{page:p.number,confirm:true})}>Confirm removal</button><button onClick={()=>setConfirm(false)}>Keep page</button></div>}</fieldset>}</li>)}</ol>
    {teacher&&<button disabled={blocked||ws.pages.length>=12} onClick={()=>void act("add")}><Plus size={16}/>Add page</button>}
    {error&&(!retrySelect||retrySelect.version===ws.version)&&<div role="alert" className={s.pageError}><p>{error}</p>
      {retryAdd===ws.version&&<button disabled={blocked} onClick={()=>void act("add")}>Retry adding page</button>}
      {retrySelect&&<><button disabled={blocked} onClick={()=>void act("select",{page:retrySelect.page})}>Retry switch</button>
        <button disabled={busy} onClick={()=>void keep()}>Keep current page</button></>}</div>}</aside>;
}
function PagePreview({endpoint,page}:{endpoint:string;page:PageInfo}){
  const [open,setOpen]=useState(false);
  return <details onToggle={e=>setOpen(e.currentTarget.open)}><summary>Saved preview</summary>{open&&<Preview endpoint={endpoint} page={page}/>}</details>;
}
