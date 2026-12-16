"use client";
import {useProgramme} from "./Programme";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {Suspense,useState} from "react";
import {useSearchParams} from "next/navigation";
import Link from "next/link";
import {BookOpen,Plus,Layers,ClipboardList,History,ArrowUp,Trash2,LayoutList} from "lucide-react";
import {MaterialSelector,type MaterialOption} from "./MaterialSelector";
import api from "@/lib/api/client";
import {type Taxonomy} from "./AcademicLibrary";
import {ActivityEditor} from "./activities/ActivityEditor";
import {empty,kinds,type Definition,type Kind,type Question} from "./activities/types";
import {Shell,button,Failure,input,Pager,titleCase} from "./Shell";
import {useData,usePage} from "./StudyData";
import ui from "./WorkspaceUI.module.css";
type ItemKind="curriculum"|"resource"|"question";
type Option=MaterialOption;
type Coverage = Record<string, {programmes:number; courses:number; practice:number; skills:Record<string,number>;
 listening_ready:number; transcript_ready:number}>;
type Config=Taxonomy&{coverage:Coverage|null;rights:{author:boolean;review:boolean;publish:boolean};bank:Option[];resources:Option[];attachments:Option[];professions:Option[];professional_courses:Option[];manage_professions:boolean};

function CoverageRegister({levels}:{levels:Coverage}) {
 return <details className="border-y border-border py-3">
  <summary className="cursor-pointer font-semibold"><Layers className="mx-2 inline" size={17} aria-hidden/>Published coverage by level</summary>
  <p className="my-3 text-sm text-muted-foreground">Current English editions in your scope. Each activity counts under its primary skill. Counts do not establish curriculum completeness or rights clearance.</p>
  <div className="grid gap-x-6 sm:grid-cols-2 xl:grid-cols-3">
   {Object.entries(levels).map(([level,row])=><section key={level} className="border-t border-border py-4">
    <h3 className="font-semibold">{level}</h3>
    <p className="my-2 text-sm">Programmes: {row.programmes} · Courses: {row.courses} · Activities: {row.practice}</p>
    <dl className="grid grid-cols-[1fr_auto] gap-y-1 text-sm">
     {Object.entries(row.skills).map(([skill,count])=><div key={skill} className="contents">
      <dt>{titleCase(skill)}</dt><dd className={count?"font-semibold":"text-muted-foreground"}>{count||"No activities"}</dd>
     </div>)}
    </dl>
    {!!row.skills.listening&&<p className="mt-2 text-sm">Audio available: {row.listening_ready} of {row.skills.listening} · With transcript: {row.transcript_ready}</p>}
   </section>)}
  </div>
 </details>;
}
type Unit={title:string;objective:string;resources:string[]};
type Content={title:string;level:string;skills:string[];pathway:string;definition?:Definition;question?:Question;modules?:Unit[];bank?:string[];related?:string[];attachment?:string|null;[k:string]:unknown};
type Row=Option&{kind:ItemKind;state:string};
type Doc=Row&{content:Content;token:string;commands:string[];history:{action:string;comment:string;area:string;actor_name?:string;created_at:string}[];releases:{number:number;created_at:string}[]};
const blank=(pathways?:Record<string,string>):Content=>({title:"",level:"A1",skills:["grammar"],pathway:pathways&&!pathways.general?Object.keys(pathways)[0]??"":"general"});
const labels:Record<string,string>={save:"Save draft",submit:"Submit for review",changes:"Request changes",approve:"Approve content",publish:"Publish edition",archive:"Archive publication"};
const states:Record<string,string>={draft:"Private draft",submitted:"Awaiting review",changes:"Updates requested",approved:"Ready to publish",published:"Published",archived:"Archived"};
function Revision({id,number}:{id:string;number:number}){
 const {academic}=useProgramme();
 const q=useData<{content:Content}>(academic+"desk/"+id+"/editions/"+number+"/");
 if(!q.data)return q.isError?<Failure error={q.error} retry={q.refetch}/>:<p role="status">Loading edition...</p>;
 const d=q.data.content,def=d.definition;
 return <section className="space-y-2 border-l-2 border-primary pl-4"><h3 className="font-semibold">{d.title}</h3><p>{d.level} · {d.skills.map(titleCase).join(", ")}</p>
 {Object.entries(d).filter(([k,v])=>typeof v==="string"&&!["title","level","attachment"].includes(k)).map(([k,v])=><p key={k}><strong>{titleCase(k)}: </strong>{String(v)}</p>)}
 {d.modules?.map((m,i)=><p key={i}>{i+1}. {m.title} · {m.objective} · {m.resources.length} linked materials</p>)}
 <p>{def?.instructions}</p><p>{def?.content.passage??def?.content.topic}</p>
 {(def?.content.questions??(d.question?[d.question]:[])).map((v,i)=><p key={i}>{v.prompt} · {v.expected?.join(", ")||"Teacher review"} · {v.explanation}</p>)}
 {def?.content.cards?.map((v,i)=><p key={i}>{v.word}: {v.definition} · {v.example}</p>)}</section>
}
function Desk({initial}:{initial?:Doc}){
 const {academic,framework,english}=useProgramme();
 const opts=useData<Config>(academic+"options/"),[p,page]=useState(1),[section,setSection]=useState("");
 const [filters,filter]=useState<Record<string,string>>({});
 const selected=section||(opts.data?.rights.author?"mine":opts.data?.rights.review?"review":"publication");
 const q=usePage<Row>(academic+"desk/?"+new URLSearchParams({...filters,section:selected,page:String(p)}),!!opts.data);
 const [doc,open]=useState<Doc|null>(initial??null),[form,edit]=useState<Content|null>(initial?.content??null),[kind,type]=useState<ItemKind>(initial?.kind??"resource"),[busy,wait]=useState(false),[error,fail]=useState<unknown>(),[message,say]=useState("");
 const [activity,compose]=useState<Definition|null>(null),[area,reviewArea]=useState("accuracy"),[comment,review]=useState("");
 const [revision,showRevision]=useState<number|null>(null);
 const [tab,tabs]=useState("Overview"),[revising,revise]=useState(false);
 const cfg=opts.data,editable=!doc||(doc.commands.includes("save")&&(!["published","archived"].includes(doc.state)||revising)),dirty=form&&JSON.stringify(form)!==JSON.stringify(doc?.content??blank());
 async function work(fn:()=>Promise<Doc>,feedback=""){wait(true);fail(null);say("");try{const next=await fn();open(next);revise(false);tabs("Overview");showRevision(null);edit(next.content);type(next.kind);review("");compose(null);say(feedback);void q.refetch()}catch(e){fail(e)}finally{wait(false)}}
 function change(k:string,v:unknown){if(form)edit({...form,[k]:v});say("")}
 function close(){if(dirty&&!window.confirm("Discard your unsaved changes?"))return;tabs("Overview");revise(false);edit(null);open(null);compose(null);showRevision(null);fail(null);say("")}
 function action(a:string){if(!form)return;if(a==="archive"&&!window.confirm("Remove this edition from discovery? Submitted learner records will be kept."))return;
 void work(async()=>(await api.post(academic+"desk/"+(doc?doc.id+"/":""),doc?{token:doc.token,action:a,...(a==="save"?{content:form}:a==="changes"?{area,comment}:{})}:{kind,content:form})).data.data,"Changes recorded.")}
 if(opts.isError)return <Failure error={opts.error} retry={opts.refetch}/>;
 if(!cfg)return <p role="status">Loading publishing workspace...</p>;
 const text=(key:string,label:string,required=false)=> <label key={key}><span>{label}<FieldMark required={required}/></span><textarea dir="auto" rows={key==="title"?1:2} className={input} required={required} value={String(form?.[key]??"")} onChange={e=>change(key,e.target.value)}/></label>;
 const select=(key:string,label:string,options:Record<string,string>)=><label><span>{label}<FieldMark required={key!=="entry_level"}/></span><select aria-required={key!=="entry_level"} className={input} value={String(form?.[key]??"")} onChange={e=>change(key,e.target.value)}>{Object.entries(options).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>;
 const multi=(name:string,rows:Option[],selected:string[],update:(v:string[])=>void,requirement?:"draft"|"publication")=><MaterialSelector requirement={requirement} name={name} rows={rows} selected={selected} update={update}/>;
 const units=form?.modules??[];
 function unit(index:number,patch:Partial<Unit>){change("modules",units.map((m,j)=>index===j?{...m,...patch}:m))}
 return <div className="space-y-4">{error!=null&&<Failure error={error}/>}<p role="status">{message}</p>
 {!form&&cfg.coverage&&<CoverageRegister levels={cfg.coverage}/>}
 {!form?<><nav aria-label="Editorial sections" className="flex flex-wrap gap-2">{Object.entries({
 ...(cfg.rights.author?{mine:"My contributions"}:{}),curricula:"Curricula",resources:"Resource library",questions:"Question bank",...(cfg.rights.review?{review:"Academic review"}:{}),...(cfg.rights.publish?{publication:"Publication queue"}:{}),history:"Publication history"
 }).map(([key,label])=><button type="button" key={key} aria-pressed={selected===key} className={selected===key?button:ui.action} onClick={()=>{setSection(key);page(1)}}>{label}</button>)}</nav>
 <form className="grid gap-3 sm:grid-cols-3" onSubmit={e=>{e.preventDefault();const data=new FormData(e.currentTarget);filter(Object.fromEntries(Array.from(data).flatMap(([k,v])=>typeof v==="string"&&v.trim()?[[k,v.trim()]]:[])));page(1)}}>
 <label><span>Material title<FieldMark required={false}/></span><input aria-required={false} className={input} name="q" maxLength={100} type="search"/></label>
 <label><span>Author name<FieldMark required={false}/></span><input aria-required={false} className={input} name="author" maxLength={100} type="search"/></label>
 {Object.entries({state:["Status",Object.entries(states)],level:[framework+" level",cfg.levels.map(v=>[v,v])],pathway:["Pathway",Object.entries(cfg.pathways)],skill:["Skill",cfg.skills.map(v=>[v,titleCase(v)])]} as Record<string,[string,string[][]]>).map(([key,[label,choices]])=><label key={key}><span>{label}<FieldMark required={false}/></span><select aria-required={false} name={key} className={input}><option value="">All</option>{choices.map(([v,t])=><option key={v} value={v}>{t}</option>)}</select></label>)}
 <label>Sort by<select name="sort" className={input}><option value="updated">Recently updated</option><option value="title">Title A to Z</option><option value="oldest">Oldest first</option></select></label>
 <div className="flex items-end gap-2"><button className={ui.action}>Apply filters</button><button type="reset" className={ui.action} onClick={()=>{filter({});page(1)}}>Clear filters</button></div></form>
 {cfg.manage_professions&&<Link className="btn-base btn-secondary" href="/language-learning/career-english/manage">Manage professional categories</Link>}
 {cfg.rights.author&&<button className={button} onClick={()=>{open(null);type("resource");edit({...blank(cfg.pathways),level:cfg.levels[0]});say("")}}><Plus size={16}/>New material</button>}
 {q.isError?<Failure error={q.error} retry={q.refetch}/>:q.isPending?<p>Loading materials...</p>:<><div className="divide-y divide-border">{q.data.rows.map(r=><button disabled={busy} key={r.id} className="flex w-full items-center justify-between gap-4 py-4 text-left" onClick={()=>work(async()=>(await api.get(academic+"desk/"+r.id+"/")).data.data)}><strong>{r.title}</strong><span>{titleCase(r.kind)} · {states[r.state]}</span></button>)}</div>{!q.data.count&&<p>No materials in your queue.</p>}<Pager count={q.data.count} page={p} set={page}/></>}</>:<>
 <button className={ui.action} onClick={close} disabled={busy}>Back to materials</button><h2 className="text-xl font-semibold">{doc?doc.title:"New academic material"}</h2>{doc&&<p>{states[doc.state]}</p>}
 <nav aria-label="Material sections" className="flex flex-wrap gap-1 border-b border-border pb-2">{([[LayoutList,"Overview"],[kind==="curriculum"?Layers:ClipboardList,kind==="curriculum"?"Curriculum and modules":"Activities and assessments"],...(doc?[[History,"Review and publication history"]] as const:[])] as [typeof Layers,string][]).map(([I,label])=>{const Icon=I;const labelText=label;return <button key={labelText} type="button" disabled={!!activity} aria-pressed={tab===labelText} className={tab===labelText?button:ui.action} onClick={()=>tabs(labelText)}><Icon size={16}/>{labelText}</button>})}</nav>
 {editable&&tab!=="Review and publication history"&&<RequiredFieldsKey/>}
 {!editable&&doc&&tab==="Overview"&&<section><p className="text-sm text-muted-foreground">{titleCase(kind)} · {form.level} · {form.skills.map(titleCase).join(", ")}</p><dl className="mt-4 grid gap-x-6 gap-y-3 sm:grid-cols-2">{Object.entries(form).filter(([k,v])=>typeof v==="string"&&v&&!["title","level","attachment"].includes(k)).map(([k,v])=><div key={k}><dt className="text-sm text-muted-foreground">{titleCase(k)}</dt><dd className="whitespace-pre-line">{String(v)}</dd></div>)}{([[form.professional_categories,cfg.professions,"Professional categories"],[form.professional_courses,cfg.professional_courses,"Reviewed courses"]] as [unknown,Option[],string][]).map(([ids,options,label])=>Array.isArray(ids)&&ids.length>0?<div key={label}><dt className="text-sm text-muted-foreground">{label}</dt><dd>{ids.map(id=>options.find(r=>r.id===id)?.title??"Previously linked item").join(", ")}</dd></div>:null)}</dl>
{([[form.related,cfg.resources,"Related resources"],[form.bank,cfg.bank,"Reviewed questions"],[form.attachment?[form.attachment]:[],cfg.attachments,"Supporting file"]] as [unknown,Option[],string][]).map(([ids,options,label])=>Array.isArray(ids)&&ids.length>0?<p key={label}><strong>{label}: </strong>{ids.map(id=>options.find(r=>r.id===id)?.title??"Previously linked item").join(", ")}</p>:null)}
 {doc.commands.includes("save")&&<button className={ui.action} onClick={()=>revise(true)}>Edit next draft</button>}</section>}
 {!editable&&tab==="Curriculum and modules"&&<ol className="divide-y">{units.map((m,i)=><li className="py-3" key={i}><strong>{i+1}. {m.title}</strong><p>{m.objective}</p>{m.resources.map(id=><p className="text-sm text-muted-foreground" key={id}>{cfg.resources.find(r=>r.id===id)?.title??"Previously linked material"}</p>)}</li>)}</ol>}
 {editable&&tab!=="Review and publication history"&&<fieldset disabled={busy||!!activity} className="grid gap-4 sm:grid-cols-2"><legend className="my-3 font-semibold">Material details</legend>
 {tab==="Overview"&&<>
 {!doc&&<label><span>Material type<FieldMark required={true}/></span><select aria-required={true} className={input} value={kind} onChange={e=>{type(e.target.value as ItemKind);edit({...blank(cfg.pathways),level:cfg.levels[0]})}}>{["resource","curriculum","question"].map(k=><option key={k}>{k}</option>)}</select></label>}
 {text("title","Title",true)}{select("pathway","Learning pathway",cfg.pathways)}{select("level","Recommended "+framework+" level",Object.fromEntries(cfg.levels.map(l=>[l,l])))}
 {multi("Skills · first selected is the main skill",cfg.skills.map(id=>({id,title:titleCase(id)})),form.skills,v=>change("skills",v),"draft")}
 {kind!=="question"&&multi("Professional categories",cfg.professions,(form.professional_categories as string[])??[],v=>change("professional_categories",v),Array.isArray(form.professional_courses)&&form.professional_courses.length>0?"publication":undefined)}
 {kind==="curriculum"&&multi("Reviewed LMS courses",cfg.professional_courses,(form.professional_courses as string[])??[],v=>change("professional_courses",v))}
 {text("description","Description")}{text("objective","Learning objective",true)}{text("topic","Topic")}{text("source","Content source",true)}{text("licence","Licence or permission",true)}
</>}
 {tab!=="Overview"&&<>
 {kind==="resource"&&<label><span>Assessed attempts allowed<FieldMark required={true}/></span><select aria-required={true} className={input} value={Number(form.attempt_limit??3)} onChange={e=>change("attempt_limit",Number(e.target.value))}><option value={2}>2 attempts</option><option value={3}>3 attempts</option></select><small>Applies only to independent activities with objectively scored questions.</small></label>}
 {kind==="curriculum"&&<>{text("audience","Intended learners",true)}{select("entry_level","Entry level",Object.fromEntries(["",...cfg.levels].map(l=>[l,l||"Not specified"])))}{text("prerequisite","Prerequisites")}{text("completion","Completion requirements",true)}
 <div className="space-y-3 sm:col-span-2">{units.map((m,i)=><fieldset className="grid gap-3 rounded-md border border-border p-4 sm:grid-cols-2" key={i}><legend className="px-1 font-semibold">Module {i+1}</legend><label><span>Module title<FieldMark required={true}/></span><input aria-required={true} className={input} value={m.title} onChange={e=>unit(i,{title:e.target.value})}/></label><label><span>Module objective<FieldMark required={true}/></span><input aria-required={true} className={input} value={m.objective} onChange={e=>unit(i,{objective:e.target.value})}/></label>{multi("Courses and activities",cfg.resources,m.resources,v=>unit(i,{resources:v}),"publication")}<button className={ui.action} disabled={!i} onClick={()=>{const next=[...units];[next[i-1],next[i]]=[next[i],next[i-1]];change("modules",next)}}><ArrowUp size={15}/>Move earlier</button> <button className={ui.action} onClick={()=>change("modules",units.filter((_,j)=>j!==i))}><Trash2 size={15}/>Remove module</button></fieldset>)}<button className={ui.action} disabled={units.length>=24} onClick={()=>change("modules",[...units,{title:"",objective:"",resources:[]}])}><Plus size={15}/>Add module</button></div></>}
 {kind==="resource"&&<>{text("guidance","Private teacher guidance")}{text("preparation","Preparation guidance")}{form.skills.includes("grammar")&&["rules","examples","mistakes","corrected"].map((k,i)=>text(k,["Grammar rules","Correct examples","Common mistakes","Corrected examples"][i]+""))}
 {form.skills.includes("vocabulary")&&["part_of_speech","usage","related_words"].map((k,i)=>text(k,["Part of speech","Usage notes","Related words"][i]+""))}
 {form.skills.includes("listening")&&english&&<>{text("audio","Reviewed audio asset name",true)}{text("transcript","Post-submission transcript")}</>}
 {multi("Related resources",cfg.resources,form.related??[],v=>change("related",v))}{multi("Additional reviewed questions",cfg.bank,form.bank??[],v=>change("bank",v))}
 <label><span>Reviewed supporting file<FieldMark required={!english&&form.skills[0]==="listening"}/></span><select aria-required={!english&&form.skills[0]==="listening"} className={input} value={form.attachment??""} onChange={e=>change("attachment",e.target.value||null)}><option value="">None</option>{cfg.attachments.map(r=><option key={r.id} value={r.id}>{r.title}</option>)}</select></label></>}
 {kind==="question"&&select("difficulty","Difficulty",{"":"Choose difficulty",introductory:"Introductory",standard:"Standard",stretch:"Stretch"})}
 {kind!=="curriculum"&&<div><label><span>Activity format<FieldMark required={true}/></span><select aria-required={true} className={input} value={kind==="question"?"grammar":form.definition?.kind??"quiz"} disabled={kind==="question"} onChange={e=>change("definition",{...empty(e.target.value as Kind),title:form.title})}>{Object.entries(kinds).map(([k,v])=><option value={k} key={k}>{v}</option>)}</select></label>
 <button className={ui.action} onClick={()=>compose(kind==="question"?{...empty("grammar"),title:form.title,content:{questions:form.question?[form.question]:empty("grammar").content.questions}}:form.definition??{...empty("quiz"),title:form.title})}><BookOpen size={16}/>Edit {kind==="question"?"question":"activity"}</button></div>}</>}</fieldset>}
 {activity&&<ActivityEditor academic single={kind==="question"} initial={form.definition??empty(activity.kind)} d={activity} set={compose} issues={{}} retry={null} busy={busy} save={v=>{if(kind==="question")change("question",v.content.questions?.[0]);else change("definition",v);compose(null)}} cancel={()=>compose(null)}/>}
 {doc?.commands.includes("changes")&&<fieldset className="grid gap-3 sm:grid-cols-2"><legend>Review comments</legend><RequiredFieldsKey/><label><span>Review area<FieldMark required={true}/></span><select aria-required={true} value={area} className={input} onChange={e=>reviewArea(e.target.value)}>{["accuracy","alignment","rights","accessibility","completeness"].map(k=><option key={k}>{k}</option>)}</select></label><label><span>Changes needed<FieldMark required={true}/></span><textarea aria-required={true} className={input} value={comment} onChange={e=>review(e.target.value)}/></label></fieldset>}
 {doc&&!editable&&tab==="Activities and assessments"&&<section><h3 className="font-semibold">Activity and answer configuration</h3>{doc.content.definition?.instructions}<ul>{(doc.content.definition?.content.questions??(doc.content.question?[doc.content.question]:[])).map((v,i)=><li key={i}><strong>{v.prompt}</strong><p>{v.choices.join(" · ")}</p><p>Answer: {v.expected?.join(", ")||"Teacher review"}</p><p>{v.explanation}</p></li>)}</ul><p className="whitespace-pre-line">{doc.content.definition?.content.passage??doc.content.definition?.content.topic}</p>{doc.content.definition?.content.cards?.map((v,i)=><p key={i}>{v.word}: {v.definition} · {v.example}</p>)}</section>}
 <div className="flex flex-wrap gap-3">{(doc?.commands??["save"]).filter(a=>a!=="save"||editable).map(a=><button className={a==="save"?button:ui.action} key={a} disabled={busy||!!activity||(!form.title.trim())||(a!=="save"&&!!dirty)||(a==="changes"&&!comment.trim())} onClick={()=>action(a)}>{labels[a]}</button>)}</div>
 {doc&&tab==="Review and publication history"&&<section className="space-y-3">{doc.releases.map(r=><button className={ui.action} key={r.number} onClick={()=>showRevision(revision===r.number?null:r.number)} aria-expanded={revision===r.number}>Edition {r.number} · {new Date(r.created_at).toLocaleString()}</button>)}{revision!==null&&<Revision id={doc.id} number={revision}/>} <ol className="divide-y">{[...doc.history].reverse().map((h,i)=><li className="py-2" key={i}><strong>{titleCase(h.action)}</strong>{h.actor_name&&" · "+h.actor_name} · {new Date(h.created_at).toLocaleString()} {h.area&&titleCase(h.area)} {h.comment&&<p>{h.comment}</p>}</li>)}</ol></section>}</>}</div>
}
function LinkedMaterial({id}:{id:string}){
 const {academic}=useProgramme();
 const result=useData<Doc>(academic+"desk/"+id+"/");
 if(result.isError)return <Failure error={result.error} retry={result.refetch}/>;
 if(!result.data)return <p role="status">Checking material access...</p>;
 return <Desk initial={result.data}/>;
}
function Entry(){
 const id=useSearchParams().get("material");
 return id&&/^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(id)?<LinkedMaterial key={id} id={id}/>:<Desk/>;
}
export default function AcademicDesk(){const {english,name}=useProgramme();return <Shell title={english?"Academic publishing":name+" academic publishing"} role="signed-in"><Suspense fallback={<p role="status">Loading materials...</p>}><Entry/></Suspense></Shell>}
