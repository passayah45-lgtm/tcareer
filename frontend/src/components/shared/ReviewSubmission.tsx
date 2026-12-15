"use client";
import Link from "next/link";
import {useRef,useState} from "react";
import {friendlyError} from "@/lib/api/friendly-error";

export function useReviewSubmission(){
  const pending=useRef(false);
  const [status,setStatus]=useState<"idle"|"saving"|"done"|"failed">("idle");
  const [message,setMessage]=useState("");
  async function run(action:()=>Promise<unknown>, confirmation:string){
    if(pending.current)return;
    pending.current=true;setStatus("saving");setMessage("Submitting review...");
    try{await action();setStatus("done");setMessage(confirmation);}
    catch(e){setStatus("failed");setMessage(friendlyError(e).message);}
    finally{pending.current=false;}
  }
  return {run,status,message};
}

export function ReviewResult({result}:{result:ReturnType<typeof useReviewSubmission>}){
  return <div className="flex flex-wrap items-center gap-4">
    <p role="status" className={result.status==="failed"?"text-destructive":"text-sm"}>{result.message}</p>
    <Link className="btn-base btn-secondary" href="/reviewer/queue">Back to review queue</Link>
  </div>;
}

export const decisionLabels:Record<string,string>={
  approve:"Approve",approve_minor_edits:"Approve with minor edits",request_changes:"Request changes",
  reject:"Reject",escalate:"Escalate for review",
};
