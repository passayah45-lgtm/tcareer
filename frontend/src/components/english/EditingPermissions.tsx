"use client";
import {useRef,useState} from "react";
import {SlidersHorizontal,X} from "lucide-react";
import {pageAction,type Workspace} from "./PageNavigator";
import s from "./LiveLesson.module.css";

export default function EditingPermissions({ws,endpoint,update}:{ws:Workspace;endpoint:string;update:(w:Workspace)=>void}){
  const [open,show]=useState(false),[busy,pending]=useState(false),[error,report]=useState("");
  const trigger=useRef<HTMLButtonElement>(null);
  const {board,notes}=ws.permissions;
  async function change(board:boolean,notes:boolean){
    pending(true);report("");
    try{update(await pageAction(endpoint,ws,"permissions",{board,notes}));}
    catch{report("Permissions could not be changed. Check the current settings and try again.");}
    finally{pending(false);}
  }
  function close(){show(false);trigger.current?.focus();}
  return <><button ref={trigger} type="button" title="Permissions" aria-label="Permissions" aria-expanded={open} onClick={()=>show(!open)}><SlidersHorizontal size={18}/></button>
    {open&&<section className={s.permissions} aria-label="Learner editing permissions" onKeyDown={e=>{if(e.key==="Escape")close();}}>
      <header><h3>Learner editing permissions</h3><button title="Close permissions" aria-label="Close permissions" onClick={close}><X size={16}/></button></header>
      <fieldset disabled={busy||ws.pending!==null}><label><input type="checkbox" checked={board} onChange={e=>void change(e.target.checked,notes)}/> Allow learner to edit the whiteboard</label>
        <label><input type="checkbox" checked={notes} onChange={e=>void change(board,e.target.checked)}/> Allow learner to edit lesson notes</label>
        <div><button type="button" onClick={()=>void change(true,true)}>Full collaboration</button> <button type="button" onClick={()=>void change(false,false)}>Read-only mode</button></div></fieldset>
      {error&&<p role="alert">{error}</p>}</section>}</>;
}
