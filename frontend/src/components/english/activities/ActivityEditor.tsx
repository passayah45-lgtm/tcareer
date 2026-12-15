"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useEffect,useId,useRef,useState} from "react";
import {Plus, Trash2} from "lucide-react";
import {card, formats, kinds, question, type Answer, type Definition, type Format, type Question} from "./types";
import {ActivitySheet} from "./ActivitySheet";
import {AcademicPicker} from "../AcademicPicker";
import css from "./Activities.module.css";

export function ActivityEditor({initial,d,set,busy,issues,retry,save,cancel,homework=false,academic=false,single=false,reuse}:{homework?:boolean;academic?:boolean;single?:boolean;reuse?:(d:Definition)=>void;initial:Definition;d:Definition;set:(x:Definition)=>void;busy:boolean;
  issues:Record<string,string>;retry:"save"|"start"|null;save:(x:Definition,start:boolean)=>void;cancel:()=>void}) {
  const [preview,show]=useState(false),[discard,confirmDiscard]=useState(false);
  const [sample,setSample]=useState<Answer[]>([]);
  const form=useRef<HTMLFormElement>(null),prefix=useId();
  const dirty=JSON.stringify(d)!==JSON.stringify(initial);
  useEffect(()=>{
    if(!dirty)return;
    const warn=(e:BeforeUnloadEvent)=>{e.preventDefault();e.returnValue="";};
    window.addEventListener("beforeunload",warn);return()=>window.removeEventListener("beforeunload",warn);
  },[dirty]);
  useEffect(()=>{
    if(busy)return;
    for(const el of Array.from(form.current?.elements??[])){
      if(el instanceof HTMLElement&&issues[el.getAttribute("name")??""]){el.focus();break;}
    }
  },[busy,issues]);
  const field=(name:string)=>({name,"aria-invalid":issues[name]?true:undefined,"aria-describedby":issues[name]?prefix+name:undefined} as const);
  const hint=(name:string)=>issues[name]?<span className={css.hint} id={prefix+name}>{issues[name]}</span>:null;
  const content=d.content;
  function update(patch:Partial<typeof content>){set({...d,content:{...content,...patch}});}
  const qs=content.questions??[],cards=content.cards??[];
  const sharedModes:Format[]=["choice","multi","boolean","short"];
  const modes:Format[]=d.kind==="grammar"?["blank","correction","construction",...sharedModes]:sharedModes;
  function change(i:number,q:Question){update({questions:qs.map((a,j)=>j===i?q:a)});}
  const previewContent={...content,questions:content.questions?.map(({kind,prompt,choices})=>({kind,prompt,choices}))};
  return <>{preview&&<section aria-label="Private learner preview"><h3>Learner preview</h3>
    <ActivitySheet a={{...d,content:previewContent,id:"preview",revision:0,page:1,state:"active",released:false,reviewed:false,response:null}}
      teacher={false} preview files="" media={[]} answers={sample} attachment="" busy={false} retry={false}
      setAnswers={setSample} setAttachment={()=>{}} submit={()=>{}}/>
    <button onClick={()=>show(false)}>Return to editing</button></section>}
  {reuse&&!dirty&&!preview&&!busy&&<AcademicPicker apply={reuse}/>}
  <form ref={form} hidden={preview} noValidate onSubmit={e=>{e.preventDefault();save(d,false);}}><RequiredFieldsKey/><fieldset disabled={busy}>
    <legend>{kinds[d.kind]}</legend>
    <p>You can save an incomplete draft before starting the activity.</p>
    <div className={css.editorActions}><button type="submit">{academic?"Use this activity":"Save draft"}</button>
      <button type="button" onClick={()=>{setSample([]);show(true);}}>Preview</button>
      {!academic&&<button type="button" onClick={()=>save(d,true)}>{homework?"Assign homework":"Save and start"}</button>}
      <button type="button" onClick={()=>dirty?confirmDiscard(true):cancel()}>Cancel editing</button>
      {retry&&<button type="button" onClick={()=>save(d,retry==="start")}>{retry==="start"?"Retry start":"Retry save"}</button>}
    </div>
    {dirty&&<small>Unsaved changes</small>}{hint("activity")}
    {discard&&<div role="group" aria-label="Discard unsaved changes"><p>Discard your unsaved edits?</p>
      <button type="button" onClick={cancel}>Discard edits</button><button type="button" onClick={()=>confirmDiscard(false)}>Keep editing</button></div>}
    <label><span>Activity title<FieldMark required={true}/></span><input {...field("title")} required maxLength={120} value={d.title} onChange={e=>set({...d,title:e.target.value})}/>{hint("title")}</label>
    <label><span>Instructions<FieldMark required={false}/></span><textarea aria-required={false} {...field("instructions")} maxLength={2000} value={d.instructions} onChange={e=>set({...d,instructions:e.target.value})}/>{hint("instructions")}</label>
    {d.kind==="reading"&&<><label><span>Passage title<FieldMark required={true}/></span><input {...field("passageTitle")} required maxLength={180} value={content.passage_title} onChange={e=>update({passage_title:e.target.value})}/>{hint("passageTitle")}</label>
      <label><span>Reading passage<FieldMark required={true}/></span><textarea {...field("passage")} required maxLength={10000} value={content.passage} onChange={e=>update({passage:e.target.value})}/>{hint("passage")}</label>
      <label><span>Vocabulary explanations<FieldMark required={false}/></span><textarea aria-required={false} {...field("vocabulary")} maxLength={2400} value={content.vocabulary} onChange={e=>update({vocabulary:e.target.value})}/>{hint("vocabulary")}</label></>}
    {d.kind==="speaking"&&<><label><span>Speaking topic<FieldMark required={true}/></span><textarea {...field("topic")} required maxLength={1200} value={content.topic} onChange={e=>update({topic:e.target.value})}/>{hint("topic")}</label>
      <label><span>Example expressions<FieldMark required={false}/></span><textarea aria-required={false} {...field("expressions")} maxLength={1800} value={content.expressions} onChange={e=>update({expressions:e.target.value})}/>{hint("expressions")}</label>
      <label><span>Suggested minutes<FieldMark required={true}/></span><input {...field("duration")} required type="number" min={1} max={30} value={content.duration_minutes??""} onChange={e=>update({duration_minutes:e.target.value===""?null:Number(e.target.value)})}/>{hint("duration")}</label>
      <label><span>Evaluation criteria<FieldMark required={false}/></span><textarea aria-required={false} {...field("criteria")} maxLength={1800} value={content.criteria} onChange={e=>update({criteria:e.target.value})}/>{hint("criteria")}</label></>}
    {cards.map((c,i)=><fieldset key={i}><legend>Card {i+1}</legend>
      {(["word","definition","example","pronunciation"] as const).map((k,n)=><label key={k}><span>{["Word or expression","Definition","Example sentence","Pronunciation guidance"][n]}<FieldMark required={k!=="pronunciation"}/></span><input {...field("card-"+i+"-"+k)} required={k!=="pronunciation"} value={c[k]} maxLength={[160,1000,1000,180][n]} onChange={e=>update({cards:cards.map((x,j)=>i===j?{...x,[k]:e.target.value}:x)})}/>{hint("card-"+i+"-"+k)}</label>)}
      {cards.length>1&&<button type="button" aria-label={"Remove card "+(i+1)} onClick={()=>update({cards:cards.filter((_,j)=>j!==i)})}><Trash2 size={16}/>Remove card</button>}</fieldset>)}
    {d.kind==="flashcards"&&cards.length<24&&<button type="button" onClick={()=>update({cards:[...cards,card()]})}><Plus size={16}/>Add card</button>}
    {qs.map((q,i)=><fieldset key={i}><legend>Question {i+1}</legend>
      <label>Question type<select {...field('type-'+i)} value={q.kind} onChange={e=>change(i,{...question(e.target.value as Format),prompt:q.prompt})}>{modes.map(k=><option key={k} value={k}>{formats[k]}</option>)}</select>{hint('type-'+i)}</label>
      <label><span>Prompt<FieldMark required={true}/></span><textarea {...field('prompt-'+i)} required placeholder="What should the learner answer?" maxLength={1600} value={q.prompt} onChange={e=>change(i,{...q,prompt:e.target.value})}/>{hint('prompt-'+i)}</label>
      {(q.kind==="choice"||q.kind==="multi")&&<>{q.choices.map((choice,j)=><div key={j}><label><span>Choice {j+1}<FieldMark required={true}/></span><input {...field('choice-'+i+'-'+j)} required maxLength={350} value={choice} onChange={e=>{
        const v=e.target.value;change(i,{...q,choices:q.choices.map((x,n)=>n===j?v:x),expected:q.expected?.map(x=>x===choice?v:x).filter(Boolean)});
      }}/>{hint('choice-'+i+'-'+j)}</label>{q.choices.length>2&&<button type="button" aria-label={"Remove choice "+(j+1)} onClick={()=>change(i,{...q,choices:q.choices.filter((_,n)=>n!==j),expected:q.expected?.filter(x=>x!==choice)})}><Trash2 size={16}/></button>}</div>)}{q.choices.length<6&&<button type="button" onClick={()=>change(i,{...q,choices:[...q.choices,""]})}>Add choice</button>}</>}
      {q.kind==="multi"?<fieldset><legend>Correct answers</legend>{q.choices.filter(Boolean).map((v,n)=><label key={n}><input {...field('answer-'+i)} type="checkbox" checked={q.expected?.includes(v)??false}
        onChange={e=>change(i,{...q,expected:e.target.checked?[...(q.expected??[]),v]:q.expected?.filter(x=>x!==v)})}/>{v}</label>)}{hint('answer-'+i)}</fieldset>:
        ["choice","boolean"].includes(q.kind)?<label><span>Correct answer<FieldMark required={true}/></span><select {...field('answer-'+i)} required value={q.expected?.[0]||""} onChange={e=>change(i,{...q,expected:[e.target.value]})}>
        <option value="">Choose an answer</option>{q.choices.filter(Boolean).map((x,n)=><option key={n}>{x}</option>)}</select>{hint('answer-'+i)}</label>:
        <><label><span>{q.kind==="blank"?"Acceptable answers (one per line)":"Suggested answers (one per line)"}<FieldMark required={q.kind==="blank"}/></span><textarea {...field("expected-"+i)} required={q.kind==="blank"} maxLength={4000} value={q.expected?.join("\n")??""}
          onChange={e=>change(i,{...q,expected:e.target.value?e.target.value.split("\n"):[]})}/>{hint("expected-"+i)}</label>
        {q.kind==="blank"&&<>{(["ignore_case","normalize_spaces"] as const).map((k,n)=><label key={k}><input name={k+'-'+i} type="checkbox" checked={q[k]??true} onChange={e=>change(i,{...q,[k]:e.target.checked})}/>{["Ignore capitalization","Ignore extra spaces"][n]}</label>)}</>}</>}
      <label><span>Answer explanation<FieldMark required={false}/></span><textarea aria-required={false} {...field('explanation-'+i)} placeholder="Explain why the answer is correct" maxLength={1200} value={q.explanation??""} onChange={e=>change(i,{...q,explanation:e.target.value})}/>{hint('explanation-'+i)}</label>
      {qs.length>1&&<button type="button" onClick={()=>update({questions:qs.filter((_,j)=>j!==i)})}>Remove question</button>}</fieldset>)}
    {!!qs.length&&<>{!single&&qs.length<20&&<button type="button" onClick={()=>update({questions:[...qs,question(modes[0])]})}><Plus size={16}/>Add question</button>}
      <label hidden={homework||academic}>Answer release<select {...field("reveal")} value={d.reveal} onChange={e=>set({...d,reveal:e.target.value as Definition["reveal"]})}>
        <option value="manual">When I release answers</option><option value="on_end">When I end the activity</option></select>{hint("reveal")}</label></>}
  </fieldset></form></>;
}
