"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";


import { useState } from "react";
import type { RecruiterJob, RecruiterJobPayload } from "@/types/recruiter.types";

const JOB_TYPES = ["full_time", "part_time", "contract", "freelance", "internship", "remote"];
const EXPERIENCE_LEVELS = ["student", "entry", "mid", "senior", "lead"];

function splitList(value: string) {
  return value.split(",").map((item) => item.trim()).filter(Boolean);
}

export function JobForm({
  initialJob,
  submitting,
  onSubmit,
}: {
  initialJob?: RecruiterJob | null;
  submitting?: boolean;
  onSubmit: (payload: RecruiterJobPayload) => Promise<void>;
}) {
  const [form, setForm] = useState({
    title: initialJob?.title || "",
    company_name: initialJob?.company_name || "",
    description: initialJob?.description || "",
    requirements: initialJob?.requirements?.join(", ") || "",
    job_type: initialJob?.job_type || "full_time",
    experience_level: initialJob?.experience_level || "entry",
    location: initialJob?.location || "",
    apply_url: initialJob?.apply_url || "",
    salary_min: initialJob?.salary_min ? String(initialJob.salary_min) : "",
    salary_max: initialJob?.salary_max ? String(initialJob.salary_max) : "",
    required_skills: "",
    preferred_skills: "",
  });

  function setField(field: keyof typeof form, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    await onSubmit({
      title: form.title,
      company_name: form.company_name,
      description: form.description,
      requirements: splitList(form.requirements),
      job_type: form.job_type,
      experience_level: form.experience_level,
      location: form.location,
      apply_url: form.apply_url,
      salary_min: form.salary_min ? Number(form.salary_min) : null,
      salary_max: form.salary_max ? Number(form.salary_max) : null,
      required_skills: splitList(form.required_skills),
      preferred_skills: splitList(form.preferred_skills),
    });
  }

  return (
    <form onSubmit={submit} className="border border-border rounded-xl bg-card p-6 space-y-5"><RequiredFieldsKey/>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div>
          <label htmlFor="title" className="label"><span>Job title<FieldMark required={true}/></span></label>
          <input id="title" className="input" value={form.title} onChange={(event) => setField("title", event.target.value)} required />
        </div>
        <div>
          <label htmlFor="company_name" className="label"><span>Company name<FieldMark required={true}/></span></label>
          <input id="company_name" className="input" value={form.company_name} onChange={(event) => setField("company_name", event.target.value)} required />
        </div>
        <div>
          <label htmlFor="job_type" className="label"><span>Job type<FieldMark required={false}/></span></label>
          <select aria-required={false} id="job_type" className="input" value={form.job_type} onChange={(event) => setField("job_type", event.target.value)}>
            {JOB_TYPES.map((type) => <option key={type} value={type}>{type.replaceAll("_", " ")}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="experience_level" className="label"><span>Experience level<FieldMark required={false}/></span></label>
          <select aria-required={false} id="experience_level" className="input" value={form.experience_level} onChange={(event) => setField("experience_level", event.target.value)}>
            {EXPERIENCE_LEVELS.map((level) => <option key={level} value={level}>{level.replaceAll("_", " ")}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="location" className="label"><span>Location<FieldMark required={false}/></span></label>
          <input aria-required={false} id="location" className="input" value={form.location} onChange={(event) => setField("location", event.target.value)} />
        </div>
        <div>
          <label htmlFor="apply_url" className="label"><span>Apply URL<FieldMark required={false}/></span></label>
          <input aria-required={false} id="apply_url" className="input" value={form.apply_url} onChange={(event) => setField("apply_url", event.target.value)} placeholder="https://..." />
        </div>
        <div>
          <label htmlFor="salary_min" className="label"><span>Minimum annual salary ({initialJob ? initialJob.salary_currency || "listing currency" : "GNF"}, optional)<FieldMark required={false}/></span></label>
          <input aria-required={false} id="salary_min" className="input" type="number" value={form.salary_min} onChange={(event) => setField("salary_min", event.target.value)} />
        </div>
        <div>
          <label htmlFor="salary_max" className="label"><span>Maximum annual salary ({initialJob ? initialJob.salary_currency || "listing currency" : "GNF"}, optional)<FieldMark required={false}/></span></label>
          <input aria-required={false} id="salary_max" className="input" type="number" value={form.salary_max} onChange={(event) => setField("salary_max", event.target.value)} />
        </div>
      </div>

      <div>
        <label htmlFor="description" className="label"><span>Description<FieldMark required={true}/></span></label>
        <textarea id="description" className="input min-h-32 py-3" value={form.description} onChange={(event) => setField("description", event.target.value)} required />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div>
          <label htmlFor="requirements" className="label"><span>Requirements<FieldMark required={false}/></span></label>
          <input aria-required={false} id="requirements" className="input" value={form.requirements} onChange={(event) => setField("requirements", event.target.value)} placeholder="Python, APIs" />
        </div>
        <div>
          <label htmlFor="required_skills" className="label"><span>Required skills<FieldMark required={false}/></span></label>
          <input aria-required={false} id="required_skills" className="input" value={form.required_skills} onChange={(event) => setField("required_skills", event.target.value)} placeholder="Django, SQL" />
        </div>
        <div>
          <label htmlFor="preferred_skills" className="label"><span>Preferred skills<FieldMark required={false}/></span></label>
          <input aria-required={false} id="preferred_skills" className="input" value={form.preferred_skills} onChange={(event) => setField("preferred_skills", event.target.value)} placeholder="Docker, AWS" />
        </div>
      </div>

      <div className="flex justify-end">
        <button disabled={submitting} className="btn-base btn-primary" type="submit">
          {submitting ? "Saving..." : "Save job"}
        </button>
      </div>
    </form>
  );
}
