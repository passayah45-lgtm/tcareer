"use client";
import {useEffect,useId,useRef,useState,type ReactNode} from "react";
import {Ellipsis} from "lucide-react";
import s from "./LiveLesson.module.css";

// The dock owns only disclosure and focus. Live media, drafts and save handlers stay mounted.
export default function ClassroomDock({primary,children,leave}:{primary:ReactNode;children:ReactNode;leave:ReactNode}){
  const [open,show]=useState(false); 
  const [hover,setHover]=useState<HTMLButtonElement|null>(null),[focus,setFocus]=useState<HTMLButtonElement|null>(null);
  const [dismissed,dismiss]=useState(false);
  const tip=dismissed?null:hover??focus;
  const root=useRef<HTMLDivElement>(null),more=useRef<HTMLButtonElement>(null),id=useId(),help=useId();
  function trigger(target:EventTarget|null){
    const b=target instanceof Element?target.closest("button"):null;
    if(!b||!root.current?.contains(b))return null;
    const section=b.closest("section");
    return section&&root.current.contains(section)?null:b;
  }
  useEffect(()=>{
    const node=root.current;
    if(!node)return;
    // Save and extension buttons are portals: listen at their physical DOM parent.
    const over=(e:PointerEvent)=>{if(e.pointerType!=="touch"){setHover(trigger(e.target));dismiss(false);}};
    const leave=()=>setHover(null);
    const focused=(e:FocusEvent)=>{setFocus(trigger(e.target));setHover(null);dismiss(false);};
    const blurred=()=>setFocus(null);
    node.addEventListener("pointerover",over);node.addEventListener("pointerleave",leave);
    node.addEventListener("focusin",focused);node.addEventListener("focusout",blurred);
    return ()=>{node.removeEventListener("pointerover",over);node.removeEventListener("pointerleave",leave);
      node.removeEventListener("focusin",focused);node.removeEventListener("focusout",blurred);};
  },[]);
  useEffect(()=>{
    if(!open&&!tip)return;
    function outside(e:PointerEvent){if(e.target instanceof Node&&!root.current?.contains(e.target)){show(false);dismiss(true);}}
    function escape(e:KeyboardEvent){if(e.key==="Escape"){dismiss(true);if(open){show(false);more.current?.focus();}}}
    document.addEventListener("pointerdown",outside);document.addEventListener("keydown",escape);
    return ()=>{document.removeEventListener("pointerdown",outside);document.removeEventListener("keydown",escape);};
  },[open,tip]);
  useEffect(()=>{
    if(!tip)return;
    const previous=tip.getAttribute("aria-describedby");
    tip.setAttribute("aria-describedby",[previous,help].filter(Boolean).join(" "));
    return ()=>{if(previous)tip.setAttribute("aria-describedby",previous);else tip.removeAttribute("aria-describedby");};
  },[tip,help]);
  const box=tip?.isConnected?tip.getBoundingClientRect():null;
  const label=(tip?.dataset.feedback&&tip.dataset.feedback!=="idle"?tip.querySelector("span")?.textContent:"")||tip?.dataset.tip||tip?.title||tip?.getAttribute("aria-label")||"";
  return <div ref={root} role="group" aria-label="Classroom controls" className={s.dock}>
    {primary}
    <button type="button" ref={more} className={s.more} aria-label="More options" title="More options" aria-expanded={open} aria-controls={id}
      onClick={()=>{show(!open);dismiss(true);}}><Ellipsis size={20}/></button>
    <div id={id} className={s.moreGroup} data-open={open} data-dock-tools="" onClick={e=>{
      if(open&&trigger(e.target)){show(false);dismiss(true);}
    }}>{children}</div>
    {leave}
    {box&&label&&<span id={help} role="tooltip" className={s.tooltip} style={{left:Math.max(100,Math.min(innerWidth-100,box.left+box.width/2)),top:Math.max(38,box.top-6)}}>{label}</span>}
  </div>;
}
