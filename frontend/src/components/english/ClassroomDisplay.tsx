"use client";
import {useCallback,useEffect,useId,useRef,useState,useSyncExternalStore} from "react";
import {PanelsTopLeft,X} from "lucide-react";
import s from "./LiveLesson.module.css";

export type Layout="teaching"|"conversation"|"presentation";
type Theme="light"|"dark";
const fallback="teaching/light",memory=new Map<string,string>();
function read(key:string){try{return localStorage.getItem(key)??memory.get(key)??fallback;}catch{return memory.get(key)??fallback;}}
function subscribe(fn:()=>void){window.addEventListener("storage",fn);window.addEventListener("classroom-display",fn);return()=>{window.removeEventListener("storage",fn);window.removeEventListener("classroom-display",fn);};}
export function useDisplayPreferences(owner?:string){
  const key="tcareer:classroom:display:"+String(owner??"");
  const raw=useSyncExternalStore(subscribe,()=>owner?read(key):fallback,()=>fallback);
  const [view,color]=raw.split("/");
  const layout:Layout=view==="conversation"||view==="presentation"?view:"teaching",theme:Theme=color==="dark"?"dark":"light";
  const save=useCallback((mode:Layout,appearance:Theme)=>{if(!owner)return;const value=mode+"/"+appearance;
    memory.set(key,value);try{localStorage.setItem(key,value);}catch{/* Private browsing can limit durable storage. */}
    window.dispatchEvent(new Event("classroom-display"));},[key,owner]);
  return {layout,theme,save};
}
export function ClassroomDisplay({layout,theme,change,paint}:{layout:Layout;theme:Theme;change:(v:Layout)=>void;paint:(v:Theme)=>void}){
  const [open,show]=useState(false),ref=useRef<HTMLDivElement>(null),trigger=useRef<HTMLButtonElement>(null),id=useId();
  function close(){show(false);trigger.current?.focus();}
  useEffect(()=>{if(!open)return;const out=(e:PointerEvent)=>{if(e.target instanceof Node&&!ref.current?.contains(e.target))show(false);};
    document.addEventListener("pointerdown",out);return()=>document.removeEventListener("pointerdown",out);},[open]);
  return <div className={s.displayMenu} ref={ref} onKeyDown={e=>{if(e.key==="Escape"&&open){e.stopPropagation();close();}}}>
    <button ref={trigger} className={s.icon} aria-label="Classroom display" title="Classroom display" aria-expanded={open} aria-controls={id} onClick={()=>show(!open)}><PanelsTopLeft size={20}/></button>
    {open&&<section id={id} className={s.displayPanel} aria-label="Classroom display settings"><header><strong>Classroom display</strong><button type="button" className={s.icon} aria-label="Close display settings" onClick={close}><X size={16}/></button></header>
      <label>Classroom layout<select value={layout} onChange={e=>change(e.target.value as Layout)}><option value="teaching">Teaching workspace</option><option value="conversation">Conversation</option><option value="presentation">Presentation</option></select></label>
      <label>Classroom appearance<select value={theme} onChange={e=>paint(e.target.value as Theme)}><option value="light">Light</option><option value="dark">Dark</option></select></label></section>}
  </div>;
}
