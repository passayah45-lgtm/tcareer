"use client";
import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { getLearningRecords, type LearningRecord } from "@/lib/api/ai.api";

function Records() {
  const kind = useSearchParams().get("kind") === "quizzes" ? "quizzes" : "lessons";
  const [page,setPage] = useState(1);
  const [records,setRecords] = useState<LearningRecord[]>([]);
  const [next,setNext] = useState(false);
  const [state,setState] = useState("loading");
  useEffect(()=>{
    let current=true;
    getLearningRecords(kind,page).then(result=>{
      if(current){setRecords(result.rows);setNext(result.hasNext);setState("ready");}
    }).catch(()=>{if(current)setState("failed");});
    return ()=>{current=false;};
  },[kind,page]);
  return <main className="max-w-3xl mx-auto space-y-4 px-4 py-8">
    <Link className="btn-base btn-secondary" href="/ai/learning">Learning tutor</Link>
    <h1 className="text-2xl font-semibold">{kind==="quizzes"?"Quiz results":"Completed lessons"}</h1>
    {state !== "ready" ? <p role="status">{state==="failed"?"We couldn't load your records. Please reload and try again.":"Loading records..."}</p> :
      <><ul className="divide-y">{records.map(row=><li key={row.id} className="flex justify-between gap-3 py-3"><span>{row.lesson__title || row.enrollment__course__title}</span><span>{row.percentage !== undefined ? row.percentage+"% · " : ""}{(row.created_at || row.completed_at) ? new Date((row.created_at || row.completed_at)!).toLocaleDateString() : ""}</span></li>)}</ul>
      {!records.length && <p>{kind==="quizzes"?"No quiz results yet.":"No completed lessons yet."}</p>}
      {(page>1 || next) && <nav aria-label="Record pages"><button className="btn-base" disabled={page===1} onClick={()=>{setState("loading");setPage(page-1);}}>Previous</button><button className="btn-base" disabled={!next} onClick={()=>{setState("loading");setPage(page+1);}}>Next</button></nav>}</>}
  </main>;
}
export default function Page(){return <Suspense fallback={<p>Loading records...</p>}><Records/></Suspense>;}
