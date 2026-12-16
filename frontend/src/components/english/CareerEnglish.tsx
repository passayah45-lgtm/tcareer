"use client";
import Link from "next/link";
import {useState} from "react";
import {useAuthStore} from "@/stores/auth.store";
import {ArrowRight, BookOpen, Layers, NotebookPen, Search} from "lucide-react";
import {SubjectIcon} from "./SubjectIcon";
import {FieldMark} from "@/components/shared/FieldMark";
import {base, root, useData} from "./StudyData";
import {Shell, Failure, input, button} from "./Shell";

export type Subject={id:string; name:string; icon:string; description:string; industry:string; parent:string|null; position:number; archived:boolean; version:number};
type Course={slug:string;level:string;title:string;status:string|null;progress:{total_lessons:number;completed_lessons:number}|null};
type Material={id:string;title:string;level:string;kind:string;demo:boolean};
type PublicSubject=Pick<Subject,"id"|"name"|"description"|"industry"|"icon">&{course_count:number};
type Catalogue={categories:PublicSubject[];category:PublicSubject|null;courses:Course[];materials:Material[];levels:string[];industries:string[]};
export const career=root+"/career-english";
export function CareerEnglish({id}:{id?:string}){
 return <Shell title="Career English"><Browse id={id}/></Shell>;
}
function Browse({id}:{id?:string}){
 const [filters,set]=useState(""),q=useData<Catalogue>(base+"professions/"+(id?id+"/":"")+"?"+filters);
 const data=q.data;
 const signedIn=useAuthStore(s=>s.isAuthenticated),checking=useAuthStore(s=>s.isLoading);
 return <div className="space-y-6">
 {id&&<Link className="btn-base btn-secondary" href={career}>All professional categories</Link>}
 {data?.category?<header className="flex items-center gap-3"><SubjectIcon name={data.category.icon}/><div><h2 className="text-xl font-semibold">{data.category.name}</h2>{data.category.description&&data.category.description!==data.category.name&&<p>{data.category.description}</p>}</div></header>:!id&&<p className="text-muted-foreground">Build the English skills you use at work. Explore courses, learning pathways and practice by profession.</p>}
 <form className="grid gap-3 border-y py-4 sm:grid-cols-2 lg:grid-cols-4 items-end" onSubmit={e=>{e.preventDefault();const pairs=new URLSearchParams();new FormData(e.currentTarget).forEach((v,k)=>{if(String(v).trim())pairs.set(k,String(v).trim())});set(pairs.toString())}}>
 <label>Search courses or subjects<FieldMark required={false}/><input className={input} name="search" type="search" maxLength={120}/></label>
 <label>Industry<FieldMark required={false}/><select name="industry" className={input}><option value="">All industries</option>{data?.industries.map(v=><option key={v}>{v}</option>)}</select></label>
 <label>English level<FieldMark required={false}/><select name="level" className={input}><option value="">All levels</option>{data?.levels.map(v=><option key={v}>{v}</option>)}</select></label>
 <div className="flex gap-2"><button className={button}><Search size={16}/>Search</button><button className="btn-base btn-secondary" type="reset" onClick={()=>set("")}>Clear</button></div></form>
 {q.isError?<Failure error={q.error} retry={q.refetch}/>:!data?<p role="status">Loading Career English...</p>:<>
 {!id&&<section><h2 className="text-lg font-semibold">Professional categories</h2><div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{data.categories.map(c=><Link key={c.id} className="flex items-start gap-3 rounded-md border border-border bg-card p-4 hover:border-primary focus-visible:ring-2" href={career+"/"+c.id}><SubjectIcon name={c.icon}/><div className="min-w-0 grow"><strong>{c.name}</strong>{c.industry&&c.industry!==c.name&&<p className="text-sm">{c.industry}</p>}{c.description&&c.description!==c.name&&<p className="text-sm text-muted-foreground">{c.description}</p>}<p className="mt-2 text-xs text-muted-foreground">{c.course_count===0?"No matching courses":c.course_count+" "+(c.course_count===1?"course":"courses")}</p></div><ArrowRight size={16} aria-hidden/></Link>)}</div>{!data.categories.length&&<p>No matching professional categories.</p>}</section>}
 <section><h2 className="text-lg font-semibold">Courses</h2>{data.courses.map(c=><Link key={c.slug} className="flex flex-wrap items-center gap-3 border-b py-3" href={"/courses/"+c.slug}><BookOpen size={18}/><span className="grow"><strong>{c.title}</strong>{c.level&&<small className="block text-muted-foreground">{c.level}</small>}</span>{c.progress&&<span>{c.progress.completed_lessons} of {c.progress.total_lessons} {c.progress.total_lessons===1?"lesson":"lessons"} completed</span>}<span>{c.status==="completed"?"Review course":c.status==="active"?c.progress?.completed_lessons?"Continue learning":"Start learning":"View course"}</span><ArrowRight size={16}/></Link>)}{!data.courses.length&&<p className="py-3 text-muted-foreground">No published courses match this selection.</p>}</section>
 {signedIn?["curriculum","resource"].map(kind=>{const rows=data.materials.filter(m=>m.kind===kind),Icon=kind==="curriculum"?Layers:NotebookPen,label=kind==="curriculum"?"Learning pathways":"Independent practice";return <section key={kind}><h2 className="flex items-center gap-2 text-lg font-semibold"><Icon size={19}/>{label}</h2>{rows.map(m=><Link key={m.id} href={career+"/material/"+m.id} className="flex flex-wrap items-center gap-3 border-b py-3 focus-visible:ring-2"><div className="grow"><strong>{m.title}</strong><p className="text-sm text-muted-foreground">{m.demo?"Local demo · ":""}{m.level}</p></div><span className="text-primary">View {kind==="curriculum"?"pathway":"activity"}</span><ArrowRight size={16}/></Link>)}{!rows.length&&<p className="py-2 text-muted-foreground">No published {kind==="curriculum"?"pathways":"practice activities"} match this selection.</p>}</section>}):!checking&&<Link className="btn-base btn-secondary" href={"/login?next="+encodeURIComponent(career+(id?"/"+id:""))}>Sign in to view learning materials</Link>}
 <p className="text-sm text-muted-foreground">These courses develop professional English. Completion does not confer a professional licence or qualification.</p></>}
 </div>;
}
