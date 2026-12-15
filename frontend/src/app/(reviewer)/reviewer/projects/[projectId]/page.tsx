"use client";
import {decisionLabels, ReviewResult, useReviewSubmission} from "@/components/shared/ReviewSubmission";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";


import { FormField } from "@/components/shared/FormField";
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { Navbar } from "@/components/layout/Navbar";
import { structuredProjectReview } from "@/lib/api/courses.api";

const projectAreas = ["brief", "dataset", "deliverables", "rubric", "passing_criteria", "submission_format", "example_solution", "required_resources", "certificate_requirement"];

export default function ReviewerProjectPage() {
  const search = useSearchParams();
  const courseId = search.get("course") || "";
  const [decision, setDecision] = useState("request_changes");
  const [sections, setSections] = useState<Record<string, string>>({});
  const result = useReviewSubmission();

  async function submit() {
    await result.run(() => structuredProjectReview(courseId, { decision, review_sections: sections }), "Project review submitted.");
  }

  return (
    <>
      <Navbar />
      <main className="max-w-4xl mx-auto px-4 py-8 space-y-6"><RequiredFieldsKey/>
        <div>
          <p className="text-sm font-semibold text-primary">Final project review</p>
          <h1 className="text-2xl font-bold">Project decision</h1>
        </div>
        <FormField label="Project review decision"><select aria-required={true} className="input" value={decision} onChange={(event) => setDecision(event.target.value)} aria-label="Project decision">
          {["approve", "approve_minor_edits", "request_changes", "reject", "escalate"].map((item) => <option key={item} value={item}>{decisionLabels[item]}</option>)}
        </select></FormField>
        <div className="grid gap-3">
          {projectAreas.map((area) => (
            <label key={area} className="grid gap-1 text-sm font-medium"><span>{area.replaceAll("_", " ")}<FieldMark required={false}/></span><textarea aria-required={false} className="input min-h-20" value={sections[area] || ""} onChange={(event) => setSections({ ...sections, [area]: event.target.value })} />
            </label>
          ))}
        </div>
        <button type="button" className="btn-base btn-primary" onClick={() => void submit()} disabled={!courseId || result.status==="saving" || result.status==="done"}>Submit project review</button>
        {!courseId && <p role="alert">Open this assignment from your review queue.</p>}
        <ReviewResult result={result}/>
      </main>
    </>
  );
}
