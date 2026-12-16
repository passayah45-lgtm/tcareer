import {CalendarDays,Clock3} from "lucide-react";
import Link from "next/link";
import type {Detail,Lesson} from "@/lib/api/lessons";
import s from "./Preparation.module.css";

export const lessonPath=(teacher:boolean,id:string)=>(teacher?"/instructor/language-teaching/lessons/":"/language-learning/lessons/")+id;
export const accessLabel={open:"Classroom open",upcoming:"Classroom not yet open",ended:"Lesson ended",unavailable:"Classroom unavailable",wrap_up:"Scheduled lesson ended · Wrap-up in progress"};
export function EntryNotice({b,teacher}:{b:Detail;teacher:boolean}){
  if(b.entry_state==="open")return null;
  return <div><p>{b.entry_state==="ended"?"This lesson has ended. New classroom entry is closed.":b.entry_state==="upcoming"?"This classroom is not open yet.":"Classroom entry is unavailable for this lesson."}</p>
    {b.next_lesson&&<Link className="text-primary underline" href={lessonPath(teacher,b.next_lesson)}>View next confirmed lesson</Link>}</div>;
}
export function LessonIdentity({b}:{b:Lesson}){
  const fmt=new Intl.DateTimeFormat("en",{timeZone:b.timezone,dateStyle:"medium",timeStyle:"short"});
  return <div className={s.identity}>{b.local_review&&<p><strong>Local QA lesson</strong></p>}<p><strong>Teacher:</strong> {b.teacher_name||"Name unavailable"} <span> / </span><strong>Learner:</strong> {b.learner_name||"Name unavailable"}</p>
    <p><CalendarDays size={16}/><time dateTime={new Date(b.start).toISOString()}>{fmt.formatRange(new Date(b.start),new Date(b.end))}</time> · {b.timezone}</p>
    <p><Clock3 size={16}/>{b.minutes} min · {b.status.replaceAll("_"," ")} · {accessLabel[b.entry_state]}</p></div>;
}
