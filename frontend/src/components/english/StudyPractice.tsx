"use client";
import {useProgramme} from "./Programme";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {BookOpen,NotebookPen,History as HistoryIcon,ArrowRight,ArrowLeft,Mic,Headphones,SpellCheck,AudioLines,PenLine,BookMarked,Save,Target,type LucideIcon,CheckCircle2,RotateCcw} from "lucide-react";
import study from "./StudyWorkspace.module.css";
import ui from "./WorkspaceUI.module.css";
import {useEffect,useState} from "react";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {useMutation,useQuery} from "@tanstack/react-query";
import api from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {Shell,Pager,Failure,input,button,textLink,titleCase} from "./Shell";
import {base,box,root,usePage,useData,type Attempt,type AttemptPolicy,type Resource} from "./StudyData";
import {SaveStudyWord} from "./SaveStudyWord";
import {PrivateRehearsal} from "./LessonChatFiles";

export function StartPractice({id,label="Open practice"}:{id:string;label?:string}){
 const {base,root}=useProgramme();
 const router=useRouter(),user=useAuthStore(s=>s.user);
 const eligible=useQuery({queryKey:["practice-allowance",base,user?.id,id],enabled:user?.role==="student",retry:false,queryFn:async()=>((await api.get(base+"practice/"+id+"/start/")).data.data as {policy:AttemptPolicy|null})});
 const policy=eligible.data?.policy;
 const m=useMutation({mutationFn:async()=>(await api.post(base+"practice/"+id+"/start/")).data.data as Attempt,onSuccess:a=>router.push(root+"/practice/attempt/"+a.id)});
 return !user?<Link className={textLink} href={"/login?next="+encodeURIComponent(root+"/practice")}>Sign in to practise</Link>:user.role!=="student"?null:eligible.isError?<Failure error={eligible.error} retry={eligible.refetch}/>:<>{policy&&<small>{policy.released?"Assessment finished. Further study is ungraded.":policy.remaining+" of "+policy.limit+" assessed attempts available."}</small>}{policy?.remaining===0?<Link className={ui.action} href={root+"/practice/history"}>Review answers</Link>:<button className={button} disabled={m.isPending||!eligible.data} onClick={()=>m.mutate()}>{label}</button>}{m.isError&&<Failure error={m.error}/>}</>
}
const fields={level:"A1 A2 B1 B2 C1 C2",objective:"general conversation business academic professional interviews international_students developers data_analysts ielts toefl",category:"general conversation business academic interviews exam_preparation general_exam ielts toefl grammar vocabulary reading listening speaking writing pronunciation"};
type Lookup = {mode:"practice"|"courses";category?:string;level?:string};
function Catalogue({mode,category,level}:Lookup){
 const [filters,set]=useState<Record<string,string>>(()=> {
   const selected:Record<string,string>={};
   if(category&&fields.category.split(" ").includes(category))selected.category=category;
   if(level&&fields.level.split(" ").includes(level))selected.level=level;
   return selected;
 }),[p,page]=useState(1);
 const params=new URLSearchParams({...filters,page:String(p)});
 const q=usePage<Resource>(base+mode+"/?"+params);
 return <>{mode==="practice"&&<div className={ui.heading}><Link className={ui.action} href={root+"/practice/history"}><HistoryIcon size={16} aria-hidden/>Practice history</Link></div>}<div className="mb-5 grid gap-3 sm:grid-cols-3">{Object.entries(fields).map(([key,list])=><label key={key}><span>{titleCase(key)}<FieldMark required={false}/></span><select aria-required={false} className={input} value={filters[key]??""} onChange={e=>{const next={...filters};if(e.target.value)next[key]=e.target.value;else delete next[key];set(next);page(1)}}><option value="">All</option>{list.split(" ").map(v=><option value={v} key={v}>{titleCase(v)}</option>)}</select></label>)}</div>
 {q.isPending?<p role="status">Loading study resources...</p>:q.isError?<Failure error={q.error} retry={q.refetch}/>:<><div className="grid sm:grid-cols-2 gap-4">{q.data.rows.map(r=><article className={box} key={r.id}><span className={ui.trail}>{mode==="courses"?<BookOpen aria-hidden size={17}/>:<NotebookPen aria-hidden size={17}/>} {mode==="courses"?"English course":"Practice set"}</span><small>{r.demo?"Local demo · ":""}{r.level} · {titleCase(r.category)}</small><h2 className="text-lg font-semibold">{r.title}</h2>{r.edition_label&&<p className="text-sm text-muted-foreground">{r.edition_label}</p>}<p>Learning objective: {titleCase(r.objective)}</p>{r.href?<Link href={r.href} className={ui.action}>View course <ArrowRight size={15} aria-hidden/></Link>:<StartPractice id={r.id}/>}</article>)}</div>{!q.data.count&&<p>No available {mode==="courses"?"English courses":"practice activities"} match these filters.</p>}<Pager page={p} count={q.data.count} set={page}/></>}</>
}
export function StudyCatalogue(props:Lookup){return <Shell title={props.mode==="courses"?"English courses":"Independent English practice"}><Catalogue key={[props.category,props.level].join(":")} {...props}/></Shell>}
function History(){
 const {base,root}=useProgramme();
 const [p,set]=useState(1),q=usePage<Attempt>(base+"attempts/?page="+p);
 return <>{q.isPending?"Loading practice history...":q.isError?<Failure error={q.error} retry={q.refetch}/>:<>{q.data.rows.map(a=><article className={ui.advice} key={a.id}><Link className={ui.trail} href={root+"/practice/attempt/"+a.id}>{a.title}</Link><p>{a.submitted?"Finished":"In progress"} · {new Date(a.date).toLocaleString()}{a.result?.possible?" · "+a.result.correct+"/"+a.result.possible+" objective answers correct":""}</p></article>)}{!q.data.count&&<p>No practice attempts yet.</p>}<Pager page={p} set={set} count={q.data.count}/></>}</>
}
export function PracticeHistory(){return <Shell role="student" title="Practice history"><History/></Shell>}
function ListeningAudio({id}:{id:string}){
 const [url,set]=useState(""),[loading,wait]=useState(false),[error,fail]=useState(false);
 useEffect(()=>()=>{if(url)URL.revokeObjectURL(url)},[url]);
 useEffect(()=>{
   const controller=new AbortController();
   if(loading)api.get(base+"attempts/"+id+"/audio/",{signal:controller.signal,responseType:"blob"}).then(r=>{
     if(!controller.signal.aborted){set(URL.createObjectURL(r.data));wait(false)}
   }).catch(()=>{if(!controller.signal.aborted){fail(true);wait(false)}});
   return ()=>controller.abort();
 },[id,loading]);
 return url?<audio controls src={url} aria-label="Listening exercise"/>:<><button className={ui.action} disabled={loading} onClick={()=>{fail(false);wait(true)}}>{loading?"Loading audio...":error?"Retry audio":"Load listening audio"}</button>{error&&<p role="alert">The recording could not be loaded.</p>}</>
}
function Editor({attempt:a,onSave}:{attempt:Attempt;onSave:(a:Attempt)=>void}){
 const {base,root,english}=useProgramme();
 const [answers,set]=useState(a.answers),[notice,say]=useState(""),c=a.content;
 const [check,setCheck]=useState(false);
 const missing=(i:number)=>!a.submitted&&!(Array.isArray(answers[i])?answers[i].length:String(answers[i]??"").trim().length);
 function finish(){
   setCheck(true);
   const count=c.questions?.length??1;
   for(let i=0;i<count;i++)if(missing(i)){
     document.querySelector<HTMLElement>('[data-practice-response="'+i+'"]')?.focus();
     return;
   }
   m.mutate(true);
 }
 const m=useMutation({mutationFn:async(submit:boolean)=>(await api.put(base+"attempts/"+a.id+"/",{version:a.version,submit,answers})).data.data as Attempt,onSuccess:v=>{onSave(v);say(v.submitted?"Practice finished.":"Draft saved.")}});
 const change=(i:number,v:string|string[])=>{const next=Array.from({length:Math.max(answers.length,i+1)},(_,j)=>answers[j]??"");next[i]=v;set(next);say("")};
 const icons:Record<string,LucideIcon>={reading:BookOpen,writing:PenLine,speaking:Mic,listening:Headphones,grammar:SpellCheck,vocabulary:BookMarked,pronunciation:AudioLines};
 const Icon=icons[a.category||a.kind]??NotebookPen;
 return <div className={study.stack} data-study-workspace>{!a.submitted&&<RequiredFieldsKey/>}<nav className={study.bar} aria-label="Practice navigation"><Link className={ui.action} href={root+"/practice"}><ArrowLeft size={16} aria-hidden/>Independent practice</Link><Link href={root+"/practice/history"} className={ui.action}><HistoryIcon size={16} aria-hidden/>Practice history</Link></nav>
 <header><p className={study.type}><Icon size={17} aria-hidden/>{titleCase(a.category||a.kind)} · {a.submitted?"Finished":"In progress"}</p><h2 className="mt-1 text-2xl">{a.title}</h2>
 {a.objective&&<p className={study.facts}><Target size={16} aria-hidden/>Learning objective: {titleCase(a.objective)}</p>}</header>
 {a.instructions&&<section className={study.section}><h3>Instructions</h3><p>{a.instructions}</p></section>}{a.policy&&<p role="status">{a.result?.mode==="revision"||(!a.submitted&&a.policy.released)?"Ungraded revision":a.result?.number?"Attempt "+a.result.number+" of "+a.policy.limit:!a.submitted?"Attempt "+(a.policy.used+1)+" of "+a.policy.limit:"Historical submission"} · {a.policy.released?"Assessment finished":a.policy.remaining+" assessed attempts remaining"}</p>}
 {a.audio&&(a.audio.startsWith("/api/v1/english/study/attempts/")?<ListeningAudio id={a.id}/>:<audio controls src={a.audio}/>)}
 {c.passage&&<section><h3>{c.passage_title}</h3><p className="whitespace-pre-line">{c.passage}</p><p>{c.vocabulary}</p></section>}
 {c.topic&&<section className={study.task}><h3 className="font-semibold">{c.topic}</h3>{c.duration_minutes&&<p>Suggested practice time: {c.duration_minutes} minutes</p>}{c.expressions&&<p>{c.expressions}</p>}{c.criteria&&<p><strong>Self-review criteria: </strong>{c.criteria.replace(/^teacher review:\s*/i,"")}</p>}</section>}
 {!a.submitted&&a.kind==="speaking"&&<PrivateRehearsal/>}
 {c.cards?.map((v,i)=><details className={box} key={i}><summary>{v.word}</summary><p>{v.definition}</p><p>{v.example}</p><p>{v.pronunciation}</p>{english&&a.submitted&&<SaveStudyWord origin="attempt" revision={a.id} index={i}/>}</details>)}
 <fieldset disabled={Boolean(a.submitted)||m.isPending} className={study.answers}>{c.questions?c.questions.map((q,i)=><fieldset key={i}><legend className="mb-2 font-medium">{i+1}. {q.prompt}{!a.submitted&&<FieldMark required/>}</legend><p id={"instruction-"+i} className="mb-2 text-sm">{({blank:"Enter the missing word or expression only.",choice:"Select one correct answer.",boolean:"Select one correct answer.",multi:"Select all correct answers.",correction:"Write the corrected sentence.",construction:"Write the complete sentence.",short:"Write your response in complete sentences."} as Record<string,string>)[q.kind]??"Write your response."}</p>{q.choices.length?q.choices.map(v=>{const many=q.kind==="multi",arr=Array.isArray(answers[i])?answers[i] as string[]:[];return <label key={v} className="block"><input type={many?"checkbox":"radio"} data-practice-response={i} aria-invalid={check&&missing(i)} aria-describedby={check&&missing(i)?"practice-error-"+i:undefined} name={"q"+i} checked={many?arr.includes(v):answers[i]===v} onChange={e=>change(i,many?(e.target.checked?[...arr,v]:arr.filter(k=>k!==v)):v)}/> {v}</label>}):q.kind==="blank"?<input type="text" className={input+" max-w-xs"} aria-required={!a.submitted} aria-label={q.prompt} data-practice-response={i} aria-invalid={check&&missing(i)} aria-describedby={"instruction-"+i+(check&&missing(i)?" practice-error-"+i:"")} value={answers[i]??""} maxLength={2400} onChange={e=>change(i,e.target.value)}/>:<textarea data-practice-response={i} aria-invalid={check&&missing(i)} aria-describedby={"instruction-"+i+(check&&missing(i)?" practice-error-"+i:"")} aria-required={!a.submitted} aria-label={q.prompt} maxLength={2400} className={input} value={answers[i]??""} onChange={e=>change(i,e.target.value)}/>}
 {check&&missing(i)&&<p className="native-field-error" id={"practice-error-"+i}>Answer this question before finishing.</p>}{a.submitted&&<dl className={ui.advice}><div><dt>Your answer</dt><dd>{Array.isArray(answers[i])?(answers[i] as string[]).join(", "):answers[i]}</dd></div><div><dt>Result</dt><dd>{a.result?.results[i]===null?"For self-review":a.result?.results[i]?<><CheckCircle2 size={16} className="inline" aria-hidden/> Correct</>:<><RotateCcw size={16} className="inline" aria-hidden/> Needs correction</>}</dd></div>{!!q.expected?.length&&<div><dt>Accepted answer</dt><dd>{q.expected.join(" / ")}</dd></div>}{q.hint&&<div><dt>Hint</dt><dd>{q.hint}</dd></div>}{q.explanation&&<div><dt>Explanation</dt><dd>{q.explanation}</dd></div>}</dl>}</fieldset>):<label><span>Your reflection<FieldMark required={true}/></span><textarea data-practice-response="0" aria-invalid={check&&missing(0)} aria-describedby={check&&missing(0)?"practice-reflection-error":undefined} aria-required={true} className={input} maxLength={2400} value={answers[0]??""} onChange={e=>change(0,e.target.value)}/>{check&&missing(0)&&<span id="practice-reflection-error" className="native-field-error">Add a short reflection before finishing.</span>}</label>}</fieldset>
 {a.submitted?<><p>{a.result?.possible?a.result.correct+" of "+a.result.possible+" objective answers correct.":"Self-review complete. No automatic score."}</p>{a.transcript&&<details><summary>Listening transcript</summary><p>{a.transcript}</p></details>}{english&&a.policy?.released&&<nav className={ui.tools} aria-label="Revision options"><Link className={ui.action} href={root+"/practice?category=grammar"}>Review grammar</Link><Link className={ui.action} href={root+"/vocabulary"}>Review vocabulary</Link><Link className={ui.action} href={root+"/continue"}>Continue learning</Link></nav>}{a.retired?<p>This edition is no longer accepting new attempts.</p>:a.policy?.released?null:<StartPractice id={a.resource} label="Practise again"/>}</>:<div className={study.actions}><button className={ui.action} disabled={m.isPending} onClick={()=>m.mutate(false)}><Save size={16} aria-hidden/>Save draft</button><button className={button} disabled={m.isPending} onClick={finish}>Finish practice</button></div>}
 <p role="status">{notice}</p>{m.isError&&<Failure error={m.error}/>}</div>
}
function AttemptBody({id}:{id:string}){const {base}=useProgramme();const q=useData<Attempt>(base+"attempts/"+id+"/"),[saved,set]=useState<Attempt|null>(null);
 return <>{q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?"Loading activity...":<Editor key={id} attempt={saved??q.data} onSave={set}/>}</>}
export function PracticeAttempt({id}:{id:string}){const {name}=useProgramme();return <Shell title={name+" practice"} role="student"><AttemptBody key={id} id={id}/></Shell>}
