import Link from "next/link";
import {ArrowRight, BookOpen, CalendarDays, Clock, Flag, Gauge, ListChecks} from "lucide-react";
import type {AIStudyPlan} from "@/types/ai.types";

export function StudyPlanSummary({plan,live=false}:{plan:AIStudyPlan;live?:boolean}){
 const resources=plan.recommended_lessons.filter(r=>typeof r.title==="string");
 const lessons=resources.filter(r=>typeof r.course_slug==="string"&&typeof r.id==="string");
 const historical=resources.filter(r=>!lessons.includes(r));
 const facts=[[CalendarDays,"Frequency",plan.cadence],[Clock,"Daily study",plan.available_minutes_per_day+" minutes"],[Gauge,"Study pace",plan.pace],[Flag,"Deadline",plan.deadline||"Not set"]] as const;
 return <section className="grid min-w-0 gap-4"><header><h2 className="text-xl font-semibold">{plan.title}</h2>
 {plan.simulated&&<p className="mt-1 text-sm text-muted-foreground">Simulated plan preview. These example objectives are not a personal skills assessment.</p>}</header>
 <dl className="grid grid-cols-2 gap-3 border-y border-border py-3">{facts.map(([Icon,label,value])=><div key={label}><dt className="flex items-center gap-2 text-sm text-muted-foreground"><Icon size={15} aria-hidden/>{label}</dt><dd className="mt-1 font-medium capitalize">{value}</dd></div>)}</dl>
 {plan.milestones.length>0&&<section><h3 className="flex items-center gap-2 font-semibold"><ListChecks size={18} aria-hidden/>Study objectives</h3><ul className="mt-2 list-disc space-y-1 pl-5">{plan.milestones.filter(s=>typeof s.title==="string").map((s,i)=><li key={i}>{String(s.title)}</li>)}</ul></section>}
 <section><h3 className="flex items-center gap-2 font-semibold"><BookOpen size={18} aria-hidden/>Recommended lessons</h3><ul className="mt-2 space-y-2">{lessons.map((r,i)=><li key={i}>{live&&typeof r.course_slug==="string"&&typeof r.id==="string"?<Link className="flex items-center justify-between gap-2 rounded-md border p-3 hover:bg-muted focus-visible:ring-2" href={`/learn/${encodeURIComponent(r.course_slug)}/${encodeURIComponent(r.id)}`}>{String(r.title)}<ArrowRight size={16} aria-hidden/></Link>:<span>{String(r.title)}</span>}</li>)}</ul>{!lessons.length&&<p className="text-sm text-muted-foreground">No unfinished lessons available in this plan.</p>}</section>
 {historical.length>0&&<section><h3 className="font-semibold">Other saved resources</h3>{historical.map((r,i)=><p key={i}>{String(r.title)}</p>)}</section>}
 {typeof plan.plan.summary==="string"&&<p className="text-sm text-muted-foreground">{plan.plan.summary}</p>}</section>;
}
