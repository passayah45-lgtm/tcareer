"use client";
import {useRouter} from "next/navigation";
import {useData} from "./StudyData";
import {catalogue,useProgramme} from "./Programme";
import {FieldMark} from "@/components/shared/FieldMark";
import {input} from "./Shell";

type Language={name:string;code:string;available:boolean};
export function LanguageFilter(){
  const {code}=useProgramme(), router=useRouter(), q=useData<{results:Language[]}>("/learning/languages/");
  const available=q.data?.results.filter(l=>l.available);
  if(!available?.length)return null;
  return <label className="mb-4 block max-w-sm font-medium">Teaching language<FieldMark required={false}/>
    <select className={input} aria-required={false} value={code} onChange={e=>{
      const next=available.find(l=>l.code===e.target.value);
      if(next)router.push((next.code==="en"?"/language-learning":catalogue+"/"+next.code)+"/teachers");
    }}>{available.map(l=><option key={l.code} value={l.code}>{l.name}</option>)}</select></label>;
}
