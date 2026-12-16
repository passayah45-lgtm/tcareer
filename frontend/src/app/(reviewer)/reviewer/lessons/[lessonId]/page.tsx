"use client";
import {decisionLabels, ReviewResult, useReviewSubmission} from "@/components/shared/ReviewSubmission";
import {RequiredFieldsKey} from "@/components/shared/FieldMark";
import {useQuery, useQueryClient} from "@tanstack/react-query";
import {BookOpen, ClipboardCheck} from "lucide-react";
import Link from "next/link";
import {friendlyError} from "@/lib/api/friendly-error";
import {useAuthStore} from "@/stores/auth.store";


import { FormField } from "@/components/shared/FormField";
import { useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { Navbar } from "@/components/layout/Navbar";
import { getReviewLessonPreview, structuredLessonReview } from "@/lib/api/courses.api";

const groups = [
  ["Learning goals", ["educational_accuracy","objective_alignment","assessment_alignment"]],
  ["Language and practice", ["clarity","grammar","examples","exercises"]],
  ["Resources and access", ["resource_quality","accessibility","copyright"]],
] as const;

export default function ReviewerLessonPage() {
  const params = useParams<{ lessonId: string }>();
  const search = useSearchParams();
  const user=useAuthStore(s=>s.user);
  return <LessonReview key={[user?.id,params.lessonId,search.get("course")].join(":")} lesson={params.lessonId} course={search.get("course")} userId={user?.id}/>;
}

function LessonReview({lesson,course,userId}:{lesson:string;course:string|null;userId?:string}){
  const cache=useQueryClient();
  const preview=useQuery({queryKey:["review-lesson-preview",userId,lesson,course],queryFn:()=>getReviewLessonPreview(lesson,course),enabled:!!userId,retry:false,gcTime:0});
  const [decision, setDecision] = useState("");
  const [invalid,setInvalid]=useState(false);
  const [comments, setComments] = useState<Record<string, string>>({});
  const result = useReviewSubmission();

  async function submit() {
    if(!preview.data || preview.isError || !decision)return;
    const courseId=preview.data.course;
    await result.run(async()=>{
      await structuredLessonReview(courseId, lesson, {decision, section_comments: comments});
      await Promise.all(["review-queue","reviewer-dashboard"].map(key=>cache.invalidateQueries({queryKey:[key,userId]})));
    }, "Lesson review submitted.");
  }

  return (
    <>
      <Navbar />
      <main className="max-w-5xl mx-auto px-4 py-8 space-y-6">
        <div>
          <Link href="/reviewer/queue" className="text-sm font-semibold text-primary">Review queue</Link>
          <h1 className="text-2xl font-bold">Structured lesson review</h1>
        </div>
        {result.status==="done" ? <ReviewResult result={result}/> : preview.isError ? <div role="alert"><p>{friendlyError(preview.error).message}</p>
          {friendlyError(preview.error).retryable && <button className="btn-base btn-secondary" onClick={()=>void preview.refetch()}>Try again</button>}</div> :
          !preview.data ? <p role="status">Loading assigned lesson...</p> : <>
        <section className="border-y py-5 space-y-2" aria-label="Lesson preview">
          <p className="flex items-center gap-2 text-sm text-muted-foreground"><BookOpen size={18} aria-hidden/>{preview.data.course_title} · {preview.data.type} · {preview.data.status}</p>
          <h2 className="text-xl font-semibold">{preview.data.title}</h2>
          <p className="whitespace-pre-wrap break-words">{preview.data.content || "This lesson has no written content to preview."}</p>
        </section>
        <form className="space-y-5" onSubmit={e=>{e.preventDefault();void submit();}}>
        <h2 className="flex items-center gap-2 text-lg font-semibold"><ClipboardCheck size={20} aria-hidden/>Review decision</h2>
        <RequiredFieldsKey/>
        <FormField label="Lesson review decision"><select required className="input" value={decision} aria-invalid={invalid} aria-describedby={invalid?"review-decision-error":undefined} onInvalid={()=>setInvalid(true)} onChange={(event) => {setDecision(event.target.value);setInvalid(false);}}>
          <option value="">Choose a decision</option>
          {["approve", "approve_minor_edits", "request_changes", "reject", "escalate"].map((item) => <option key={item} value={item}>{decisionLabels[item]}</option>)}
        </select></FormField>
        {invalid && <p id="review-decision-error" role="alert" className="text-destructive">Choose a review decision before submitting.</p>}
        {groups.map(([name,areas])=><fieldset key={name} className="border-t py-3"><legend className="font-semibold pr-3">{name}</legend>
          <div className="grid gap-3 sm:grid-cols-2">{areas.map(area=><FormField key={area} label={area[0].toUpperCase()+area.slice(1).replaceAll("_"," ")}>
            <textarea aria-required={false} className="input min-h-16" value={comments[area] || ""} onChange={e=>setComments({...comments,[area]:e.target.value})}/>
          </FormField>)}</div></fieldset>)}
        <button type="submit" className="btn-base btn-primary" disabled={result.status==="saving"}>{result.status==="saving"?"Submitting...":"Submit review"}</button>
        <ReviewResult result={result}/>
        </form></>}
      </main>
    </>
  );
}
