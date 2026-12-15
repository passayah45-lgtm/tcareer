"use client";

import Link from "next/link";
import {useEffect, useState} from "react";
import {getLearningAvailability, type LearningMode} from "@/lib/api/ai.api";
import {useAuthStore} from "@/stores/auth.store";
import type {LearningSource} from "@/types/ai.types";

export function useLearningMode(tool: "plans" | "tutor") {
  const owner = useAuthStore(s => s.user?.id);
  const [result, setResult] = useState<{owner: typeof owner; mode: LearningMode}>();
  useEffect(() => {
    let live = true;
    if (owner) getLearningAvailability().then(data => {
      if (live) setResult({owner, mode: data[tool]});
    }).catch(() => { if (live) setResult({owner, mode:"unavailable"}); });
    return () => { live = false; };
  }, [tool, owner]);
  return !owner ? "unavailable" : result?.owner === owner ? result.mode : "loading";
}

export function LearningAvailability({mode}:{mode:LearningMode | "loading"}) {
  if (mode === "available") return null;
  return <aside className="space-y-2 border-l-2 border-primary pl-4 py-2" aria-live="polite">
    <p>{mode === "loading" ? "Checking learning assistance..." : mode === "simulation"
      ? "Live AI assistance is unavailable. This development preview uses simulated responses."
      : "AI assistance is unavailable right now. Your lessons and saved history are still available."}</p>
    {mode !== "loading" && <div className="flex flex-wrap gap-3">
      <Link href="/language-learning/practice" className="btn-base btn-secondary">Independent practice</Link>
      <Link href="/ai/learning/history" className="btn-base btn-secondary">Learning history</Link>
    </div>}
  </aside>;
}

export function LearningSources({sources}:{sources?:LearningSource[]}) {
  if (!sources?.length) return null;
  return <section aria-label="Learning sources" className="mt-3 border-t pt-2 text-sm">
    <h3 className="font-medium">Sources</h3>
    <ul>{sources.map((s,i)=><li key={i}>{[s.course_title,s.lesson_title].filter(Boolean).join(" · ")}
      {s.passages.length > 1 && <span className="text-muted-foreground"> · Passages {s.passages.join(", ")}</span>}</li>)}</ul>
  </section>;
}
