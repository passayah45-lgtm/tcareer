"use client";
import {useState, type FormEvent} from "react";
import Link from "next/link";
import {Plus, Save, Pencil,Archive,ArchiveRestore} from "lucide-react";
import {SubjectIcon,iconLabels} from "./SubjectIcon";
import {FieldMark,RequiredFieldsKey} from "@/components/shared/FieldMark";
import api from "@/lib/api/client";
import {base,useData} from "./StudyData";
import {career,type Subject} from "./CareerEnglish";
import {Shell, input, button, Failure,Pager} from "./Shell";

const empty={id:"",name:"",icon:"briefcase",description:"",industry:"",parent:null,position:0,version:0,archived:false};
function Editor(){
 const path=base+"professions/manage/",q=useData<Subject[]>(path);
 const [row,set]=useState<Subject|null>(null),[busy,wait]=useState(false),[notice,say]=useState(""),[error,fail]=useState<unknown>(null);
 const [issue,invalid]=useState<{key:string;message:string}|null>(null);
 const [search,find]=useState(""),[status,filter]=useState("active"),[page,paginate]=useState(1),[pending,confirm]=useState<Subject|null>(null);
 const rows=q.data??[],byId=new Map(rows.map(c=>[c.id,c]));
 const shown=rows.filter(c=>(status==="all"||(status==="archived")===c.archived)&&[c.name,c.industry].some(t=>t.toLowerCase().includes(search.trim().toLowerCase())));
 async function archive(c:Subject){
  if(busy)return;wait(true);fail(null);try{await api.post(path+c.id+"/",{version:c.version,name:c.name,archived:!c.archived});await q.refetch();confirm(null);paginate(1);say(c.archived?"Category restored.":"Category archived.");}catch(e){fail(e)}finally{wait(false)}
 }
 function edit(value:Subject|null){set(value);invalid(null);fail(null);say("")}
 async function save(e:FormEvent<HTMLFormElement>){
  e.preventDefault();if(!row||busy)return;
  const form=e.currentTarget;invalid(null);fail(null);wait(true);
  const {name,industry,description,parent,position,icon}=row;
  try{await api.post(path+(row.id?row.id+"/":""),{name,industry,description,parent,position,icon,...(row.id?{version:row.version}:{})});
   await q.refetch();set(null);say("Category saved.");
  }catch(err){const fields=(err as {response?:{data?:{errors?:{fields?:Record<string,unknown>}}}})?.response?.data?.errors?.fields;
   const key=Object.keys(fields??{}).find(k=>["name","parent","position","industry","description"].includes(k));
   if(key){invalid({key,message:key==="name"?"Choose a distinct category name.":key==="parent"?"Choose a parent outside this category's branch.":"Check this value and try again."});(form.elements.namedItem(key) as HTMLElement)?.focus()}else fail(err);
  }finally{wait(false)}
 }
 const msg=(key:string)=>issue?.key===key?<small role="alert" id={"error-"+key}>{issue.message}</small>:null;
 return <><Link className="btn-base btn-secondary" href={career}>Career English catalogue</Link>
 {q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?<p role="status">Loading directory...</p>:<div className="mt-4 space-y-4">
 <p role="status">{notice}</p>
 {row?<form onSubmit={save} className="grid max-w-3xl gap-4 sm:grid-cols-2"><RequiredFieldsKey/>
 <label className="sm:col-span-2">Category name<FieldMark required/><input autoFocus className={input} name="name" required maxLength={100} value={row.name} aria-invalid={issue?.key==="name"} aria-describedby={issue?.key==="name"?"error-name":undefined} onChange={e=>set({...row,name:e.target.value})}/>{msg("name")}</label>
 <label className="sm:col-span-2">Description<FieldMark required={false}/><textarea className={input} name="description" maxLength={500} value={row.description} onChange={e=>set({...row,description:e.target.value})}/>{msg("description")}</label>
 <label>Industry<FieldMark required={false}/><input className={input} name="industry" maxLength={100} value={row.industry} onChange={e=>set({...row,industry:e.target.value})}/>{msg("industry")}</label>
 <label>Parent category<FieldMark required={false}/><select className={input} name="parent" value={row.parent??""} onChange={e=>set({...row,parent:e.target.value||null})}><option value="">No parent</option>{q.data.filter(c=>c.id!==row.id).map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select>{msg("parent")}</label>
 <label>Display order<FieldMark required={false}/><input className={input} type="number" min={0} max={1000000} name="position" value={row.position} onChange={e=>set({...row,position:Number(e.target.value)})}/>{msg("position")}</label>
 <label>Category icon<FieldMark required={false}/><span className="flex items-center gap-2"><SubjectIcon name={row.icon}/><select className={input} value={row.icon} onChange={e=>set({...row,icon:e.target.value})}>{Object.entries(iconLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></span></label>
 {error!=null&&<Failure error={error}/>}<div className="flex gap-2 sm:col-span-2"><button disabled={busy} className={button}><Save size={16}/>{busy?"Saving...":"Save category"}</button><button type="button" className="btn-base btn-secondary" disabled={busy} onClick={()=>edit(null)}>Cancel</button></div>
 </form>:<><div className="flex flex-wrap items-end gap-3 border-y py-4"><label className="grow">Search categories<input className={input} type="search" value={search} onChange={e=>{find(e.target.value);paginate(1)}}/></label><label>Status<select className={input} value={status} onChange={e=>{filter(e.target.value);paginate(1)}}><option value="active">Active</option><option value="archived">Archived</option><option value="all">All statuses</option></select></label><button className={button} onClick={()=>{confirm(null);edit({...empty})}}><Plus size={16}/>Add category</button></div>
 {pending&&<div className="border-l-2 border-primary p-3" role="group" aria-label="Confirm category change"><strong>{pending.archived?"Restore":"Archive"} {pending.name}?</strong><p>Courses and learner records will be kept.</p><button disabled={busy} className={button} onClick={()=>archive(pending)}>Confirm {pending.archived?"restore":"archive"}</button> <button disabled={busy} className="btn-base btn-secondary" onClick={()=>confirm(null)}>Cancel</button></div>}
 {error!=null&&<Failure error={error}/>}
 <ul className="divide-y">{shown.slice((page-1)*12,page*12).map(c=><li key={c.id} className="flex flex-wrap items-center gap-3 py-3"><SubjectIcon name={c.icon}/><div className="min-w-0 grow"><strong>{c.name}</strong><p className="text-sm text-muted-foreground">{[c.archived?"Archived":"Active",c.industry,c.parent&&byId.get(c.parent)?.name].filter(Boolean).join(" · ")}</p></div><button className="btn-base btn-secondary" aria-label={"Edit "+c.name} onClick={()=>{confirm(null);edit(c)}}><Pencil size={15}/>Edit</button><button className="btn-base btn-secondary" aria-label={(c.archived?"Restore ":"Archive ")+c.name} title={c.archived?"Restore":"Archive"} onClick={()=>{confirm(c);fail(null)}}>{c.archived?<ArchiveRestore size={16}/>:<Archive size={16}/>}</button></li>)}</ul>{!shown.length&&<p>No categories match these filters.</p>}<Pager page={page} count={shown.length} set={paginate}/></>}
 </div>}</>;
}
export default function ProfessionalDirectory(){return <Shell role="signed-in" title="Professional categories"><Editor/></Shell>}
