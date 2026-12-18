"use client";
import api from "@/lib/api/client";
import "./SelfPractice.css";
import {useEffect, useRef, useState} from "react";
import {ArrowLeft, ArrowRight, BookOpen, Check, CheckCircle2, Circle, History,
  Languages, NotebookPen, RotateCcw, XCircle} from "lucide-react";


const skills = ["Grammar", "Vocabulary", "Reading"];
const icons = [NotebookPen, Languages, BookOpen];
const descriptions = ["Sentence structure and verb forms", "Meaning and words in context", "Three short passages"];
const endpoint = "/english/self-practice/";

function Review({data, attempt, onReturn, onRetake, onHistory}) {
  const result = data.history[attempt];
  const [filter,setFilter] = useState("All");
  const wrong = result.review.filter(x=>x.selected!==x.correct);
  return <>
    <div className="line">
      <div><p className="tag">Attempt {data.history.length-attempt} &middot; {new Date(result.submitted).toLocaleString("en-GB")}</p>
      <h2>Practice results</h2></div>
      <button className="secondary" onClick={onHistory}><History/> Practice results</button>
    </div>
    <section className="panel scores">
      <div className="summary"><strong>{result.total} / 30</strong><span>{Math.round(result.total*100/30)}% correct</span></div>
      {skills.map((s,i)=> {
        const missed = result.review.filter((x,j)=>data.questions[j].skill===s && x.selected!==x.correct);
        return <div key={s}><b>{s} &middot; {result.scores[s]}/10</b>
          <progress aria-label={s} max={10} value={result.scores[s]}/>
          <p>{missed.length ? "Practise: "+missed.slice(0,2).map(x=>x.topic.toLowerCase()).join(" and ")+"."
              : ["Try combining sentences in a paragraph.","Try using these words in a conversation.","Try a longer text and summarise it."][i]}</p>
        </div>;
      })}
    </section>
    <div className="line review"><h2>Answer review</h2>
      <select aria-label="Filter questions" value={filter} onChange={e=>setFilter(e.target.value)}>
        {["All","Incorrect",...skills].map(f=><option key={f} value={f}>{f==="All"?"All questions":f==="Incorrect"?"Incorrect ("+wrong.length+")":f}</option>)}
      </select>
    </div>
    {filter==="Incorrect"&&!wrong.length&&<p>No incorrect answers.</p>}
    {result.review.map((r,i)=>{
      const q=data.questions[i], ok=r.correct===r.selected;
      if (filter!=="All" && (filter==="Incorrect"?ok:filter!==q.skill)) return null;
      return <details key={i}>
        <summary><span className={ok?"good":"bad"}>{ok?<CheckCircle2/>:<XCircle/>}{ok?"Correct":"Incorrect"}</span>
          <b>{i+1}. {q.prompt}</b></summary>
        {q.text && <blockquote>{q.text}</blockquote>}
        <p>Your answer: <b>{q.options[r.selected]}</b></p>
        {!ok&&<p>Correct answer: <b>{q.options[r.correct]}</b></p>}
        <p>{r.why}</p>
      </details>;
    })}
    <div className="line bottom">
      <button className="secondary" onClick={onReturn}><ArrowLeft/> Overview</button>
      {data.history.length<10&&<button onClick={onRetake}><RotateCcw/> Practise again</button>}
    </div>
  </>;
}

function Navigator({answers,index,go,busy}) {
  return <aside className="panel navigator">
    <h2>Questions</h2>
    <div className="groups">{skills.map((s,i)=><div key={s}>
      <h3>{s}</h3>
      <div className="numbers">{answers.slice(i*10,i*10+10).map((answer,j)=>{
        const n=i*10+j;
        return <button key={n} className={answer!==null?"answered":""} aria-current={n===index?"step":undefined}
          aria-label={s+", question "+(n+1)+(answer!==null?", answered":", unanswered")}
          onClick={()=>go(n)} aria-disabled={busy}>{n+1}</button>;
      })}</div>
    </div>)}</div>
    <div className="legend"><span><Check/> Answered</span><span><Circle/> Unanswered</span></div>
  </aside>;
}

export default function SelfPractice({children}) {
  const [data,setData]=useState(null), [view,setView]=useState("home"), [index,setIndex]=useState(0);
  const [attempt,setAttempt]=useState(0), [busy,setBusy]=useState(false), [error,setError]=useState("");
  const pending=useRef(false), main=useRef(null);
  const answers=data?.answers, q=data?.questions?.[index], count=answers?.filter(x=>x!==null).length || 0;
  function show(page,i=0){
    if (pending.current) return;
    setIndex(i); setView(page);
    main.current?.focus({preventScroll:true});
    window.scrollTo(0,0);
  }
  async function send(action,extra={}){
    if(pending.current) return;
    pending.current=true; setBusy(true); setError("");
    try {
      const response=await api.post(endpoint,{action,revision:data.revision,...extra});
      const updated=response.data.data;
      setData(updated);
      pending.current=false;
      if(action==="start") show("quiz");
      if(action==="submit"){setAttempt(0); show("result");}
    } catch (err) {
      setData(null);
      const status=err.response?.status;
      setError(status===409?"Your answers changed or expired. Reload to see your latest attempt.":
        status===403||status===401?"Please sign in again with a learner account.":
        "Practice is unavailable. Reload to check your last saved answer.");
    } finally {pending.current=false;setBusy(false);}
  }
  useEffect(()=>{
    const controller=new AbortController();
    api.get(endpoint,{signal:controller.signal}).then(response=>{
      if(!controller.signal.aborted) setData(response.data.data);
    }).catch(()=>{
      if(!controller.signal.aborted) setError("Practice is currently unavailable. Please try again later.");
    });
    return ()=>controller.abort();
  },[]);
  useEffect(()=>{
    if(!data?.expires)return;
    const timer=setTimeout(()=>{
      setData(null);
      setError("Your practice session has ended. Reload to start again.");
    },Math.max(0,data.expires-Date.now()));
    return ()=>clearTimeout(timer);
  },[data?.expires]);
  function go(i){show("quiz",i);}
  const retake=()=>show("retake");
  const advance=()=> index<29 ? go(index+1) : show("check");
  return <>
    <div className="tc-self-practice" ref={main} tabIndex={-1}>
      {error&&<div role="alert">{error} <button className="link" onClick={()=>location.reload()}>Reload</button></div>}
      {!data&&!error&&<p role="status">Opening your assessment...</p>}
      {data&&view==="home"&&<>
        <p className="lead">Find out what you already know and what to practise next.</p>
        <section className="panel intro">
          <div className="line"><h2>English practice</h2><b className="muted">30 questions &middot; 10 per skill</b></div>
          <div className="skills">{skills.map((s,i)=>{const Icon=icons[i];return <div key={s}>
            <Icon/><h3>{s}</h3><p>{descriptions[i]}</p><b>10 questions</b></div>;})}</div>
          <div className="line">
            {answers?<span>{count} of 30 answered</span>:data.history?.length?
              <button className="secondary" onClick={()=>show("history")}><History/> Practice results</button>:
              <span className="muted">One answer per question. Review before submitting.</span>}
            {answers?<button onClick={()=>count===30?show("check"):go(answers.indexOf(null))}>Resume practice <ArrowRight/></button>:
              data.history?.length?(data.history.length<10&&<button onClick={retake}>Practise again <RotateCcw/></button>):
              <button disabled={busy} onClick={()=>send("start")}>Start practice <ArrowRight/></button>}
          </div>
        </section>
      </>}
      {data&&view==="retake"&&<section className="panel"><h2>Practise again?</h2>
        <p>This repeats the same 30 questions. Your earlier results will be kept for this session.</p>
        <div className="line bottom"><button className="secondary" onClick={()=>show("home")}>Back</button>
          <button disabled={busy} onClick={()=>send("start")}>Start new attempt</button></div></section>}
      {answers&&["quiz","check"].includes(view)&&<>
        <div className="line"><button className="link" onClick={()=>show("home")}><ArrowLeft/> Assess yourself</button>
          <span role="status">{busy?"Saving...":count+" of 30 answered"}</span></div>
        <progress className="total" max={30} value={count} aria-label="Questions answered"/>
        <div className="layout">
          {view==="quiz"?<section className="panel question">
            <p className="tag">{q.skill} &middot; Question {index+1} of 30</p>
            {q.text&&<blockquote>{q.text}</blockquote>}
            <h2 id="prompt">{q.prompt} <span aria-hidden="true" className="required">*</span></h2>
            <p className="required"><span aria-hidden="true">*</span> Required fields</p>
            <fieldset key={index} aria-labelledby="prompt">{q.options.map((o,j)=>
              <label key={j} className={answers[index]===j?"chosen":""}>
              <input type="radio" name="choice" required checked={answers[index]===j} aria-disabled={busy} onChange={()=>send("save",{index,choice:j})}/>{o}
              </label>)}</fieldset>
            <div className="line bottom"><button className="secondary" disabled={!index||busy} onClick={()=>go(index-1)}><ArrowLeft/> Previous</button>
              <button disabled={busy} onClick={advance}>{index===29?"Review":answers[index]===null?"Skip":"Next"}<ArrowRight/></button></div>
          </section>:<section className="panel question"><h2>Review your answers</h2>
            <p>{count===30?"All 30 questions answered. Once submitted, this attempt cannot be changed.":(30-count)+" unanswered. Complete every question before submitting."}</p>
            <div className="line bottom"><button className="secondary" onClick={()=>go(29)}><ArrowLeft/> Back</button>
              {count===30?<button disabled={busy} onClick={()=>send("submit")}>Submit answers <Check/></button>:
                <button onClick={()=>go(answers.indexOf(null))}>Continue <ArrowRight/></button>}</div>
          </section>}
          <Navigator answers={answers} index={view==="quiz"?index:-1} go={go} busy={busy}/>
        </div>
        {view==="quiz"&&count===30&&<button className="link review" onClick={()=>show("check")}>Review all answers <ArrowRight/></button>}
      </>}
      {data&&view==="result"&&<Review data={data} attempt={attempt} onHistory={()=>show("history")} onReturn={()=>show("home")} onRetake={retake}/>}
      {data&&view==="history"&&<><button className="link" onClick={()=>show("home")}><ArrowLeft/> Assess yourself</button>
        <h2>Practice results</h2>{data.history.map((r,n)=><button className="record" key={n} onClick={()=>{setAttempt(n);show("result");}}>
          Attempt {data.history.length-n} <span>{new Date(r.submitted).toLocaleString("en-GB")}</span> {r.total}/30 <ArrowRight/></button>)}</>}
      <div className="notice"><b>Practice only.</b> No certificate or proficiency level.
        {" "}{data?.expires?"Private results and answers expire "+new Date(data.expires).toLocaleString("en-GB")+".":
          "Private answers and results are temporary, for up to eight hours."}</div>
    </div>
    {(!data||view==="home")&&children}
  </>;
}
