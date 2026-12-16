"use client";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle, FileText, HelpCircle, LockKeyhole, PlayCircle } from "lucide-react";
import { getCourse, getCourseProgress } from "@/lib/api/courses.api";
import { useAuthStore } from "@/stores/auth.store";
import type { Lesson } from "@/types/course.types";
import {useState} from "react";
import {VideoPlayer} from "./VideoPlayer";

type Outline = Pick<Lesson,"id"|"title"|"lesson_type"|"is_free_preview"|"position">;
export function CourseLessonRows({courseId, slug, lessons}:{courseId:string;slug:string;lessons:Outline[]}) {
  const {user,isAuthenticated} = useAuthStore();
  const [opened,setOpened]=useState("");
  const detail = useQuery({queryKey:["course-outline", user?.id, courseId],queryFn:()=>getCourse(slug),enabled:Boolean(isAuthenticated && user)});
  const mayRead = new Set(detail.data?.lessons.filter(l=>l.is_accessible).map(l=>l.id));
  const progress = useQuery({queryKey:["course-progress",user?.id,courseId],queryFn:()=>getCourseProgress(courseId),
    enabled:Boolean(user && isAuthenticated && detail.data?.is_enrolled)});
  const completed = new Set(progress.data?.lessons.filter(l=>l.is_completed).map(l=>l.lesson_id));
  return <ul className="divide-y">{lessons.map(lesson=>{
    const accessible = lesson.is_free_preview || mayRead.has(lesson.id);
    const Icon = lesson.lesson_type==="video" ? PlayCircle : lesson.lesson_type==="quiz" ? HelpCircle : FileText;
    const content = <><Icon size={18} aria-hidden className="shrink-0 text-primary"/><span className="grow">{lesson.title}</span>
      {completed.has(lesson.id)?<span className="flex items-center gap-1 text-xs"><CheckCircle size={15}/>Completed</span>:lesson.is_free_preview?<span className="text-xs">Free preview</span>:!accessible?<LockKeyhole size={16} aria-label="Enrollment required"/>:null}</>;
    if(user?.role==="internal" && lesson.is_free_preview){
      const item=detail.data?.lessons.find(l=>l.id===lesson.id && l.is_accessible && l.is_free_preview);
      return <li key={lesson.id}><button type="button" className="flex items-center gap-3 px-4 py-3 w-full text-left hover:bg-muted"
        aria-expanded={opened===lesson.id} onClick={()=>setOpened(opened===lesson.id?"":lesson.id)}>{content}</button>
        {opened===lesson.id && <div className="px-4 pb-4 whitespace-pre-wrap">
          {!item ? <p role="status">{detail.isLoading?"Loading preview...":"Preview unavailable."}</p> :
            <>{item.public_preview_text || (!item.video && "No written preview is available.")}
              {item.video?.transcoding_status==="complete" && item.video.hls_url && <VideoPlayer readOnly courseId={courseId} lessonId={item.id} hlsUrl={item.video.hls_url} title={item.title}/>}</>}
        </div>}</li>;
    }
    return <li key={lesson.id}>{accessible?<Link className="flex items-center gap-3 px-4 py-3 hover:bg-muted focus-visible:ring-2" href={`/learn/${slug}/${lesson.id}`}>{content}</Link>:
      <div className="flex items-center gap-3 px-4 py-3 text-muted-foreground">{content}</div>}</li>;
  })}</ul>;
}
