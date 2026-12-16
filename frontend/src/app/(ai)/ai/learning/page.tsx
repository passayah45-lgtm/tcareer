"use client";
import {RequiredFieldsKey} from "@/components/shared/FieldMark";


import { useAuthStore } from "@/stores/auth.store";
import { FormField } from "@/components/shared/FormField";
import {LearningAvailability, LearningSources, useLearningMode} from "@/components/ai/LearningAvailability";
import { BookOpenCheck, MessagesSquare, ListChecks } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { getLearningContext, type LearningContext, askLearningTutor, generateLearningQuiz, generateLessonIntelligence, generateQuizFeedback, getLearningAnalytics } from "@/lib/api/ai.api";
import type { AIGeneratedQuiz, AILearningAnalytics, AILearningTutorSession, AILessonIntelligence, AIQuizFeedback } from "@/types/ai.types";

type Result = AILearningTutorSession | AILessonIntelligence | AIGeneratedQuiz | AIQuizFeedback | null;

export default function AILearningPage() {
  const availability = useLearningMode("tutor");
  const identity = useAuthStore(state => state.user?.id);
  const [analytics, setAnalytics] = useState<AILearningAnalytics | null>(null);
  const [courses,setCourses] = useState<LearningContext[]>([]);
  const [courseId, setCourseId] = useState("");
  const [lessonId, setLessonId] = useState("");
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState("question");
  const [result, setResult] = useState<Result>(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!identity) return;
    const timer = window.setTimeout(() => {
      const params = new URLSearchParams(window.location.search);
      getLearningContext().then(rows => {
        setCourses(rows);
        const chosen = rows.find(c => c.id === params.get("course")) ?? rows[0];
        setCourseId(chosen?.id ?? "");
        setLessonId(chosen?.lessons.find(l => l.id === params.get("lesson"))?.id ?? "");
      }).catch(() => setError("We couldn't load your courses. Please reload and try again."));
      getLearningAnalytics().then(setAnalytics).catch(() => setError("Unable to load AI learning analytics."));
    }, 0);
    return () => window.clearTimeout(timer);
  }, [identity]);

  async function run(action: "tutor" | "lesson" | "quiz" | "feedback") {
    if (!courseId.trim()) {
      setError("Choose one of your courses first.");
      return;
    }
    if (action === "tutor" && mode === "question" && !question.trim()) { setError("Enter a question about your course or lesson."); return; }
    setBusy(action);
    setError("");
    try {
      if (action === "tutor") {
        setResult(await askLearningTutor({ course_id: courseId.trim(), lesson_id: lessonId.trim() || undefined, question, mode }));
      } else if (action === "lesson") {
        if (!lessonId.trim()) throw new Error("Lesson ID required.");
        setResult(await generateLessonIntelligence({ course_id: courseId.trim(), lesson_id: lessonId.trim() }));
      } else if (action === "quiz") {
        setResult(await generateLearningQuiz({ course_id: courseId.trim(), lesson_id: lessonId.trim() || undefined, difficulty: "intermediate", number_of_questions: 5 }));
      } else {
        setResult(await generateQuizFeedback({ course_id: courseId.trim() }));
      }
      setAnalytics(await getLearningAnalytics());
    } catch {
      setError("This learning tool is unavailable right now. You can continue your lesson.");
    } finally {
      setBusy("");
    }
  }

  return (
    <main className="min-h-screen bg-background px-4 py-8">
      <div className="mx-auto max-w-6xl space-y-6">
        <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-semibold">AI Learning Tutor</h1>
            <p className="text-sm text-muted-foreground">Course tutoring, lesson summaries, generated quizzes, quiz feedback, and personalized study support.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link href="/ai/learning/plans" className="btn-base btn-primary">Study plans</Link>
            <Link href="/ai/learning/history" className="btn-base btn-secondary">History</Link>
          </div>
        </header>

        {error && <div className="rounded-lg border border-destructive/30 bg-card p-4 text-sm text-destructive">{error}</div>}

        <section aria-label="Your learning activity" className="grid gap-3 sm:grid-cols-3">
          {[
            {label:"Tutor sessions",value:analytics?.tutor_sessions,href:"/ai/learning/history#sessions",Icon:MessagesSquare},
            {label:"Lessons completed",value:analytics?.lessons_completed,href:"/ai/learning/records?kind=lessons",Icon:BookOpenCheck},
            {label:"Quiz average",value:analytics ? analytics.quiz_average === null ? "No results yet" : Math.round(analytics.quiz_average)+"%" : null,href:"/ai/learning/records?kind=quizzes",Icon:ListChecks},
          ].map(({label,value,href,Icon})=><Link key={label} href={href} className="stat-card hover:border-primary"><Icon aria-hidden size={20}/><span className="stat-value">{value ?? "—"}</span><span className="stat-label">{label}</span></Link>)}
        </section>

        <LearningAvailability mode={availability}/>
        {(availability === "available" || availability === "simulation") && <section className="grid gap-6 lg:grid-cols-[0.8fr_1fr]"><RequiredFieldsKey/>
          <div className="card p-5">
            <h2 className="font-semibold">Learning context</h2>
            <div className="mt-4 space-y-3">
              <FormField label="Course"><select aria-required={true} className="input w-full" value={courseId} onChange={e=>{setCourseId(e.target.value);setLessonId("");setResult(null);}}><option value="">Choose a course</option>{courses.map(c=><option value={c.id} key={c.id}>{c.title}</option>)}</select></FormField>
              <FormField label="Lesson"><select aria-required={false} className="input w-full" value={lessonId} onChange={e=>{setLessonId(e.target.value);setResult(null);}}><option value="">Whole course</option>{courses.find(c=>c.id===courseId)?.lessons.map(l=><option key={l.id} value={l.id}>{l.title}</option>)}</select></FormField>
              <FormField label="Tutoring mode"><select aria-required={false} className="input w-full" value={mode} onChange={(event) => setMode(event.target.value)}>
                <option value="question">Answer question</option>
                <option value="explain">Explain concept</option>
                <option value="summarize">Summarize lesson</option>
                <option value="examples">Generate examples</option>
                <option value="simplify">Simplify topic</option>
                <option value="practice">Practice exercises</option>
                <option value="reading">Additional reading</option>
                <option value="connect">Connect lessons</option>
              </select></FormField>
              <FormField label={mode === "question" ? "Your question" : "Additional question"}><textarea aria-required={mode === "question"} className="input min-h-24 w-full" value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask the tutor..." /></FormField>
              <div className="flex flex-wrap gap-2">
                <button className="btn-base btn-primary" disabled={busy !== ""} onClick={() => void run("tutor")}>{busy === "tutor" ? "Asking..." : "Ask tutor"}</button>
                <button className="btn-base btn-secondary" disabled={busy !== "" || !lessonId.trim()} onClick={() => void run("lesson")}>Lesson summary</button>
                {courses.find(c=>c.id===courseId)?.can_author && <button className="btn-base btn-secondary" disabled={busy !== ""} onClick={() => void run("quiz")}>Generate quiz</button>}
                <button className="btn-base btn-secondary" disabled={busy !== ""} onClick={() => void run("feedback")}>Quiz feedback</button>
              </div>
            </div>
          </div>

          <section className="card p-5">
            {!result ? (
              <p className="text-sm text-muted-foreground">Run a tutor action to see AI learning output.</p>
            ) : (
              <>
                <h2 className="font-semibold">Learning response</h2>
                {result.simulated && <p className="text-sm text-muted-foreground">Practice preview · Simulated output, not assessed feedback.</p>}
                <p role="status" className="mt-4 whitespace-pre-wrap break-words">{"answer" in result ? result.answer : "summary" in result ? result.summary : "explanation" in result ? result.explanation : result.title}</p>
                {"questions" in result && <ol className="list-decimal space-y-2 pl-5">{result.questions.map((q,i)=><li key={i}>{String(q.question || "")}</li>)}</ol>}
                {"learning_objectives" in result && <ul className="list-disc pl-5">{result.learning_objectives.map((o,i)=><li key={i}>{o}</li>)}</ul>}
                {"next_actions" in result && <ul className="list-disc pl-5">{result.next_actions.map((o,i)=><li key={i}>{o}</li>)}</ul>}
                {"answer" in result && <LearningSources sources={result.context?.retrieval?.citations}/>}
              </>
            )}
          </section>
        </section>}
      </div>
    </main>
  );
}
