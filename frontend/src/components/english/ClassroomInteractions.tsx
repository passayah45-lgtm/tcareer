"use client";
import {useEffect,useRef,useState} from "react";
import {createPortal} from "react-dom";
import {Hand,Check,CircleHelp,Flag,Heart,Repeat2,MessageCircleQuestion,X} from "lucide-react";
import api from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import s from "./Interactions.module.css";

const reactions={understood:["Understood",Check],confused:["Confused",CircleHelp],question:["Question",MessageCircleQuestion],
  finished:["Finished",Flag],appreciation:["Appreciation",Heart],repeat:["Repeat please",Repeat2]} as const;
type Reaction=keyof typeof reactions;
type Role="teacher"|"learner";
type Participant={hand:"raised"|"lowered"|"acknowledged";hand_version:number;reaction:Reaction|null;reaction_version:number};
type Delivery={role:Role;revision:number;value:Reaction;ttl_ms:number};
export type Signals={version:number;teacher:Participant;learner:Participant;inbox?:Delivery[]};

export default function ClassroomInteractions({endpoint,snapshot,teacher,hosts,names,connected,noticeHost}:{endpoint:string;snapshot:Signals;noticeHost:HTMLElement|null;
  teacher:boolean;hosts:(HTMLElement|null)[];names:string[];connected:boolean}){
  const own:Role=teacher?"teacher":"learner",peer:Role=teacher?"learner":"teacher";
  const [local,setLocal]=useState(snapshot),[open,show]=useState(false),[busy,working]=useState(false),[error,fail]=useState("");
  const [notice,announce]=useState<{text:string}|null>(null);
  const [received,display]=useState<Delivery|null>(null),seen=useRef(0),receipt=useRef(0);
  const [visible,setVisible]=useState(true);
  useEffect(()=>{const change=()=>setVisible(!document.hidden);change();document.addEventListener("visibilitychange",change);
    return()=>document.removeEventListener("visibilitychange",change);},[]);
  const latest=snapshot.version>=local.version?snapshot:local,last=useRef(latest),online=useRef(connected);
  const arrivals=useRef<(Delivery&{deadline:number})[]>([]);
  useEffect(()=>{const now=performance.now();
    arrivals.current=(latest.inbox??[]).map(e=>({...e,deadline:now+e.ttl_ms}));
  },[latest]);
  const trigger=useRef<HTMLButtonElement>(null),locked=useRef(false),alive=useRef(true);
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;};},[]);
  useEffect(()=>{
    const prev=last.current,wasOnline=online.current;online.current=connected;
    last.current=latest;if(!connected||!wasOnline||prev.version>=latest.version)return;
    const messages:string[]=[];
    for(const role of [own,peer]){
      const p=latest[role],before=prev[role],name=names[role===own?0:1];
      if(p.hand_version>before.hand_version){
        if(p.hand==="acknowledged")messages.push(role===own?"Your teacher acknowledged your raised hand.":"Hand acknowledged.");
        else messages.push(p.hand==="raised"?name+" raised a hand.":name+"'s hand was lowered.");
      }
      if(role===own&&p.reaction&&p.reaction_version>before.reaction_version)messages.push(name+": "+reactions[p.reaction][0]);
    }
    if(messages.length)queueMicrotask(()=>{if(alive.current)announce({text:messages.join(" ")});});
  },[latest,connected,own,peer,names]);
  useEffect(()=>{if(notice){const id=setTimeout(()=>announce(null),4000);return()=>clearTimeout(id);}},[notice]);
  const previousConnection=useRef(connected);
  useEffect(()=>{
    const recovering=!previousConnection.current;previousConnection.current=connected;
    if(!connected||recovering){seen.current=Math.max(seen.current,latest[peer].reaction_version);return;}
    if(received||!visible)return;
    const event=arrivals.current.find(e=>e.role===peer&&e.revision>seen.current&&e.deadline>performance.now());
    if(!event)return;
    seen.current=event.revision;
    queueMicrotask(()=>{if(alive.current)display(event);});
  },[latest,peer,connected,visible,received]);
  useEffect(()=>{
    if(!received)return;
    const frame=requestAnimationFrame(()=>{if(document.hidden)return;
      receipt.current=received.revision;void api.post(endpoint+"interactions/",{seen:receipt.current}).catch(()=>{});});
    const timer=setTimeout(()=>display(null),4000);
    return()=>{cancelAnimationFrame(frame);clearTimeout(timer);};
  },[endpoint,received]);
  async function send(action:string,target=own){
    if(locked.current||!connected)return;
    locked.current=true;working(true);fail("");
    try{const {data}=await api.post(endpoint+"interactions/",{client_id:crypto.randomUUID(),action,target,
      version:action in reactions?latest[target].reaction_version:latest[target].hand_version});
      if(alive.current){setLocal(data.data);show(false);trigger.current?.focus();}}
    catch(e){if(alive.current)fail(friendlyError(e).message);}
    finally{locked.current=false;if(alive.current)working(false);}
  }
  const raised=latest[own].hand==="raised";
  return <><button ref={trigger} className={s.trigger} aria-label="Interactions" title="Interactions" aria-expanded={open} data-raised={raised}
    onClick={()=>show(!open)}><Hand size={18}/>{raised&&<span>Hand raised</span>}</button>
    {open&&<section className={s.menu} aria-label="Classroom interactions" onKeyDown={e=>{if(e.key==="Escape"){show(false);trigger.current?.focus();}}}>
      <header><strong>Interactions</strong><button aria-label="Close interactions" onClick={()=>{show(false);trigger.current?.focus();}}><X size={16}/></button></header>
      <button disabled={busy||!connected} onClick={()=>void send(raised?"lower":"raise")}><Hand size={17}/>{raised?"Lower hand":"Raise hand"}</button>
      <div className={s.reactions}>{(Object.keys(reactions) as Reaction[]).map(key=>{const [label,Icon]=reactions[key];
        return <button key={key} disabled={busy||!connected} onClick={()=>void send(key)}><Icon size={16}/>{label}</button>;})}</div>
    </section>}
    {noticeHost&&createPortal(<div className={s.feedback} role="status" aria-atomic="true">{received?
      names[1]+": "+reactions[received.value][0]:busy?"Sending...":error||notice?.text}</div>,noticeHost)}
    {([own,peer] as const).map((role,i)=>hosts[i]&&latest[role].hand==="raised"?createPortal(<div className={s.hand}>
      <span><Hand size={15}/> Hand raised</span>
      {teacher&&role==="learner"&&<div><button disabled={busy||!connected} onClick={()=>void send("acknowledge",role)}>Acknowledge hand</button>
        <button disabled={busy||!connected} onClick={()=>void send("lower",role)}>Lower learner hand</button></div>}</div>,hosts[i]!,role):null)}
  </>;
}
