"use client";
import {useState, type FormEvent} from "react";
import {ChevronRight, ListOrdered, Plus} from "lucide-react";
import {FieldMark,RequiredFieldsKey} from "@/components/shared/FieldMark";
import api from "@/lib/api/client";
import {useData} from "./StudyData";
import {Failure,button,input,titleCase} from "./Shell";
import ui from "./WorkspaceUI.module.css";

type Entry={code:string;name:string;native:string;direction:string;position:number;state:string;
  script:string;description:string;framework_id:string|null;version:string};
type Scale={id:string;name:string;levels:string[]};
const states=["configured","preparation","published","unavailable","archived"];
const labels:Record<string,string>={preparation:"Academic preparation",unavailable:"Temporarily unavailable"};
const url="/learning/manage/";

export function LanguageManagement(){
  const q=useData<{languages:Entry[];scales:Scale[]}>(url);
  const [filter,setFilter]=useState(""),[search,find]=useState(""),[error,fail]=useState<unknown>();
  const [row,setRow]=useState<Entry|"new"|"scale"|null>(null);
  const [busy,wait]=useState(false),[message,say]=useState(""),[issue,mark]=useState("");
  const entry=typeof row==="object"?row:null;
  const [state,setState]=useState("configured");
  const needsScale=["published","preparation"].includes(state);
  function open(item:typeof row){
    setState(typeof item==="object"&&item?item.state:"configured");
    mark("");fail(null);say("");setRow(item);
  }
  const field=(key:string)=>({name:key,"aria-invalid":issue===key,
    "aria-describedby":issue===key?"language-issue":undefined});
  const errors:Record<string,string>={name:"Choose a distinct scale name.",levels:"Use distinct level names in order.",
    display_name:"Choose a distinct display name, including the variety where applicable.",code:"Check the language code.",framework_id:"Choose a scale. Existing records keep their original scale.",
    state:"Publish independently reviewed material before opening a language."};
  function note(key:string){
    return key===issue?<span id="language-issue" role="alert" className="block text-sm text-destructive">
      {errors[key]??"Check this value and try again."}</span>:null;
  }
  async function save(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    if(busy)return;
    const form=e.currentTarget;
    const values=Object.fromEntries(new FormData(form));
    const data=row==="scale"?{name:values.name,levels:String(values.levels).split("\n").map(v=>v.trim()).filter(Boolean)}:
      {...values,position:Number(values.position),framework_id:values.framework_id||null,state,
        ...(entry?{version:entry.version}:{})};
    mark("");fail(null);wait(true);
    try{
      await api.post(url,data);
      await q.refetch();
      open(null);say(row==="scale"?"Framework saved.":"Language saved.");
    }catch(err){
      const fields=(err as {response?:{data?:{errors?:{fields?:Record<string,unknown>}}}})?.response?.data?.errors?.fields;
      const key=Object.keys(fields??{}).find(k=>form.elements.namedItem(k));
      if(key){mark(key);(form.elements.namedItem(key) as HTMLElement).focus()}else fail(err);
    }finally{wait(false)}
  }
  if(!q.data)return q.isError?<Failure error={q.error} retry={q.refetch}/>:<p role="status">Loading languages...</p>;
  const data=q.data;
  const rows=data.languages.filter(l=>(!filter||l.state===filter)&&
    [l.code,l.name,l.native,l.script].join(" ").toLowerCase().includes(search.trim().toLowerCase()));
  return <div className="space-y-4">
    {message&&<p role="status">{message}</p>}
    {!row?<><div className="flex flex-wrap items-end gap-3">
      <label className="grow">Search languages<FieldMark required={false}/>
        <input type="search" className={input} value={search} onChange={e=>find(e.target.value)}/></label>
      <label>Status<FieldMark required={false}/><select className={input} value={filter} onChange={e=>setFilter(e.target.value)}>
        <option value="">All statuses</option>{states.map(s=><option key={s} value={s}>{labels[s]??titleCase(s)}</option>)}</select></label>
      <button className={ui.action} onClick={()=>open("scale")}><ListOrdered size={16}/>Add framework</button>
      <button className={button} onClick={()=>open("new")}><Plus size={16}/>Add language</button>
    </div>
    <ul className="divide-y divide-border border-y border-border">{rows.map(l=><li key={l.code}>
      <button className="grid w-full grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 py-4 text-left hover:bg-muted sm:grid-cols-[1fr_1fr_1fr_auto]" onClick={()=>open(l)}>
        <span className="min-w-0 break-words font-semibold">{l.name} <bdi lang={l.code} dir={l.direction} className="font-normal text-muted-foreground">{l.native}</bdi></span>
        <span className="col-start-1 text-sm sm:col-auto">{l.script} · {l.direction.toUpperCase()}</span>
        <span className="col-start-1 text-sm sm:col-auto">{labels[l.state]??titleCase(l.state)}</span>
        <ChevronRight className="col-start-2 row-start-1 text-primary sm:col-start-4" size={17}/>
      </button></li>)}</ul>{!rows.length&&<p>No languages match these filters.</p>}</>:
    <form onSubmit={save} className="grid max-w-3xl gap-4 sm:grid-cols-2">
      <div className="sm:col-span-2"><h2 className="mb-2 text-lg font-semibold">{entry?"Edit "+entry.name:row==="scale"?"Add framework":"Add language"}</h2>
        <RequiredFieldsKey/></div>
      {row==="scale"?<>
        <label>Framework name<FieldMark required/><input {...field("name")} className={input} maxLength={80} required/>{note("name")}</label>
        <label>Levels (one per line, lowest first)<FieldMark required/>
          <textarea {...field("levels")} className={input} dir="auto" rows={5} required/>{note("levels")}</label>
      </>:<>
        {entry?<input type="hidden" name="code" value={entry.code}/>:<label>Language code<FieldMark required={false}/><input {...field("code")} className={input}
          maxLength={10} pattern="[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*" aria-describedby={issue==="code"?"code-help language-issue":"code-help"}/>
          <small id="code-help">Leave blank for an automatic identifier, or enter a standard code such as sus or pt-BR.</small>{note("code")}</label>}
        <label>Display name<FieldMark required/><input {...field("display_name")} className={input} maxLength={100} required defaultValue={entry?.name}/>{note("display_name")}</label>
        <label>Native name<FieldMark required/><input {...field("native_name")} className={input} dir="auto" maxLength={100} required defaultValue={entry?.native}/>{note("native_name")}</label>
        <label>Writing system<FieldMark required/><input {...field("script")} className={input} maxLength={80} required defaultValue={entry?.script}/>{note("script")}</label>
        <label>Reading direction<FieldMark required/><select {...field("direction")} className={input} required defaultValue={entry?.direction}>
          <option value="ltr">Left to right</option><option value="rtl">Right to left</option></select>{note("direction")}</label>
        <label>Display order<FieldMark required/><input {...field("position")} className={input} type="number" min={0} max={1000000} required defaultValue={entry?.position??0}/>{note("position")}</label>
        <label>Availability<FieldMark required/><select {...field("state")} required className={input} value={state} disabled={entry?.code==="en"} onChange={e=>setState(e.target.value)}>
          {states.map(s=><option key={s} value={s}>{labels[s]??titleCase(s)}</option>)}</select>{note("state")}</label>
        <label>Proficiency framework<FieldMark required={needsScale}/><select {...field("framework_id")} className={input} required={needsScale} defaultValue={entry?.framework_id??""}>
          <option value="">Not assigned</option>{data.scales.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select>{note("framework_id")}</label>
        <label className="sm:col-span-2">Description<FieldMark required={false}/><textarea {...field("description")} dir="auto" className={input} maxLength={600} defaultValue={entry?.description}/>{note("description")}</label>
      </>}
      <div className="sm:col-span-2">{!!error&&<Failure error={error}/>}
        <div className="flex flex-wrap gap-3"><button disabled={busy} className={button}>{busy?"Saving...":row==="scale"?"Save framework":"Save language"}</button>
          <button disabled={busy} type="button" className={ui.action} onClick={()=>open(null)}>Cancel</button></div></div>
    </form>}
  </div>
}
