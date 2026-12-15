"use client";
import {useQuery} from "@tanstack/react-query";
import {ClipboardList} from "lucide-react";
import api from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {Failure,queryPolicy,titleCase} from "./Shell";

type Fact={start:string;zone:string;teacher_contributions:{topic?:string;objectives?:string};teacher:string;learner?:string;minutes:number;attendance:string;original_seconds:number|null;extra_seconds:number|null;extra_minutes:number;unsubmitted?:string[];activities:number;activities_ended?:number;submissions:number;files:number;pages:string[];homework:string[];work:{title:string;score:{correct:number;possible:number}|null;feedback:string|null}[]};
const measured=(seconds:number|null)=>seconds===null?"Not verified":Math.floor(seconds/60)+" min "+seconds%60+" sec";
export function FactualReport({id,zone}:{id:string;zone?:string}){
  const me=useAuthStore(s=>s.user?.id);
  const q=useQuery({queryKey:["lesson-facts",me,id],enabled:!!me,queryFn:async({signal})=>(await api.get("/english/lessons/"+id+"/factual-report/",{signal})).data.data as {report:Fact|null},...queryPolicy});
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  const f=q.data?.report;
  if(!f)return <p id="automatic-lesson-report" className="my-3 text-sm" role="status">{q.isPending?"Loading lesson records...":"The automatic lesson report will appear once the lesson has been finalized."}</p>;
  const pub=f.teacher_contributions??{},timeZone=zone||f.zone||"UTC";
  return <section id="automatic-lesson-report" aria-label="Automatic lesson report" className="my-4 border-t pt-3">
    <h2 className="text-xl font-semibold"><ClipboardList aria-hidden className="mr-2 inline text-primary" size={19}/>Automatic lesson report</h2>
    <p>{new Date(f.start).toLocaleString(undefined,{timeZone})} · {timeZone}</p>
    <p className="text-sm">{[f.teacher&&"Teacher: "+f.teacher,f.learner&&"Learner: "+f.learner].filter(Boolean).join(" · ")}</p>
    <dl className="my-4 grid grid-cols-2 gap-3 sm:grid-cols-4">{[["Scheduled",f.minutes+" min"],["Verified scheduled time together",measured(f.original_seconds)],["Automatic attendance",titleCase(f.attendance)],["Approved extra time",f.extra_minutes+" min"]].map(([k,v])=><div key={k}><dt className="text-sm">{k}</dt><dd className="font-semibold">{v}</dd></div>)}</dl>
    {f.extra_minutes>0&&<p>Verified extra time together: {measured(f.extra_seconds)}</p>}
    <p>{f.activities?[f.activities+" started",f.activities_ended!==undefined?f.activities_ended+" ended":null,f.submissions+" submissions"].filter(Boolean).join(" · "):"No structured activity was recorded."}</p>
    {f.unsubmitted?.map((name,i)=><p key={i}>{name}: no learner submission</p>)}
    {f.work.map((w,i)=><p key={i}>{w.title}: {w.score?w.score.correct+" / "+w.score.possible+" (released result)":"No released score"}{w.feedback&&" · "+w.feedback}</p>)}
    {f.pages.length>0&&<p>Teaching pages: {f.pages.join(", ")}</p>}
    {f.files>0&&<p>Shared files: {f.files}</p>}
    {f.homework.length>0&&<p>Assigned homework: {f.homework.join(", ")}</p>}
    {(pub.topic||pub.objectives)&&<div className="mt-2 text-sm"><strong>Recorded by the teacher</strong>
      {pub.topic&&<p className="whitespace-pre-wrap break-words">Lesson topic: {pub.topic}</p>}{pub.objectives&&<p className="whitespace-pre-wrap break-words">Learning objectives: {pub.objectives}</p>}</div>}
    <p className="mt-2 text-sm text-muted-foreground">Attendance and classroom activity are not skill assessments.</p>
  </section>;
}
