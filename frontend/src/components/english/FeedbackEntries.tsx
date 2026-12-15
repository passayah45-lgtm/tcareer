import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";
import {useId,useRef,useState} from "react";
import {Plus, Trash2, ListChecks, MessageSquarePlus} from "lucide-react";
import {button,input,textLink,titleCase} from "./Shell";

type Entry=Record<string,string>;
export type ExtraFeedback={skills?:Entry[];corrections?:Entry[];words?:Entry[];resource?:string};
export type Content=ExtraFeedback & {[key:string]:string|Entry[]|undefined};
export const fields:Record<string,string>={topic:"Lesson topic",summary:"Lesson summary",objectives:"Learning objectives",topics:"Topics covered",strengths:"Learner strengths",improve:"Areas for improvement",feedback:"General feedback",vocabulary:"Vocabulary covered",grammar:"Grammar covered",speaking:"Speaking observations",listening:"Listening observations",reading:"Reading observations",writing:"Writing observations",pronunciation:"Pronunciation observations",practice:"Recommended practice",next_topic:"Suggested next lesson topic"};
const skills=["speaking","listening","reading","writing","grammar","vocabulary","pronunciation"];
const assessments=["Not assessed","Strength demonstrated","Developing","Needs more practice"];
const resources:Record<string,string>={"Teaching pages and notes":"#teaching-pages","Released activities and results":"#lesson-activities","Shared resources":"#shared-resources"};
const language=["grammar","vocabulary","speaking","listening","reading","writing","pronunciation"];
const suggestions=["Good participation during the lesson.","Needs more speaking practice.","Demonstrated understanding of the topic.","Continue reviewing the vocabulary covered.","Focus on sentence construction.","Practice pronunciation regularly."];
const entries={
  corrections:{label:"Grammar correction",fields:{original:["Original sentence",500],corrected:["Corrected sentence",500],explanation:["Explanation",1000],topic:["Grammar topic",120],practice:["Suggested practice",500]},required:["original","corrected","explanation"],limit:20},
  words:{label:"Vocabulary entry",fields:{word:["Word or expression",160],definition:["Meaning",1000],example:["Example sentence",1000],pronunciation:["Pronunciation guidance",180],usage:["Usage notes",500],practice:["Vocabulary practice",500]},required:["word","definition","example"],limit:24}
} as const;
const kinds=["corrections","words"] as const;
type Kind=typeof kinds[number];
const labelClass="grid min-w-0 gap-1 text-sm font-medium";
const frame="grid min-w-0 gap-3 rounded-md border p-3";

export function FeedbackEntries({value}:{value:ExtraFeedback}){
  const reviewed=value.skills?.filter(r=>r.assessment!=="Not assessed"||r.explanation);
  return <>{!!reviewed?.length&&<section className="my-3"><h3 className="font-semibold">Skills reviewed</h3><dl className="grid gap-2 sm:grid-cols-2">{reviewed.map(r=><div key={r.skill}><dt>{titleCase(r.skill)}</dt><dd>{r.assessment}{r.explanation&&<p className="whitespace-pre-wrap break-words">{r.explanation}</p>}</dd></div>)}</dl></section>}
    {kinds.map(k=>(value[k]??[]).map((row,i)=><section className="my-3 border-t pt-2" key={k+i}><h3 className="font-semibold">{entries[k].label} {i+1}</h3><dl className="grid gap-2 sm:grid-cols-2">{Object.entries(entries[k].fields).map(([field,[label]])=>row[field]&&<div key={field}><dt className="text-sm">{label}</dt><dd className="whitespace-pre-wrap break-words">{row[field]}</dd></div>)}</dl></section>))}
    {value.resource&&resources[value.resource]&&<a className={textLink} href={resources[value.resource]}>{value.resource}</a>}</>;
}

export function QuickFeedback({value,onChange}:{value:Content;onChange:(next:Content)=>void}){
  const prefix=useId(),root=useRef<HTMLDivElement>(null);
  const [chooser,choose]=useState(false),[kind,pick]=useState(""),[subject,setSubject]=useState("speaking");
  const [visible,show]=useState<string[]>([]),[explanations,explain]=useState<string[]>([]);
  const [notice,tell]=useState("");
  const rows=value.skills??[];
  function setSkill(skill:string,patch:Entry){
    const updated:Entry={skill,assessment:"Not assessed",...rows.find(r=>r.skill===skill),...patch};
    const next=rows.filter(r=>r.skill!==skill);
    if(updated.assessment!=="Not assessed"||updated.explanation)next.push(updated);
    onChange({...value,skills:next});
  }
  function removeField(key:string){
    const next={...value};delete next[key];onChange(next);show(visible.filter(v=>v!==key));
  }
  function changeRows(k:Kind,items:Entry[]){onChange({...value,[k]:items});}
  function add(){
    if(!kind)return;
    if(kind==="corrections"||kind==="words"){
      const items=value[kind]??[];if(items.length>=entries[kind].limit)return;
      changeRows(kind,[...items,{}]);
    }else if(kind==="explanation")explain([...new Set([...explanations,subject])]);
    else show([...new Set([...visible,kind==="language"?subject:kind])]);
    const target=kind==="language"?subject:kind==="explanation"?"explain-"+subject:kind==="words"||kind==="corrections"?kind+"-"+(value[kind]?.length??0):kind;
    tell("Feedback field ready.");choose(false);pick("");
    requestAnimationFrame(()=>root.current?.querySelector<HTMLElement>('[data-entry="'+target+'"] textarea, [data-entry="'+target+'"] select')?.focus());
  }
  const remove=(name:string,fn:()=>void)=><button type="button" className={textLink+" inline-flex items-center gap-1 justify-self-start text-sm"} aria-label={"Remove "+name} onClick={fn}><Trash2 size={14} aria-hidden/>Remove</button>;
  return <div className="space-y-4" ref={root}>
    <fieldset><legend className="font-semibold"><ListChecks className="mr-2 inline text-primary" aria-hidden size={18}/>Quick skill assessments</legend>
      <p className="mb-2 text-sm text-muted-foreground">Optional. Assess only the skills you observed.</p>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">{skills.map(s=><div key={s} className="grid min-w-0 grid-cols-[minmax(6rem,1fr)_minmax(0,1.8fr)] items-center gap-1 text-sm font-medium sm:grid-cols-1"><label htmlFor={prefix+s}>{titleCase(s)}</label><select id={prefix+s} className={input+" min-w-0"} value={rows.find(r=>r.skill===s)?.assessment??"Not assessed"} onChange={e=>setSkill(s,{assessment:e.target.value})}>{assessments.map(a=><option key={a}>{a}</option>)}</select></div>)}</div>
    </fieldset>
    <section className="space-y-3 border-t pt-3"><RequiredFieldsKey/><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold"><MessageSquarePlus className="mr-2 inline text-primary" aria-hidden size={17}/>Personalized additions</h3>
      <button type="button" className={button} aria-expanded={chooser} onClick={()=>{choose(!chooser);tell("");}}><Plus size={16} aria-hidden/> Add Feedback</button></div>
      {chooser&&<div className={frame}><label className={labelClass}>Feedback type<select autoFocus className={input} value={kind} onChange={e=>pick(e.target.value)}><option value="">Choose a type</option>
        {Object.entries(fields).filter(([k])=>!language.includes(k)).map(([k,l])=><option key={k} value={k}>{l}</option>)}
        <option value="language">Language observations</option><option value="explanation">Skill assessment explanation</option>
        {kinds.map(k=><option key={k} value={k} disabled={(value[k]?.length??0)>=entries[k].limit}>{entries[k].label}</option>)}<option value="resource">Linked practice resource</option></select></label>
        {(kind==="language"||kind==="explanation")&&<div className={labelClass}><label htmlFor={prefix+"subject"}>Skill</label><select id={prefix+"subject"} className={input} value={subject} onChange={e=>setSubject(e.target.value)}>{skills.map(s=><option key={s} value={s}>{titleCase(s)}</option>)}</select></div>}
        <button type="button" className={button+" justify-self-start"} disabled={!kind} onClick={add}>Use this type</button></div>}
      {Object.entries(fields).filter(([k])=>visible.includes(k)||Boolean(value[k])).map(([k,l])=><div key={k} className={frame} data-entry={k}>
        {k==="feedback"&&<label className={labelClass}><span>Suggested wording<FieldMark required={false}/></span><select aria-required={false} className={input} value="" onChange={e=>onChange({...value,feedback:[value.feedback,e.target.value].filter(Boolean).join("\n")})}><option value="">Choose a suggestion</option>{suggestions.map(s=><option key={s}>{s}</option>)}</select></label>}
        <div className={labelClass}><label htmlFor={prefix+"text-"+k}><span>{l}<FieldMark required={false}/></span></label><textarea aria-required={false} id={prefix+"text-"+k} className={input} rows={2} maxLength={k==="topic"?160:2500} value={String(value[k]??"")} onChange={e=>{show(v=>v.includes(k)?v:[...v,k]);onChange({...value,[k]:e.target.value});}}/></div>{remove(l,()=>removeField(k))}</div>)}
      {skills.filter(s=>explanations.includes(s)||rows.find(r=>r.skill===s)?.explanation).map(s=><div key={s} className={frame} data-entry={"explain-"+s}><label className={labelClass}><span>{titleCase(s)} explanation<FieldMark required={false}/></span><textarea aria-required={false} className={input} rows={2} maxLength={1000} value={rows.find(r=>r.skill===s)?.explanation??""} onChange={e=>{explain(v=>v.includes(s)?v:[...v,s]);setSkill(s,{explanation:e.target.value});}}/></label>{remove(s+" explanation",()=>{explain(explanations.filter(v=>v!==s));setSkill(s,{explanation:""});})}</div>)}
      {kinds.map(k=>(value[k]??[]).map((r,i)=><fieldset key={k+i} className={frame} data-entry={k+"-"+i}><legend className="px-1 font-semibold">{entries[k].label} {i+1}</legend><div className="grid gap-2 sm:grid-cols-2">
        {Object.entries(entries[k].fields).map(([f,[l,max]])=><div className={labelClass} key={f}><label htmlFor={prefix+k+i+f}><span>{l}<FieldMark required={(entries[k].required as readonly string[]).includes(f)}/></span></label><textarea aria-required={(entries[k].required as readonly string[]).includes(f)} id={prefix+k+i+f} className={input} rows={2} maxLength={max} value={r[f]??""} onChange={e=>changeRows(k,(value[k]??[]).map((item,j)=>i===j?{...item,[f]:e.target.value}:item))}/></div>)}
        </div>{remove(entries[k].label+" "+(i+1),()=>changeRows(k,(value[k]??[]).filter((_,j)=>i!==j)))}</fieldset>))}
      {(visible.includes("resource")||value.resource)&&<div className={frame} data-entry="resource"><label className={labelClass}><span>Practice resource<FieldMark required={false}/></span><select aria-required={false} className={input} value={value.resource??""} onChange={e=>onChange({...value,resource:e.target.value})}><option value="">No linked resource</option>{Object.keys(resources).map(r=><option key={r}>{r}</option>)}</select></label>{remove("practice resource",()=>removeField("resource"))}</div>}
      <span className="sr-only" role="status">{notice}</span>
    </section></div>;
}
