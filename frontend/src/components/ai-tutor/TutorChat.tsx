"use client";
import {RequiredFieldsKey} from "@/components/shared/FieldMark";


import { FormField } from "@/components/shared/FormField";
import { useState, useRef, useEffect } from "react";
import { askLearningTutor } from "@/lib/api/ai.api";
import type { LearningSource } from "@/types/ai.types";
import {LearningAvailability, LearningSources, useLearningMode} from "@/components/ai/LearningAvailability";

interface Message {
  role: "user" | "assistant";
  content: string;
  streaming?: boolean;
  citations?: LearningSource[];
  simulated?: boolean;
}

interface TutorChatProps {
  courseId: string;
  lessonId: string;
}

export function TutorChat({ courseId, lessonId }: TutorChatProps) {
  const mode = useLearningMode("tutor");
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const questionRef = useRef<HTMLInputElement>(null);
  useEffect(() => { questionRef.current?.focus(); }, []);
  const bottomRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  async function sendMessage() {
    const question = input.trim();
    if (!question || loading) return;

    setInput("");
    setLoading(true);

    setMessages((prev) => [
      ...prev,
      { role: "user", content: question },
      { role: "assistant", content: "", streaming: true },
    ]);
    scrollToBottom();

    try {
      const response = await askLearningTutor({ course_id: courseId, lesson_id: lessonId, question, mode: "question" });
      setMessages((prev) => {
        const updated = [...prev];
        const last = updated[updated.length - 1];
        return [...updated.slice(0, -1), { ...last, content: response.answer, simulated: response.simulated, streaming: false, citations: response.context?.retrieval?.citations ?? [] }];
      });
      scrollToBottom();
    } catch {
      setInput(draft => draft || question);
      const message = "The tutor is unavailable right now. Your lesson is still available.";
      setMessages((prev) => {
        const updated = [...prev];
        const last = updated[updated.length - 1];
        return [
          ...updated.slice(0, -1),
          { ...last, content: message, streaming: false },
        ];
      });
    } finally {
      setLoading(false);
    }
  }

  async function clearHistory() {
    setMessages([]);
  }

  if (mode !== "available" && mode !== "simulation") return <LearningAvailability mode={mode}/>;
  return (
    <div className="border rounded-xl flex flex-col h-80 mt-4"><RequiredFieldsKey/>
      <div className="px-4 py-2 border-b bg-muted/30 rounded-t-xl flex items-center justify-between">
        <p className="text-xs font-medium text-muted-foreground">
          {mode === "simulation" ? "Lesson tutor · Development preview (simulated)" : "Lesson tutor"}
        </p>
        {messages.length > 0 && (
          <button
            disabled={loading}
            onClick={clearHistory}
            className="text-xs text-muted-foreground hover:text-foreground transition-colors"
          >
            Clear chat
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {messages.length === 0 ? (
          <p className="text-sm text-muted-foreground text-center mt-4">
            Ask a question about this lesson.
          </p>
        ) : (
          messages.map((msg, i) => (
            <div key={i} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
              <div className={`max-w-xs rounded-xl px-3 py-2 text-sm ${
                msg.role === "user"
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted"
              }`}>
                {msg.simulated && <p className="text-xs font-medium">Simulated response</p>}
                <span className="whitespace-pre-wrap">{msg.content}</span>
                {msg.streaming && (
                  <span role="status">Preparing your answer...</span>
                )}
                <LearningSources sources={msg.citations}/>
              </div>
            </div>
          ))
        )}
        <div ref={bottomRef} />
      </div>

      <div className="border-t p-3 flex gap-2 items-center">
        <FormField label="Question about this lesson" className="flex-1"><input aria-required={true} ref={questionRef}
          className="w-full min-w-0 text-sm border rounded-lg px-3 py-2 bg-background focus:outline-none focus:ring-2 focus:ring-primary/30"
          placeholder="Ask about this lesson..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.nativeEvent.isComposing && !e.shiftKey) { e.preventDefault(); void sendMessage(); } }}

        /></FormField>
        <button
          onClick={sendMessage}
          disabled={loading || !input.trim()}
          className="text-sm px-4 py-2 bg-primary text-primary-foreground rounded-lg disabled:opacity-50 hover:bg-primary/90 transition-colors"
        >
          {loading ? "..." : "Send"}
        </button>
      </div>
    </div>
  );
}
