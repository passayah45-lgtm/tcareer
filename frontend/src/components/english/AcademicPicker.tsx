"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useState} from "react";
import api from "@/lib/api/client";
import {Failure,Pager,input} from "./Shell";
import {base,usePage} from "./StudyData";
import type {Definition} from "./activities/types";
const library=base+"academic/library/";
function Choices({apply}:{apply:(d:Definition)=>void}){
 const [page,set]=useState(1),[id,select]=useState(""),[busy,wait]=useState(false),[error,fail]=useState<unknown>();
 const q=usePage<{id:string;title:string;level:string}>(library+"?kind=resource&page="+page);
 async function copy(){wait(true);fail(null);try{const {data}=await api.get(library+id+"/teaching-source/");apply(data.data.definition)}catch(e){fail(e)}finally{wait(false)}}
 return <div className="space-y-2"><RequiredFieldsKey/>{q.isPending?<p role="status">Loading resources...</p>:q.isError?<Failure error={q.error} retry={q.refetch}/>:q.data.count?<><label><span>Published activity<FieldMark required={true}/></span><select aria-required={true} className={input} value={id} onChange={e=>select(e.target.value)}><option value="">Choose an activity</option>{q.data.rows.map(r=><option key={r.id} value={r.id}>{r.level}: {r.title}</option>)}</select></label><Pager page={page} set={n=>{set(n);select("")}} count={q.data.count}/><button type="button" disabled={!id||busy} onClick={copy}>Use in this draft</button></>:<p>No published activities available.</p>}{error!=null&&<Failure error={error}/>}</div>
}
export function AcademicPicker({apply}:{apply:(d:Definition)=>void}){
 const [open,set]=useState(false);
 return <details open={open} onToggle={e=>set(e.currentTarget.open)}><summary>Use a published teaching resource</summary>{open&&<Choices apply={d=>{apply(d);set(false)}}/>}</details>
}
