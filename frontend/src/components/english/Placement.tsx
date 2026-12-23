"use client";
import {FieldMark,RequiredFieldsKey} from "@/components/shared/FieldMark";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {useEffect,useRef,useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {useAuthStore} from "@/stores/auth.store";
import * as api from "@/lib/api/english.api";
import SelfPractice from "./SelfPractice";
import {Shell,Failure,Pager,button,textLink,queryPolicy,titleCase} from "./Shell";

const base="/language-learning/placement";
export function Placement(){return <Shell title="Assess yourself" role="student"><SelfPractice>
  <details className="mt-4 border-t border-border py-4" open>
    <summary className="cursor-pointer font-semibold mb-3">Separate level assessment</summary>
    <Start/>
  </details>
</SelfPractice></Shell>;}
function Start(){
  const user=useAuthStore(s=>s.user);
  const router=useRouter();
  const [busy,setBusy]=useState(false),[error,fail]=useState<unknown>();
  async function begin(){
    if(busy || !user)return;
    setBusy(true);fail(null);
    try{
      const name="english-placement-start:"+user.id;
      const key=sessionStorage.getItem(name)??crypto.randomUUID();
      sessionStorage.setItem(name,key);
      const data=await api.start(key);
      sessionStorage.removeItem(name);router.push(base+"/"+data.id);
    }catch(e){fail(e);setBusy(false);}
  }
  return <div className="max-w-2xl space-y-5"><p>Explore your starting point in English grammar, vocabulary and reading. Your result is private and provisional, not a certificate.</p>
    <p className="border-l-2 border-border pl-4 text-sm">Listening, speaking, writing and pronunciation are not assessed.</p>
    <div className="flex flex-wrap items-center gap-4"><button disabled={busy} onClick={begin} className={button}>{busy?"Starting...":"Start assessment"}</button>
    <Link href={base+"/history"} className={textLink}>View my attempts</Link></div>{!!error&&<Failure error={error}/>}</div>;
}
export function History(){return <Shell title="My assessment history" role="student"><HistoryList/></Shell>;}
function HistoryList(){
  const user=useAuthStore(s=>s.user),[p,setPage]=useState(1);
  const q=useQuery({queryKey:["placement-history",user?.id,p],queryFn:()=>api.attempts(p),...queryPolicy});
  if(q.isPending)return <p role="status">Loading attempts...</p>;
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  return <><Link href={base} className={textLink}>Assess yourself</Link>{!q.data.count?<p className="mt-5">You have no assessment attempts yet.</p>:
    <ul className="mt-4 divide-y divide-border">{q.data.rows.map(a=><li key={a.id} className="py-4"><Link className={textLink} href={base+"/"+a.id}>
      {a.result?"Provisional level: "+a.result.provisional_level:a.available?"Resume assessment":"Closed assessment"}</Link>
      <p className="text-sm text-muted-foreground">{new Date(a.started_at).toLocaleString()} &middot; Version {a.version}</p></li>)}</ul>}
    <Pager page={p} set={setPage} count={q.data.count}/></>;
}
export function AttemptPage({id}:{id:string}){return <Shell title="Assess yourself" role="student"><AttemptView key={id} id={id}/></Shell>;}
function AttemptView({id}:{id:string}){
  const user=useAuthStore(s=>s.user);
  const q=useQuery({queryKey:["placement-attempt",user?.id,id],queryFn:()=>api.attempt(id),...queryPolicy});
  const [saved,setSaved]=useState<api.Attempt|null>(null),[answers,setAnswers]=useState<Record<string,number>>({}),
    [busy,setBusy]=useState(false),[error,fail]=useState<unknown>();
  const resultHeading=useRef<HTMLHeadingElement>(null);
  useEffect(()=>{if(saved?.result)resultHeading.current?.focus();},[saved]);
  if(q.isPending)return <p role="status">Loading assessment...</p>;
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  const a=saved??q.data;
  if(a.result)return <div className="max-w-2xl space-y-4"><h2 tabIndex={-1} ref={resultHeading} className="text-xl font-semibold">Provisional level: {a.result.provisional_level}</h2>
    <p>English diagnostic &middot; Version {a.version}. This is not a certified CEFR result.</p>
    <dl className="divide-y divide-border">{Object.entries(a.result.skills).map(([skill,score])=><div key={skill} className="flex justify-between gap-3 py-2">
      <dt>{titleCase(skill)}</dt><dd>{score.status==="assessed"?score.correct+" / "+score.total:"Not assessed"}</dd></div>)}</dl>
    <h3 className="font-semibold">Practice at {a.result.provisional_level}</h3>
    <p className="text-sm">This starting point reflects the measured skills only. It does not change your saved level.</p>
    <div className="flex flex-wrap gap-3">{Object.keys(a.result.skills).map(skill=>
      <Link className={textLink} key={skill} href={"/language-learning/practice?"+new URLSearchParams({level:a.result!.provisional_level,category:skill})}>{titleCase(skill)}</Link>)}</div>
    <div className="flex flex-wrap gap-4"><Link className={button} href="/language-learning/plan">My English plan</Link>
    <Link className={textLink} href={base+"/history"}>View my history</Link></div></div>;
  if(!a.available)return <p>This version has closed. <Link href={base} className={textLink}>Start a new attempt</Link></p>;
  return <form className="max-w-2xl space-y-6" onSubmit={async e=>{e.preventDefault();if(busy)return;setBusy(true);fail(null);
    try{setSaved(await api.submit(id,answers));}catch(err){fail(err);}finally{setBusy(false);}}}>
    <RequiredFieldsKey/><p>{a.items?.length} questions &middot; Version {a.version}</p>
    {a.items?.map((i,index)=><fieldset disabled={busy} className="border-t border-border py-2" key={i.id}>
      <legend className="px-1 text-sm text-muted-foreground">{index+1}. {titleCase(i.skill)}<FieldMark required/></legend><p id={"prompt-"+i.id} className="my-2 whitespace-pre-line font-medium">{i.prompt}</p>
      <div role="radiogroup" aria-labelledby={"prompt-"+i.id}>{i.options.map((o,j)=><label key={j} className="flex min-h-11 items-center gap-3">
        <input type="radio" name={i.id} checked={answers[i.id]===j} required onChange={()=>setAnswers({...answers,[i.id]:j})}/>{o}</label>)}</div></fieldset>)}
    {!!error&&<Failure error={error}/>}<button disabled={busy} className={button}>{busy?"Submitting...":"Submit answers"}</button></form>;
}
