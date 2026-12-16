"use client";
import {decisionLabels, ReviewResult, useReviewSubmission} from "@/components/shared/ReviewSubmission";
import {RequiredFieldsKey} from "@/components/shared/FieldMark";


import { FormField } from "@/components/shared/FormField";
import { useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { Navbar } from "@/components/layout/Navbar";
import { structuredQuestionReview } from "@/lib/api/assessments.api";
import {useQuery} from "@tanstack/react-query";
import api from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {friendlyError} from "@/lib/api/friendly-error";

export default function ReviewerQuestionPage() {
  const params = useParams<{ questionId: string }>();
  const search = useSearchParams();
  const courseId = search.get("course") || "";
  const [decision, setDecision] = useState("request_changes");
  const [notes, setNotes] = useState("");
  const [certificateEligible, setCertificateEligible] = useState(false);
  const result = useReviewSubmission();
  const user=useAuthStore(s=>s.user);
  const material=useQuery({queryKey:["question-for-review",user?.id,courseId,params.questionId],enabled:!!courseId,gcTime:0,retry:false,
    queryFn:async()=>(await api.get(`/assessments/${courseId}/questions/${params.questionId}/structured-review/`)).data.data as {prompt:string;options:string[]}});

  async function submit() {
    await result.run(() => structuredQuestionReview(courseId, params.questionId, {
      decision,
      notes,
      certificate_eligible: certificateEligible,
      section_comments: { validity: notes },
    }), "Question review submitted.");
  }

  return (
    <>
      <Navbar />
      <main className="max-w-3xl mx-auto px-4 py-8 space-y-5"><RequiredFieldsKey/>
        <div>
          <p className="text-sm font-semibold text-primary">Assessment review</p>
          <h1 className="text-2xl font-bold">Question review</h1>
          <p className="text-sm text-muted-foreground mt-1">Approve, request correction, reject, or mark certificate eligibility after approval.</p>
        </div>
        {material.data?<section className="space-y-2 border-y py-4"><h2 className="font-semibold">{material.data.prompt}</h2><ol className="list-decimal pl-6">{material.data.options.map((o,i)=><li key={i}>{o}</li>)}</ol></section>:
          <p role="status">{material.isError?friendlyError(material.error).message:"Loading assigned question..."}</p>}
        <FormField label="Question review decision"><select aria-required={true} className="input" value={decision} onChange={(event) => setDecision(event.target.value)} aria-label="Question decision">
          {["approve", "approve_minor_edits", "request_changes", "reject", "escalate"].map((item) => <option key={item} value={item}>{decisionLabels[item]}</option>)}
        </select></FormField>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={certificateEligible} onChange={(event) => setCertificateEligible(event.target.checked)} />
          Certificate eligible after approval
        </label>
        <FormField label="Review notes"><textarea aria-required={false} className="input min-h-32" value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Question validity, explanation, difficulty, mapping, and certificate notes" /></FormField>
        <button type="button" className="btn-base btn-primary" onClick={() => void submit()} disabled={!material.isSuccess || result.status==="saving" || result.status==="done"}>Submit question review</button>
        {!courseId && <p role="alert">Open this assignment from your review queue.</p>}
        <ReviewResult result={result}/>
      </main>
    </>
  );
}
