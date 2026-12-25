"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";


import { useEffect, useState, type FormEvent } from "react";
import { friendlyError } from "@/lib/api/friendly-error";
import Link from "next/link";
import { ArrowLeft, ArrowRight, BookOpen, CalendarDays, GraduationCap, Save, SlidersHorizontal, Target, UserRoundSearch } from "lucide-react";
import { useRouter } from "next/navigation";
import { Navbar } from "@/components/layout/Navbar";
import { useAuthStore } from "@/stores/auth.store";
import { loadLanguage, saveLanguage, type LanguageProfile, type LanguageDashboard } from "@/lib/api/language.api";
import styles from "./Journey.module.css";
import { StudyTimezone } from "./StudyTimezone";
import { EnglishNav } from "@/components/english/EnglishNav";

const initial: LanguageProfile = { current_level: null, target_level: "", goal: "", skills: [], preferences: [], schedule: "", timezone: "" };
const label = (value: string) => ({individual: "One-to-one", interviews: "Interview preparation", ielts: "IELTS preparation", toefl: "TOEFL preparation", ai_practice: "AI practice"}[value] ?? value.replaceAll("_", " ").replace(/^./, s => s.toUpperCase()));
export default function LanguageLearning() {
  const id = useAuthStore(state => state.user?.id);
  return <LearningForm key={id ?? "anonymous"}/>;
}

function LearningForm() {
  const {user, isLoading, isAuthenticated} = useAuthStore();
  const router = useRouter();
  const [data, setData] = useState<LanguageDashboard | null>(null);
  const [form, setForm] = useState(initial);
  const [attempt, retry] = useState(0);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState<ReturnType<typeof friendlyError> | null>(null);
  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated) { router.replace("/login?next=/language-learning"); return; }
    let current = true;
    loadLanguage().then(result => {
      if (current) { setData(result); setForm(result.profile ?? initial); }
    }).catch(error => { if (current) setFailure(friendlyError(error)); });
    return () => { current = false; };
  }, [user?.id, isAuthenticated, isLoading, router, attempt]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setMessage(""); setFailure(null);
    try {
      const saved = await saveLanguage(form);
      setData(saved);
      if (saved.profile) setForm(saved.profile);
      setMessage("Your learning preferences are saved.");
    }
    catch (error) { setFailure(friendlyError(error)); }
    finally { setBusy(false); }
  }

  return <><Navbar/><div className={styles.journey}>
    <EnglishNav/>
    <Link href="/dashboard" className={styles.back}><ArrowLeft aria-hidden size={16}/>Career dashboard</Link>
    <header className={styles.header}>
      <div className={styles.identity}><span className={styles.mark}><GraduationCap aria-hidden size={30}/></span>
        <h1>My English Learning Journey</h1>
      </div>
      <div className={styles.shortcuts}>
        <Link href="/language-learning/dashboard" className={styles.back}>Learning dashboard</Link>
        <Link href="/language-learning/lessons" className={styles.back}>My Lessons</Link>
      </div>
      <Link href="/language-learning/teachers" className={styles.primary}><UserRoundSearch aria-hidden size={18}/>Find an English Teacher<ArrowRight aria-hidden size={16}/></Link>
    </header>
    {!data && !failure && <p role="status">Loading your learning profile...</p>}
    {!data && failure && <div className={styles.feedback}><p role="alert">{failure.message}</p>
      {failure.retryable && <button onClick={() => { setFailure(null); retry(n => n+1); }}>Retry</button>}</div>}
    {data && <form onSubmit={submit} onChange={() => setMessage("")} aria-label="English learning profile"><RequiredFieldsKey/>
      <fieldset disabled={busy} className={styles.form}><legend className="sr-only">Learning profile</legend>
        <fieldset className={styles.group}><legend><Target aria-hidden/>Goals and levels</legend>
          <div className={styles.levels}>
            {([["goal","Learning goal",data.options.goals],["current_level","Current English level",data.options.levels],["target_level","Target level (CEFR)",data.options.levels]] as const).map(([field,title,options]) =>
              <div key={field}><label htmlFor={"journey-"+field}><span>{title}<FieldMark required={field !== "current_level"}/></span></label>
                <select id={"journey-"+field} required={field !== "current_level"} value={form[field] ?? ""} aria-describedby={field==="current_level"?"level-source":undefined}
                  onChange={e => setForm({...form,[field]: e.target.value || null})}>
                  <option value="">{field === "current_level" ? "I don't know my level" : "Select an option"}</option>
                  {options.map(v => <option key={v} value={v}>{label(v)}</option>)}</select>
                {field==="current_level" && <small id="level-source">Self-reported, not an assessment result.</small>}
              </div>)}
          </div>
        </fieldset>
        <div className={styles.pair}>
          {(["skills","preferences"] as const).map(field => <fieldset key={field} className={styles.group}>
            <legend>{field==="skills"?<BookOpen aria-hidden/>:<SlidersHorizontal aria-hidden/>}{field==="skills"?"Skills to improve":"Learning preferences"}</legend>
            <div className={styles.choices}>{data.options[field].map(v => <label key={v}><input type="checkbox" checked={form[field].includes(v)}
              onChange={e => setForm({...form,[field]: e.target.checked ? [...form[field],v] : form[field].filter(x => x!==v)})}/>{label(v)}</label>)}</div>
          </fieldset>)}
        </div>
        <fieldset className={styles.group}><legend><CalendarDays aria-hidden/>Study routine</legend>
          <div className={styles.routine}>
            <label><span>Preferred study schedule<FieldMark required={true}/></span><input required maxLength={120} placeholder="Weekdays after 18:00" value={form.schedule} onChange={e => setForm({...form,schedule:e.target.value})}/></label>
            <StudyTimezone key={data.profile?.timezone ?? ""} saved={data.profile?.timezone ?? ""} value={form.timezone}
              invalid={failure?.field==="timezone"} onChange={timezone => {setForm({...form,timezone}); setMessage(""); if (failure?.field==="timezone") setFailure(null);}}/>
          </div>
        </fieldset>
        <div className={styles.actions}>
          <div>{failure && <p id="language-error" role="alert">{failure.field==="timezone" ? "Choose a valid city or region for your study timezone." : failure.message}</p>}
            <p role="status">{message}</p></div>
          <button className={styles.primary} type="submit"><Save aria-hidden size={17}/>{busy ? "Saving..." : "Save preferences"}</button>
        </div>
      </fieldset>
    </form>}
  </div></>;
}
