"use client";
import {useEffect,useRef,useState} from "react";
import Link from "next/link";
import Image from "next/image";
import {useQuery} from "@tanstack/react-query";
import {readSnapshot,savedNotes,notesFile,boardFile} from "./materialExports";
import {DOMSerializer} from "prosemirror-model";
import {Download,LayoutDashboard,Layers,BookOpen,MessageSquare,Paperclip} from "lucide-react";
import {teachingSchema} from "../../../classroom/document-schema.mjs";
import api from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {Shell,Failure,queryPolicy,textLink} from "./Shell";
import {lessonPath} from "./LessonIdentity";
import {fileName,type PageInfo} from "./PageNavigator";
import type {BoardBackground} from "./boardBackground";
import ClassroomChat from "./ClassroomChat";
import {Attendance} from "./Attendance";
import {LessonFeedback} from "./LessonFeedback";
import {LessonHomework} from "./LessonHomework";
import ClassroomActivities from "./activities/ClassroomActivities";

export default function SavedMaterials({id,teacher=false}:{id:string;teacher?:boolean}){
  return <Shell title="Saved lesson materials" role={teacher?"instructor":"student"}>
    <Link className="inline-flex min-h-10 items-center gap-2 text-sm font-semibold text-primary" href={lessonPath(teacher,id)}>Back to lesson details</Link>
    <Reader id={id} teacher={teacher}/>
  </Shell>;
}
function Reader({id,teacher}:{id:string;teacher:boolean}){
  const me=useAuthStore(s=>s.user?.id);
  const [session,setSession]=useState(0);
  const [number,setNumber]=useState<number>();
  function move(delta:number){setSession(n=>n+delta);setNumber(undefined);}
  const q=useQuery({queryKey:["saved-lesson-materials",me,id,session,number],...queryPolicy,queryFn:async({signal})=>{
    const {data}=await api.get("/english/lessons/"+id+"/materials/",{signal,params:{session,page:number,workspace:1}});
    return data.data as {snapshot:string|null;has_earlier:boolean;pages:PageInfo[];selected:number|null;chat_session:string|null};
  }});
  const selected=q.data?.pages.find(p=>p.number===q.data?.selected),background=selected?.background??"white";
  function reveal(hash:string){
    const section=document.querySelector<HTMLDetailsElement>(hash);
    if(section)section.open=true;
  }
  const navLink="inline-flex min-h-11 items-center gap-2 rounded-md border border-border px-3 text-sm font-medium text-foreground hover:bg-muted focus-visible:outline";
  return <><nav aria-label="Saved content" className="my-3 flex flex-wrap gap-2 border-b pb-3">
    <a className={navLink} href="#lesson-insights" onClick={()=>reveal("#lesson-insights")}><LayoutDashboard size={16}/>Overview</a>
    <a className={navLink} href="#teaching-pages"><Layers size={16}/>Teaching pages and notes</a>
    <a className={navLink} href="#feedback" onClick={()=>reveal("#feedback")}><BookOpen size={16}/>Feedback</a>
    <a className={navLink} href="#homework" onClick={()=>reveal("#homework")}><Layers size={16}/>Homework</a>
    {q.data?.chat_session&&<><a className={navLink} href="#lesson-activities"><BookOpen size={16}/>Activities and results</a>
      <a className={navLink} href="#lesson-conversation"><MessageSquare size={16}/>Chat and shared resources</a>
      <a className={navLink} href="#shared-resources" onClick={()=>reveal("#shared-resources")}><Paperclip size={16}/>Shared resources</a></>}</nav>
    <Attendance key={id} id={id} insights/>
    <LessonFeedback key={"feedback"+id} id={id} teacher={teacher}/>
    <LessonHomework key={"work"+id} id={id} teacher={teacher}/>
    {q.isError?<Failure error={q.error} retry={q.refetch}/>:q.isPending?<p role="status">Opening saved materials...</p>:<>
    <h2 id="teaching-pages" className="text-xl font-semibold">Teaching pages</h2>{(session>0||q.data.has_earlier)&&<nav aria-label="Saved sessions" className="my-4 flex gap-4">
    {session>0&&<button className={textLink} onClick={()=>move(-1)}>Newer session</button>}
    {q.data.has_earlier&&<button className={textLink} onClick={()=>move(1)}>Earlier session</button>}
  </nav>}{!!q.data.pages.length&&<label>Saved teaching page <select value={q.data.selected??""} onChange={e=>setNumber(Number(e.target.value))}>{q.data.pages.map((p,i)=><option key={p.number} value={p.number}>{i+1}. {p.title}</option>)}</select></label>}
    {selected&&(q.data.snapshot||background!=="white")?<Page key={String(q.data.snapshot)+selected.number+background} snapshot={q.data.snapshot} number={selected.number} title={selected.title} background={background}/>:<p className="my-6">No whiteboard or shared notes saved {q.data.selected?"on this page":"for this lesson"} yet.</p>}
    {!q.data.chat_session&&<p className="my-4">No activity or conversation archive is available for this session.</p>}
    {q.data.chat_session&&<section id="lesson-activities" className="border-t py-4"><h2 className="mb-2 text-lg font-semibold">Activities and results</h2><ClassroomActivities key={String(me)+q.data.chat_session+"practice"} archive teacher={teacher}
      endpoint={"/english/lessons/"+id+"/materials/"+q.data.chat_session+"/activities/"}/></section>}
    {q.data.chat_session&&<section id="lesson-conversation" className="border-t py-4"><h2 className="mb-2 text-lg font-semibold">Conversation and shared resources</h2><ClassroomChat key={String(me)+q.data.chat_session} archive endpoint={"/english/lessons/"+id+"/materials/"+q.data.chat_session+"/chat/"}/></section>}</>}</>;
}
function Page({snapshot,title,number,background}:{snapshot:string|null;title:string;number:number;background:BoardBackground}){
  const host=useRef<HTMLDivElement>(null);
  const [image,setImage]=useState(""),[notes,setNotes]=useState("");
  const [status,setStatus]=useState("Opening saved whiteboard..."),[attempt,setAttempt]=useState(0);
  const [failed,setFailed]=useState(false);
  useEffect(()=>{
    let active=true,picture="",plain="";
    const node=host.current;
    async function render(){
      let doc:ReturnType<typeof readSnapshot>|undefined;
      try{
        doc=snapshot?readSnapshot(snapshot):undefined;
        const model=doc?savedNotes(doc):null;
        if(model){
          node?.replaceChildren(DOMSerializer.fromSchema(teachingSchema).serializeFragment(model.content));
          const file=notesFile(model);
          if(file){plain=URL.createObjectURL(file);setNotes(plain);}
        }
        if(!node?.textContent)node?.replaceChildren(document.createTextNode("No shared notes were saved."));
        const blob=await boardFile(doc,background);
        if(!active)return;
        if(!blob){setStatus("No drawings were saved.");return;}
        picture=URL.createObjectURL(blob);setImage(picture);setStatus("");
      }catch{if(active){setFailed(true);setStatus("Some saved materials could not be displayed.");}}
      finally{doc?.destroy();}
    }
    void render();return ()=>{active=false;node?.replaceChildren();if(plain)URL.revokeObjectURL(plain);if(picture)URL.revokeObjectURL(picture);};
  },[snapshot,attempt,background]);
  return <><section className="my-6"><h2 className="text-xl font-semibold">Shared whiteboard</h2>
    {status&&<p role="status">{status}</p>}{failed&&<button className={textLink} onClick={()=>{
      setImage("");setNotes("");setFailed(false);setStatus("Opening saved whiteboard...");setAttempt(n=>n+1);
    }}>Retry</button>}
    {image&&<><div className="my-3 max-h-[36rem] overflow-auto" role="region" aria-label="Saved whiteboard preview" tabIndex={0}>
      <Image unoptimized width={1600} height={1600} className="h-auto w-auto max-w-full" src={image} alt="Saved shared whiteboard"/></div>
      <a className={textLink} href={image} download={fileName(title,"whiteboard",number)}><Download aria-hidden="true" size={16} className="inline"/> Download whiteboard (PNG)</a></>}
  </section><section className="my-6"><h2 className="text-xl font-semibold">Shared lesson notes</h2>
    <div ref={host} className="my-3 whitespace-pre-wrap break-words [&_ul]:list-disc [&_ul]:pl-6 [&_h2]:font-semibold"/>
    {notes&&<a className={textLink} href={notes} download={fileName(title,"notes",number)}><Download aria-hidden="true" size={16} className="inline"/> Download notes (TXT)</a>}
  </section></>;
}
