"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";


import {StudyPlanSummary} from "@/components/ai/StudyPlanSummary";
import {LearningAvailability, useLearningMode} from "@/components/ai/LearningAvailability";
import Link from "next/link";
import { CalendarDays, History, LoaderCircle } from "lucide-react";
import { useRef, useState } from "react";
import { FormField } from "@/components/shared/FormField";
import { useAuthStore } from "@/stores/auth.store";
import { generateStudyPlan } from "@/lib/api/ai.api";
import type { AIStudyPlan } from "@/types/ai.types";

export default function AILearningPlansPage() {
  const availability = useLearningMode("plans");
  // AccountScope remounts its children when the restored identity replaces the guest.
  const ready = useAuthStore(state => !state.isLoading);
  const [cadence, setCadence] = useState<"daily" | "weekly" | "monthly">("weekly");
  const [pace, setPace] = useState<"relaxed" | "balanced" | "intensive">("balanced");
  const [minutes, setMinutes] = useState("60");
  const [deadline, setDeadline] = useState("");
  const [plan, setPlan] = useState<AIStudyPlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const minutesInput = useRef<HTMLInputElement>(null);
  const dateInput = useRef<HTMLInputElement>(null);
  const [dateError, setDateError] = useState("");
  const [minutesError, setMinutesError] = useState("");

  async function createPlan() {
    if (busy) return;
    if (!minutes || !Number.isInteger(Number(minutes)) || Number(minutes) < 10 || Number(minutes) > 720) {
      setMinutesError("Enter a whole number from 10 to 720 minutes.");
      minutesInput.current?.focus();
      return;
    }
    if (dateInput.current?.validity.badInput) {
      setDateError("Enter a complete date, or clear the deadline.");
      dateInput.current.focus();
      return;
    }
    setBusy(true);
    setError("");
    try {
      setPlan(await generateStudyPlan({ cadence, pace, available_minutes_per_day: Number(minutes), deadline: deadline || undefined }));
    } catch {
      setError("We couldn’t generate your plan. Your settings are still here. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen bg-background px-4 py-8">
      <div className="mx-auto max-w-5xl space-y-6">
        <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-semibold">AI Study Plans</h1>
            <p className="text-sm text-muted-foreground">Choose your study routine and review lessons from your courses.</p>
          </div>
          <Link href="/ai/learning/history#plans" className="btn-base btn-secondary"><History size={16} aria-hidden="true" /> Plan history</Link>
        </header>

        {error && <div role="alert" className="rounded-lg border border-destructive/30 bg-card p-4 text-sm text-destructive">{error}</div>}

        <LearningAvailability mode={availability}/>
        {(availability === "available" || availability === "simulation") && <section className="grid gap-6 lg:grid-cols-[0.8fr_1fr]">
          <div className="card p-5">
            <h2 className="font-semibold">Plan settings</h2>
            <form className="mt-4" noValidate onSubmit={event => { event.preventDefault(); void createPlan(); }}><RequiredFieldsKey/>
              <fieldset className="min-w-0 space-y-4" disabled={!ready || busy} aria-label="Plan settings">
              <FormField label="Plan frequency"><select required className="input w-full" value={cadence} onChange={(event) => setCadence(event.target.value as typeof cadence)}>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select></FormField>
              <FormField label="Study pace"><select required className="input w-full" value={pace} onChange={(event) => setPace(event.target.value as typeof pace)}>
                <option value="relaxed">Relaxed</option>
                <option value="balanced">Balanced</option>
                <option value="intensive">Intensive</option>
              </select></FormField>
              <div>
                <label htmlFor="study-minutes" className="block text-sm font-medium"><span>Study time (minutes per day)<FieldMark required={true}/></span></label>
                <input id="study-minutes" ref={minutesInput} className="input w-full" type="number" required min={10} max={720} step={1} value={minutes} aria-invalid={Boolean(minutesError)} aria-describedby={minutesError ? "minutes-error" : "minutes-hint"} onChange={event => { setMinutes(event.target.value); setMinutesError(""); }} />
                {minutesError ? <p id="minutes-error" role="alert" className="text-sm text-destructive">{minutesError}</p> : <p id="minutes-hint" className="text-sm text-muted-foreground">Choose 10 to 720 minutes.</p>}
              </div>
              <div>
                <label htmlFor="plan-deadline" className="block text-sm font-medium"><span>Plan deadline<FieldMark required={false}/></span></label>
                <input aria-required={false} ref={dateInput} id="plan-deadline" className="input w-full" type="date" value={deadline} aria-invalid={Boolean(dateError)} aria-describedby={dateError ? "deadline-error" : undefined} onChange={event => {setDeadline(event.target.value);setDateError("");}} />
                {dateError && <p id="deadline-error" role="alert" className="text-sm text-destructive">{dateError}</p>}
              </div>
              <button type="submit" className="btn-base btn-primary dark:hover:text-white" disabled={!ready || busy}>
                {busy ? <LoaderCircle size={16} className="animate-spin" aria-hidden="true" /> : <CalendarDays size={16} aria-hidden="true" />}
                {busy ? "Generating plan..." : "Generate plan"}
              </button>
              </fieldset>
            </form>
          </div>
          <section className="card p-5">
            {!plan ? (
              <div role="status"><h2 className="font-semibold">{busy ? "Preparing your study plan" : "Your study plan"}</h2><p className="mt-2 text-sm text-muted-foreground">{busy ? "Generating milestones from your study settings." : "Choose your settings and generate a plan to see your milestones and recommended lessons."}</p></div>
            ) : (
              <StudyPlanSummary plan={plan} live/>
            )}
          </section>
        </section>}
      </div>
    </main>
  );
}
