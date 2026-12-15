"use client";

import Link from "next/link";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/stores/auth.store";
import { enroll, getAcademicPreview, getCourseParticipation, getCourseProgress } from "@/lib/api/courses.api";

interface EnrollButtonProps {
  courseId: string;
  courseSlug: string;
  firstLessonId: string;
  lessonIds: string[];
  price: string;
}

export function EnrollButton(props: EnrollButtonProps) {
  const {user,isAuthenticated} = useAuthStore();
  const access = useQuery({queryKey: ["course-participation",user?.id,props.courseId],
    queryFn: () => getCourseParticipation(props.courseId), enabled: Boolean(isAuthenticated && user && user.role!=="internal"), staleTime: 0});
  const [opened,setOpened] = useState(false);
  const preview = useQuery({queryKey: ["academic-preview",user?.id,props.courseId],
    queryFn: () => getAcademicPreview(props.courseId), enabled: Boolean(access.data?.can_preview && opened), gcTime: 0});
  if(user?.role==="internal")return null;
  return <>
    {access.data?.can_preview && <div>
      <button type="button" className="btn-base btn-secondary" aria-expanded={opened} onClick={()=>setOpened(!opened)}>{opened ? "Close academic preview" : "Preview course"}</button>
      {opened && (preview.isError ? <p role="status">Academic preview is unavailable.</p> : !preview.data ? <p role="status">Loading preview...</p> :
        <section aria-label="Academic course preview"><h3>{preview.data.title}</h3><p>Academic preview only. No learner progress is recorded.</p>
        {preview.data.lessons.map((lesson,i)=><details key={i}><summary>{lesson.title}</summary><p className="whitespace-pre-wrap">{lesson.text || "This lesson has no reading text."}</p></details>)}</section>)}
    </div>}
    <LearnerAction {...props}/>
  </>;
}

function LearnerAction({
  courseId,
  courseSlug,
  firstLessonId,
  lessonIds,
  price,
}: EnrollButtonProps) {
  const router = useRouter();
  const { isAuthenticated, user, isLoading } = useAuthStore();
  const enrollment = useQuery({
    queryKey: ["course-participation", user?.id, courseId],
    queryFn: () => getCourseParticipation(courseId),
    enabled: Boolean(isAuthenticated && user),
    staleTime: 0,
  });
  const progress = useQuery({
    queryKey: ["course-progress", user?.id, courseId],
    queryFn: () => getCourseProgress(courseId),
    enabled: Boolean(isAuthenticated && user && ["active", "completed"].includes(enrollment.data?.enrollment ?? "")),
  });
  const done = new Set(progress.data?.lessons.filter(row => row.is_completed).map(row => row.lesson_id));
  const next = lessonIds.find(id => !done.has(id)) || firstLessonId;
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState("");
  const isPaid = Number(price) > 0;


  async function handleEnroll() {
    if (!isAuthenticated) {
      router.push(`/login?next=/courses/${courseSlug}`);
      return;
    }

    if (isPaid && !enrollment.data?.can_enroll) {
      router.push(`/subscribe?next=/courses/${courseSlug}`);
      return;
    }

    setLoading(true);
    setMessage("");
    try {
      await enroll(courseId);
      await enrollment.refetch();
      if (firstLessonId) {
        router.push(`/learn/${courseSlug}/${firstLessonId}`);
      } else {
        setMessage("You are enrolled. Lessons are being prepared for this course.");
      }
    } catch (err: unknown) {
      const e = err as {
        response?: {
          status?: number;
          data?: { errors?: { detail?: string }; detail?: string };
        };
      };
      if (e?.response?.status === 409) {
        await enrollment.refetch();
      } else if (e?.response?.status === 403) {
        setMessage("You do not have access to enroll in this course.");
      } else {
        setMessage("Could not enroll right now. Please try again.");
      }
    } finally {
      setLoading(false);
    }
  }

  if (isLoading || (isAuthenticated && enrollment.isPending)) {
    return <p role="status">Checking enrollment...</p>;
  }
  if (isAuthenticated && enrollment.isError) {
    return <div role="status">We could not check your enrollment. <button type="button" onClick={() => enrollment.refetch()}>Try again</button></div>;
  }
  if (!isAuthenticated) return null;
  if (enrollment.data?.enrollment === "completed") return <div className="space-y-2"><p role="status">Course completed</p>{firstLessonId && <Link className="btn-base btn-primary" href={`/learn/${courseSlug}/${firstLessonId}`}>Review course</Link>}</div>;
  if (enrollment.data?.enrollment === "expired" || enrollment.data?.enrollment === "refunded") {
    return <p role="status">Your enrollment is no longer active.</p>;
  }
  if (enrollment.data?.enrollment === "active") {
    if (progress.isPending) return <p role="status">Checking course progress...</p>;
    if (progress.isError) return <p role="status">Your progress could not be loaded. <button className="btn-base" onClick={()=>progress.refetch()}>Try again</button></p>;
    if (!firstLessonId) {
      return (
        <div className="space-y-2">
          <div className="w-full text-center bg-green-50 border border-green-200 text-green-800 px-4 py-2.5 rounded-lg text-sm font-medium">
            Enrolled
          </div>
          <p className="text-xs text-muted-foreground text-center">
            Lessons are being prepared for this course.
          </p>
        </div>
      );
    }

    return (
      <button
        onClick={() => router.push(`/learn/${courseSlug}/${next}`)}
        className="w-full text-center bg-primary text-primary-foreground px-4 py-2.5 rounded-lg font-medium hover:bg-primary/90 transition-colors"
      >
        {progress.data && progress.data.lessons.length === 0 ? "Start learning" : "Continue learning"}
      </button>
    );
  }

  if (!enrollment.data?.learner) return null;
  return (
    <div className="space-y-2">
      <button
        onClick={handleEnroll}
        disabled={loading}
        className="w-full bg-primary text-primary-foreground px-4 py-2.5 rounded-lg font-medium hover:bg-primary/90 transition-colors disabled:opacity-50"
      >
        {loading
          ? "Enrolling..."
          : isPaid ? (enrollment.data?.can_enroll ? "Enroll in course" : "Subscribe to enroll") : "Enroll for free"}
      </button>
      {message && (
        <p className="text-xs text-muted-foreground text-center">{message}</p>
      )}
    </div>
  );
}
