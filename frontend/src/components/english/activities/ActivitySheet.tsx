"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useState} from "react";
import {Check, X, Circle, ChevronLeft, ChevronRight} from "lucide-react";
import {FileMessage, type Shared} from "../LessonChatFiles";
import {formats, kinds, type Activity, type Answer} from "./types";
import css from "./Activities.module.css";

type Props={homework?:boolean;a:Activity; teacher:boolean; archive?:boolean; preview?:boolean; files:string; media:Shared[]; answers:Answer[]; attachment:string;
  busy:boolean; retry:boolean; setAnswers:(v:Answer[])=>void; setAttachment:(v:string)=>void; submit:()=>void};

export function ActivitySheet({a,teacher,archive,preview=false,files,media,answers,attachment,busy,retry,setAnswers,setAttachment,submit,homework=false}:Props){
  const [index,move]=useState(0),[flipped,flip]=useState(false);
  const c=a.content,cards=c.cards??[],q=c.questions??[],n=Math.min(index,cards.length-1);
  const write=!archive&&!teacher&&a.state==="active"&&!a.response;
  const values=a.response?.answers??answers;
  const unanswered=q.filter((_,i)=>{const value=values[i];return Array.isArray(value)?!value.length:!value?.trim();}).length;
  const select=(i:number,value:Answer)=>setAnswers(q.map((_,n)=>n===i?value:values[n]??""));
  return <article aria-label="Activity sheet">
    <small>{kinds[a.kind]}{!preview&&(homework?" · Homework":" · Page "+a.page)}</small><h3>{a.title||"Untitled activity"}</h3>
    {a.instructions&&<p>{a.instructions}</p>}
    {cards.length>0&&<section aria-label="Vocabulary card"><small>Card {n+1} of {cards.length}</small>
      <h4>{cards[n].word}</h4>{flipped&&<div><p>{cards[n].definition}</p><blockquote>{cards[n].example}</blockquote><p>{cards[n].pronunciation}</p></div>}
      <footer><button type="button" aria-label="Previous card" disabled={n<=0} onClick={()=>{move(n-1);flip(false);}}><ChevronLeft size={16}/></button>
        <button type="button" aria-expanded={flipped} onClick={()=>flip(!flipped)}>{flipped?"Hide definition":"Reveal definition"}</button>
        <button type="button" aria-label="Next card" disabled={n+1>=cards.length} onClick={()=>{move(n+1);flip(false);}}><ChevronRight size={16}/></button></footer></section>}
    {a.kind==="reading"&&<section><h4>{c.passage_title}</h4><p>{c.passage}</p>{c.vocabulary&&<details><summary>Vocabulary</summary><p>{c.vocabulary}</p></details>}</section>}
    {a.kind==="speaking"&&<section><h4>{c.topic}</h4><p>{c.duration_minutes} min speaking practice</p>
      {c.expressions&&<><strong>Example expressions</strong><p>{c.expressions}</p></>}{c.criteria&&<><strong>Criteria</strong><p>{c.criteria}</p></>}
      {a.response?.media&&<FileMessage a={a.response.media} path={files+a.response.media.id+"/"}/>}</section>}
    <form onSubmit={e=>{e.preventDefault();if(write&&!preview)submit();}}><RequiredFieldsKey/>
      {!!q.length&&<p>{homework?"Homework":a.state==="completed"?"Activity ended":a.state==="active"?"Activity active":"Private draft"} · {a.released?"Answers released":"Answers not released"}{write&&" · "+unanswered+" unanswered"}</p>}
      {q.map((x,i)=><fieldset key={i}><legend>{i+1}. {x.prompt}{write&&<FieldMark required/>}</legend><small>{formats[x.kind]}</small>
        {write?<>{x.kind==="multi"?x.choices.map((v,j)=>{
          const value=values[i], selected=Array.isArray(value)?value:[];
          return <label key={j}><input type="checkbox" name={a.id+"-"+i} checked={selected.includes(v)}
            onChange={e=>select(i,x.choices.filter(choice=>choice===v?e.target.checked:selected.includes(choice)))}/>{v}</label>;
        }):(x.choices?.length??0)?x.choices.map((v,j)=><label key={j}><input type="radio" required name={a.id+"-"+i} checked={values[i]===v}
          onChange={()=>setAnswers(q.map((_,j)=>j===i?v:values[j]??""))}/>{v}</label>):
          <label><span>Your answer<FieldMark required={true}/></span><textarea name={'response-'+i} required maxLength={2000} value={values[i]??""} onChange={e=>setAnswers(q.map((_,j)=>j===i?e.target.value:values[j]??""))}/></label>}</>:
          <>{(x.choices?.length??0)>0&&<ul className={css.choices}>{x.choices.map((v,j)=>{
            if(preview||!a.released||!a.response||!x.expected?.length)return <li key={j}>{v}</li>;
            const selected=[values[i]].flat().includes(v),correct=x.expected.includes(v);
            const Icon=correct?Check:selected?X:Circle;
            const status=correct?(selected?"Your answer · Correct answer":"Correct answer · Not selected"):selected?"Your answer · Incorrect":"Not selected";
            return <li key={j} data-result={correct?"correct":selected?"incorrect":"neutral"}><Icon aria-hidden="true" size={16}/><span>{v}</span><small>{status}</small></li>;
          })}</ul>}
          {a.response&&<p><strong>Submitted answer:</strong> {[values[i]].flat().join(", ")}</p>}</>}
        {x.expected&&x.expected.length>0&&<p><strong>{["short","construction","correction"].includes(x.kind)?"Suggested answer":"Answer"}:</strong> {x.expected.join(" / ")}</p>}
        {x.explanation&&<p>{x.explanation}</p>}
        {a.grade&&<small className={a.grade.results?.[i]==null?undefined:a.grade.results?.[i]?css.correct:css.incorrect}>{a.grade.results?.[i]===undefined?"Question score unavailable":a.grade.results[i]===null?"Teacher review":a.grade.results?.[i]?"Correct (1 / 1)":"Incorrect (0 / 1)"}</small>}
      </fieldset>)}
      {write&&!homework&&a.kind==="speaking"&&<label><span>Your speaking submission<FieldMark required={true}/></span><select name="speakingSubmission" required value={attachment} onChange={e=>setAttachment(e.target.value)}>
        <option value="">Choose your sent voice or video message</option>{media.map(m=><option key={m.id} value={m.id}>{m.name}</option>)}</select>
        {!media.length&&<small>Send a voice message or video in classroom chat first.</small>}</label>}
      <p role="status">{busy&&write?"Submitting...":a.reviewed?"Reviewed":a.response?"Submitted":a.state==="draft"?"Private draft":"Not submitted"}</p>
      {write&&!preview&&<button type="submit" disabled={busy||unanswered>0||(!homework&&a.kind==="speaking"&&!attachment)}>{retry?"Retry submission":homework?"Submit homework":a.kind==="flashcards"?"Finish flashcards":"Submit response"}</button>}
    </form>
    {a.grade&&<p>{a.grade.submitted??a.response?.answers.length} {(a.grade.submitted??a.response?.answers.length)===1?"answer":"answers"} submitted{a.grade.possible>0?" · Score: "+a.grade.correct+" / "+a.grade.possible:""}</p>}
    {a.feedback&&<section><h4>{teacher&&!a.reviewed?"Private feedback draft":"Teacher feedback"}</h4><p>{a.feedback}</p></section>}
  </article>;
}
