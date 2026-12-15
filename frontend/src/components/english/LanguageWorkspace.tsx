"use client";

import {useState, type FormEvent} from "react";
import Link from "next/link";
import {ArrowRight, BookOpen, Library, Settings2, Users} from "lucide-react";
import api from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";
import {Shell, Failure, Pager, button, input, titleCase, money} from "./Shell";
import {useData, usePage} from "./StudyData";
import {Programme, catalogue, useProgramme} from "./Programme";
import {AcademicMaterial} from "./AcademicLibrary";
import AcademicDesk from "./AcademicDesk";
import TeachingOffer from "./TeachingOffer";
import {Offers} from "./Review";
import {Directory} from "./Directory";
import {PublicRatings} from "./StudyReviews";
import type {Teacher} from "@/lib/api/english.api";
import {PracticeAttempt, PracticeHistory} from "./StudyPractice";
import {LanguageManagement} from "./LanguageManagement";
import ui from "./WorkspaceUI.module.css";

type Language = {
  code:string; name:string; native:string; direction:string; script:string; framework:string|null; levels:string[];
  description:string; available:boolean; state:string; primary:boolean; courses:number; teachers:number;
  completed:number|null; editorial:boolean; teaching:boolean; review:boolean;
};
type Catalogue = {results:Language[]; manage:boolean; learner:boolean};
type Plan = {goal:string; current_level:string|null; target_level:string; skills:string[]; is_primary:boolean; weekly_sessions:number};
type Progress = {profile:Plan|null; goals:string[]; skills:string[]; weekly:number; completed:number; course_completions:number;
  placement:string|null; recent:{id:string;title:string;submitted:boolean}[]; courses:{title:string;slug:string}[];
  subjects:{id:string;name:string}[]};
type Material = {id:string;title:string;kind:string;level:string;objective:string;skills:string[]};
const endpoint="/learning/languages/";
const linkFor=(lang:Language)=>lang.code==="en"?"/language-learning":catalogue+"/"+lang.code;

function CatalogueList({data,refresh}:{data:Catalogue;refresh:()=>void}){
  const [search,setSearch]=useState(""),[error,fail]=useState<unknown>(),[busy,setBusy]=useState(false);
  const visible=data.results.filter(l=>(l.name+" "+l.native).toLowerCase().includes(search.trim().toLowerCase()));
  const english=data.results.find(l=>l.code==="en");
  const profile=useData<{profile:unknown}>(data.learner?"/profiles/me/languages/en/":endpoint);
  async function primary(){
    setBusy(true);fail(null);
    try{await api.put("/learning/en/plan/",{is_primary:true});refresh()}catch(e){fail(e)}finally{setBusy(false)}
  }
  return <div className="space-y-7 break-words">
    <div className="flex flex-wrap items-end justify-between gap-4">
      <label className="block w-full max-w-sm font-medium">Search languages<FieldMark required={false}/>
        <input type="search" className={input} aria-required={false} value={search} onChange={e=>setSearch(e.target.value)}/></label>
      {data.manage&&<Link href={catalogue+"/manage"} className={ui.action}><Settings2 size={17}/>Manage languages</Link>}
    </div>
    {!!error&&<Failure error={error}/>}
    {!visible.length&&<p role="status">No languages match this search.</p>}
    {[true,false].map(available=>{
      const rows=visible.filter(l=>l.available===available);
      if(!rows.length)return null;
      return <section key={String(available)}><h2 className="mb-3 text-lg font-semibold">{available?"Available now":"Upcoming and unavailable"}</h2>
        <ul className={"grid gap-4 sm:grid-cols-2"+(rows.length>2?" lg:grid-cols-3":"")}>{rows.map(l=>{
          const root=linkFor(l);
          const content=<><div className="flex items-center justify-between gap-3">
            <h3 className="text-lg font-semibold">{l.name}</h3>
            {available?<ArrowRight size={19} className="shrink-0 text-primary"/>:<span className="text-sm text-muted-foreground">{titleCase(l.state)}</span>}
          </div><p className="mt-1 text-base text-muted-foreground"><bdi lang={l.code} dir={l.direction}>{l.native}</bdi> · {l.script}</p>
          {available&&<><p className="mt-4 flex flex-wrap gap-4 text-sm">
            <span className="inline-flex items-center gap-1"><BookOpen size={16}/>{l.courses} {l.courses===1?"course":"courses"}</span>
            <span className="inline-flex items-center gap-1"><Users size={16}/>{l.teachers} {l.teachers===1?"teacher":"teachers"}</span>
          </p>{l.completed!==null&&<p className="mt-2 text-sm">{l.completed} practice {l.completed===1?"activity":"activities"} completed</p>}</>}
          {l.primary&&<p className="mt-2 font-medium text-primary">Primary language</p>}</>;
          return <li key={l.code} className="flex min-w-0 flex-col rounded-lg border border-border bg-card">
            {available&&(data.learner||l.code!=="en")?<Link href={root} className="block grow rounded-lg p-5 hover:bg-muted focus-visible:outline-2">{content}</Link>:<div className="grow p-5">{content}</div>}
            {(available||l.editorial||l.teaching||l.review)&&<div className="flex flex-wrap gap-x-4 gap-y-2 border-t border-border px-5 py-3 text-sm font-medium text-primary">
              {available&&<Link href={root+"/teachers"}>Find a teacher</Link>}
              {l.editorial&&<Link href={root+"/academic"}>Academic publishing</Link>}
              {l.teaching&&<Link href={l.code==="en"?"/instructor/language-teaching":root+"/offer"}>Teaching offer</Link>}
              {l.review&&<Link href={root+"/review"}>Review offers</Link>}
              {l===english&&data.learner&&!!profile.data?.profile&&!l.primary&&<button disabled={busy} onClick={primary}>Make primary</button>}
            </div>}
          </li>
        })}</ul></section>
    })}
  </div>
}

function Goals({data,levels,saved}:{data:Progress;levels:string[];saved:()=>void}){
  const {apiRoot,framework}=useProgramme();
  const p=data.profile;
  const [busy,wait]=useState(false),[error,fail]=useState<unknown>(),[notice,say]=useState("");
  const [skills,setSkills]=useState(p?.skills??[]);
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    const form=new FormData(e.currentTarget);
    wait(true);fail(null);say("");
    try{
      await api.put(apiRoot+"plan/",{goal:form.get("goal"),current_level:form.get("current_level")||null,
        target_level:form.get("target_level"),weekly_sessions:Number(form.get("weekly_sessions")),skills,is_primary:form.has("primary")});
      say("Learning plan saved."); saved();
    }catch(ex){fail(ex)}finally{wait(false)}
  }
  return <form onSubmit={submit} className="space-y-4">
    <h2 className="text-lg font-semibold">My learning plan</h2><RequiredFieldsKey/>
    <div className="grid gap-4 sm:grid-cols-2">
      <label>Learning goal<FieldMark required/><select required name="goal" defaultValue={p?.goal} className={input}>
        {data.goals.map(g=><option value={g} key={g}>{titleCase(g)}</option>)}</select></label>
      <label>Practice sessions per week<FieldMark required/>
        <input required type="number" name="weekly_sessions" min={1} max={30} defaultValue={p?.weekly_sessions??3} className={input}/></label>
      <label>Current level (self-reported)<FieldMark required={false}/>
        <select aria-required={false} name="current_level" defaultValue={p?.current_level??""} className={input}>
          <option value="">Not sure</option>{levels.map(l=><option key={l}>{l}</option>)}</select></label>
      <label>Target level · {framework}<FieldMark required/>
        <select required name="target_level" className={input} defaultValue={p?.target_level??""}>
          <option value="">Select a level</option>{levels.map(l=><option key={l}>{l}</option>)}</select></label>
    </div>
    <fieldset><legend className="font-medium">Skills to practise<FieldMark required/></legend>
      <div className="mt-2 flex flex-wrap gap-4">{data.skills.map((s,i)=><label key={s} className="flex items-center gap-2">
        <input type="checkbox" checked={skills.includes(s)} required={!skills.length&&i===0}
          onChange={e=>setSkills(e.target.checked?[...skills,s]:skills.filter(k=>k!==s))}/>{titleCase(s)}</label>)}</div></fieldset>
    <label className="flex items-center gap-2"><input type="checkbox" name="primary" defaultChecked={p?.is_primary}/>Make this my primary learning language<FieldMark required={false}/></label>
    <button className={button} disabled={busy}>{busy?"Saving...":"Save learning plan"}</button>
    <p role="status">{notice}</p>{!!error&&<Failure error={error}/>}
  </form>
}

function Plan({language}:{language:Language}){
  const {apiRoot,root}=useProgramme();
  const q=useData<Progress>(apiRoot+"plan/");
  if(!q.data)return q.isError?<Failure error={q.error} retry={q.refetch}/>:<p role="status">Loading your plan...</p>;
  const data=q.data;
  return <div className="space-y-6">
    <Goals data={data} levels={language.levels} saved={()=>void q.refetch()}/>
    <section className="border-t border-border pt-4"><h2 className="text-lg font-semibold">My progress</h2>
      <p>{data.weekly} practice sessions this week{data.profile?.weekly_sessions?" · Target: "+data.profile.weekly_sessions:""}</p>
      <p>{data.completed} completed activities · {data.course_completions} completed courses</p>
      {data.placement&&<p>Provisional placement: {data.placement}</p>}
      {!!data.recent.length&&<h3 className="mt-4 font-medium">Continue learning</h3>}
      {data.recent.map(a=><Link key={a.id} className="flex justify-between gap-2 border-b border-border py-3" href={root+"/practice/attempt/"+a.id}>
        <bdi>{a.title}</bdi><span className="text-primary">{a.submitted?"Review":"Continue"}</span></Link>)}
    </section>
    {!!data.courses.length&&<section><h2 className="text-lg font-semibold">Courses</h2>
      {data.courses.map(c=><Link href={"/courses/"+c.slug} className={ui.action} key={c.slug}>{c.title}</Link>)}</section>}
  </div>
}

function LibraryList(){
  const {academic,root,direction,code}=useProgramme();
  const [page,change]=useState(1);
  const q=usePage<Material>(academic+"library/?page="+page);
  return <section>
    <h2 className="mb-3 flex items-center gap-2 text-lg font-semibold"><Library size={20}/>Learning materials</h2>
    {q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?<p role="status">Loading materials...</p>:<>
      {!q.data.rows.length&&<p>No published materials yet.</p>}
      {q.data.rows.map(item=><Link key={item.id} href={root+"/material/"+item.id} className="block border-t border-border py-4 hover:bg-muted">
        <span className="text-sm text-muted-foreground">{titleCase(item.kind)} · {item.level} · {item.skills.map(titleCase).join(", ")}</span>
        <h3 dir={direction} lang={code} className="my-1 font-semibold text-primary">{item.title}</h3>
        <p dir={direction} lang={code}>{item.objective}</p>
      </Link>)}
      <Pager count={q.data.count} page={page} set={change}/>
    </>}
  </section>
}

function Profile({id}:{id:string}){
  const {apiRoot,root,name}=useProgramme();
  const q=useData<Teacher>(apiRoot+"teachers/"+id+"/?ratings=1");
  const t=q.data;
  return <Shell title={name+" teacher"}><Link className={ui.action} href={root+"/teachers"}>All teachers</Link>
    {t?<article className="mt-5 max-w-2xl space-y-3 break-words">
      <h2 className="text-xl font-semibold" dir="auto">{t.display_name}</h2>
      <p>{t.teaching_focus.join(" · ")} · {t.levels.join(", ")}</p><p dir="auto">{t.biography}</p>
      <p>Approved to teach {name}</p>
      {t.qualifications&&<section><h3 className="font-semibold">Teacher-reported qualifications</h3><p dir="auto">{t.qualifications}</p></section>}
      {t.experience_years>0&&<p>Teacher-reported experience: {t.experience_years} {t.experience_years===1?"year":"years"}.</p>}
      <p>Teaching timezone: {t.timezone}</p>
      <p>Trial lesson · {t.trial_minutes} minutes · {money(t.price,t.currency)}</p>
      <p>Online booking is not available for this language.</p>
      <PublicRatings id={id} prefix={apiRoot} language={name} quality={t.quality} rating={t.rating}/>
    </article>:q.isError?<Failure error={q.error} retry={q.refetch}/>:<p role="status">Loading teacher...</p>}
  </Shell>
}

function ProgrammePage({lang,path,learner}:{lang:Language;path:string[];learner:boolean}){
  const {root}=useProgramme();
  const [section,id,key]=path;
  if(section==="academic"&&lang.editorial)return <AcademicDesk/>;
  if(section==="offer"&&lang.teaching)return <TeachingOffer/>;
  if(section==="review"&&lang.review)return <Shell role="signed-in" title={lang.name+" teaching applications"}><Offers/></Shell>;
  if(["academic","offer","review","practice"].includes(section) && !(section==="practice" && learner))
    return <Shell title="Workspace access"><p role="alert">This workspace is not available.</p></Shell>;
  if(!lang.available)return <Shell title={lang.name}><p>This programme is not currently available.</p></Shell>;
  if(section==="teachers")return id?<Profile id={id}/>:<Directory/>;
  if(section==="material"&&id)return <AcademicMaterial initial={id}/>;
  if(section==="practice"&&id==="attempt"&&key)return <PracticeAttempt id={key}/>;
  if(section==="practice"&&id==="history")return <PracticeHistory/>;
  return <Shell title={lang.name}>
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
      <p className="break-words"><bdi dir={lang.direction} lang={lang.code}>{lang.native}</bdi> · {lang.script} · {lang.framework}</p>
      <Link href={root+"/teachers"} className={ui.action}><Users size={17}/>Find a teacher</Link>
    </div>
    {lang.description&&<p className="mb-5" dir="auto">{lang.description}</p>}
    <div className="grid min-w-0 gap-8 break-words lg:grid-cols-2">
      {learner&&<Plan language={lang}/>}<LibraryList/>
    </div>
  </Shell>
}

export function LanguageWorkspace({path}:{path:string[]}){
  const [code,...section]=path;
  const user=useAuthStore(s=>s.user);
  const q=useData<Catalogue>(endpoint);
  if(!q.data)return <Shell title="Learning languages">{q.isError?<Failure error={q.error} retry={q.refetch}/>:<p role="status">Loading languages...</p>}</Shell>;
  if(!code)return <Shell title="Learning languages"><CatalogueList data={q.data} refresh={()=>void q.refetch()}/></Shell>;
  if(code==="manage"&&q.data.manage)return <Shell title="Manage languages" role="signed-in"><LanguageManagement/></Shell>;
  const lang=q.data.results.find(row=>row.code===code);
  if(!lang||code==="en")return <Shell title="Learning languages">
    <p role="alert">This workspace is not available.</p><Link href={catalogue} className={ui.action}>All languages</Link></Shell>;
  if(!user&&section[0]!=="teachers")return <Shell title={lang.name} role="signed-in">{null}</Shell>;
  return <Programme.Provider value={{name:lang.name,code,direction:lang.direction,framework:lang.framework??"",
      root:catalogue+"/"+code,apiRoot:"/learning/"+code+"/"}}>
    <ProgrammePage lang={lang} path={section} learner={q.data.learner}/>
  </Programme.Provider>
}
