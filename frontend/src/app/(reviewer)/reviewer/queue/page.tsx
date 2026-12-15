"use client";

import { useState } from "react";
import {useQuery} from "@tanstack/react-query";
import {useSearchParams} from "next/navigation";
import {useAuthStore} from "@/stores/auth.store";
import {friendlyError} from "@/lib/api/friendly-error";
import Link from "next/link";
import {Search, ChevronRight} from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import { getReviewerQueue } from "@/lib/api/courses.api";
import {getReviewerDashboard,getLessons,createReviewAssignment} from "@/lib/api/courses.api";
import {useReviewSubmission} from "@/components/shared/ReviewSubmission";
import {FormField} from "@/components/shared/FormField";
import {RequiredFieldsKey} from "@/components/shared/FieldMark";
import type { ReviewAssignment } from "@/types/course.types";

function targetHref(item: ReviewAssignment) {
  if (item.target_type === "lesson") return `/reviewer/lessons/${item.target_id}?course=${item.course || ""}`;
  if (item.target_type === "assessment") return `/reviewer/questions/${item.target_id}?course=${item.course || ""}`;
  if (item.target_type === "project") return `/reviewer/projects/${item.target_id}?course=${item.course || ""}`;
  return `/reviewer/courses/${item.course || item.target_id}`;
}

export default function ReviewerQueuePage() {
  const user=useAuthStore(s=>s.user);
  const search=useSearchParams();
  const filter=search.get("filter") || "me";
  const page=Math.max(1,Number(search.get("page"))||1);
  const params:Record<string,string>={page:String(page)};
  for(const key of ["search","status","target_type","priority"]){const v=search.get(key);if(v)params[key]=v;}
  if(filter==="me")params.assigned="me";
  if(filter==="overdue"||filter==="completed")params[filter]="true";
  function update(changes:Record<string,string>,reset=false){
    const next=new URLSearchParams(reset?"":search.toString());
    next.delete("page");
    for(const [key,value] of Object.entries(changes)){if(value)next.set(key,value);else next.delete(key);}
    window.history.replaceState(null,"","/reviewer/queue"+(next.size?"?"+next:""));
  }
  const query=useQuery({queryKey:["review-queue",user?.id,params],gcTime:0,retry:false,enabled:!!user,
    queryFn:()=>getReviewerQueue(params)});
  const assignments=query.data?.results??[];
  const error=query.isError?friendlyError(query.error):null;
  const loading=query.isLoading;
  const dashboard=useQuery({queryKey:["reviewer-dashboard",user?.id],queryFn:getReviewerDashboard,retry:false,gcTime:0});
  const [assignmentId,setAssignmentId]=useState("");
  const [lesson,setLesson]=useState("");
  const selected=assignments.find(a=>a.id===assignmentId);
  const course=selected?.course;
  const lessons=useQuery({queryKey:["review-lesson-choices",user?.id,course],queryFn:()=>getLessons(course!),enabled:!!course,retry:false,gcTime:0});
  const submission=useReviewSubmission();

  return (
    <>
      <Navbar />
      <main className="max-w-7xl mx-auto px-4 py-8 space-y-6">
        <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-sm font-semibold text-primary">Academic review</p>
            <h1 className="text-2xl md:text-3xl font-bold">Review queue</h1>
            <p className="text-sm text-muted-foreground mt-1">Assigned, overdue, high-priority, and completed academic review work.</p>
          </div>
          <Link href="/reviewer/dashboard" className="btn-base btn-secondary">Dashboard</Link>
        </div>

        <div className="flex flex-wrap gap-2">
          {["me", "all", "overdue","completed"].map((value) => (
            <button key={value} type="button" className={filter === value ? "btn-base btn-primary" : "btn-base btn-secondary"} aria-pressed={filter===value} onClick={() => update({filter:value})}>
              {value === "me" ? "Assigned to me" : value==="overdue"?"Overdue":value==="completed"?"Completed":"All in scope"}
            </button>
          ))}
        </div>

        <form role="search" className="grid items-end gap-3 border-y py-4 sm:grid-cols-2 lg:grid-cols-4" onSubmit={e=>{
          e.preventDefault();update({search:String(new FormData(e.currentTarget).get("search")||"").trim()});
        }}>
          <FormField label="Search assignments"><input key={params.search||""} name="search" type="search" maxLength={160} defaultValue={params.search||""} placeholder="Title, course or subject" className="input"/></FormField>
          {([
            ["status","Review status",["draft","needs_review","under_review","changes_requested","approved","rejected","published","archived"]],
            ["target_type","Material",["course","lesson","assessment","project","resource"]],
            ["priority","Priority",["low","normal","high","urgent"]],
          ] as const).map(([key,label,values])=><FormField label={label} key={key}><select className="input" value={params[key]||""} onChange={e=>update({[key]:e.target.value})}>
            <option value="">All</option>{values.map(v=><option key={v} value={v}>{readable(v)}</option>)}</select></FormField>)}
          <div className="flex gap-2"><button className="btn-base btn-secondary"><Search size={16} aria-hidden/>Search</button>
            <button type="reset" className="btn-base btn-secondary" onClick={()=>update({},true)}>Clear filters</button></div>
        </form>

        {dashboard.data?.can_assign_platform_content && filter==="all" && assignments.some(a=>a.course) &&
          <form className="grid gap-3 border-y py-4" onSubmit={e=>{e.preventDefault();if(!selected||!lesson)return;
            void submission.run(async()=>{await createReviewAssignment({target_type:"lesson",target_id:lesson,reviewer_id:selected.assigned_reviewer,subject:selected.subject});setLesson("");await query.refetch();},"Lesson assigned.");}}>
            <h2 className="text-lg font-semibold">Assign a lesson</h2><RequiredFieldsKey/>
            <FormField label="Course and reviewer"><select required className="input" value={assignmentId} onChange={e=>{setAssignmentId(e.target.value);setLesson("");}}>
              <option value="">Choose an existing review team</option>{assignments.filter(a=>a.course).map(a=><option key={a.id} value={a.id}>{a.course_title} · {a.reviewer_name || "Assigned reviewer"}</option>)}
            </select></FormField>
            <FormField label="Lesson"><select required className="input" value={lesson} disabled={!course || lessons.isLoading} onChange={e=>setLesson(e.target.value)}>
              <option value="">Choose a lesson</option>{lessons.data?.map(l=><option key={l.id} value={l.id}>{l.title}</option>)}
            </select></FormField>
            {lessons.isError && <p role="alert">{friendlyError(lessons.error).message}</p>}
            <div><button className="btn-base btn-primary" disabled={!lesson || submission.status==="saving"}>Assign lesson</button></div>
            <p role="status">{submission.message}</p>
          </form>}
        {loading ? (
          <div className="h-52 rounded-xl bg-muted animate-pulse" />
        ) : error ? (
          <div role="alert" className="space-y-3"><p>{error.message}</p>{error.retryable && <button type="button" className="btn-base btn-secondary" onClick={()=>void query.refetch()}>Try again</button>}</div>
        ) : assignments.length === 0 ? (
          <div className="rounded-xl border border-border bg-card p-8 text-center">
            <p className="font-semibold">No review assignments</p>
            <p className="text-sm text-muted-foreground mt-1">Your queue is clear for this filter.</p>
          </div>
        ) : (
          <div className="divide-y divide-border rounded-xl border border-border bg-card">
            <p className="px-4 py-2 text-sm text-muted-foreground" role="status">{query.data?.count} matching {query.data?.count===1?"assignment":"assignments"}</p>
            {assignments.map((item) => {
              const body=(
                <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between">
                  <div>
                    <p className="text-sm text-muted-foreground capitalize">{item.target_type} review</p>
                    <p className="font-semibold">{item.assignment_title || item.lesson_title || item.course_title || "Assigned material"}</p>
                    <p className="text-sm text-muted-foreground">{[item.subject,item.reviewer_name,item.due_date && "Due "+new Date(item.due_date).toLocaleDateString()].filter(Boolean).join(" · ")}</p>
                  </div>
                  <div className="flex flex-wrap gap-2 text-xs">
                    <span className="rounded-full border border-border px-2 py-1">{readable(item.review_status)}</span>
                    <span className="rounded-full border border-border px-2 py-1 capitalize">{item.priority}</span>
                    {item.is_overdue && <span className="rounded-full border border-red-200 bg-red-50 px-2 py-1 text-red-700">Overdue</span>}
                  </div>
                </div>
              );
              const actionable=!item.completed_at && item.assigned_reviewer===user?.id && item.target_type!=="resource";
              return actionable?<Link key={item.id} href={targetHref(item)} className="flex items-center justify-between gap-3 p-4 hover:bg-muted/50">{body}<ChevronRight size={18} aria-hidden/></Link>:
                <div key={item.id} className="p-4">{body}</div>;
            })}
          </div>
        )}
        {query.data && (page>1 || query.data.next) && <nav aria-label="Queue pages" className="flex items-center gap-3">
          <button className="btn-base btn-secondary" disabled={page===1} onClick={()=>update({page:String(page-1)})}>Previous</button>
          <span>Page {page}</span><button className="btn-base btn-secondary" disabled={!query.data.next} onClick={()=>update({page:String(page+1)})}>Next</button>
        </nav>}
      </main>
    </>
  );
}

function readable(value:string){return value.charAt(0).toUpperCase()+value.slice(1).replaceAll("_"," ");}
