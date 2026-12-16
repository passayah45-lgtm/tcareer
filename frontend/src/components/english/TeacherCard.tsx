import {useProgramme} from "./Programme";
import Link from "next/link";
import {ArrowRight, BadgeCheck, ChartNoAxesColumnIncreasing, Clock, Globe, Languages, Tag} from "lucide-react";
import type {Teacher} from "@/lib/api/english.api";
import {EquivalentPrice} from "./DisplayCurrency";
import {money} from "./Shell";
import s from "./Marketplace.module.css";

export function TeacherCard({teacher}: {teacher: Teacher}) {
  const {root,name}=useProgramme();
  const href = root+"/teachers/" + encodeURIComponent(teacher.id);
  // Only use the published teaching name; account avatars are not public offer data.
  const initials = teacher.display_name.trim().split(/\s+/).slice(0, 2)
    .map(word => Array.from(word)[0]).join("").toLocaleUpperCase();
  const price=money(teacher.price,teacher.currency);
  return <article aria-label={teacher.display_name} className={s.card}>
    <div aria-hidden="true" className={s.avatar}><Languages size={22}/><span>{initials}</span></div>
    <div className={s.identity}>
      <h2>
        <Link className="rounded-sm hover:underline focus-visible:outline-2" href={href}>{teacher.display_name}</Link>
        <span title={"Verified "+name+" teacher"} className={s.verified}><BadgeCheck size={23} aria-hidden="true"/><span className="sr-only">Verified {name} teacher</span></span>
      </h2>
      {teacher.rating!==undefined&&<small><Link href={href+"#teacher-reviews"}>{teacher.rating?teacher.rating.average+" / 5 · "+teacher.rating.count+" verified "+(teacher.rating.count===1?"review":"reviews"):"No published reviews yet"}</Link></small>}
      {teacher.quality&&<small className="block">{teacher.quality.completed} verified completed {name} {teacher.quality.completed===1?"lesson":"lessons"}</small>}
    </div>
    <div className={s.overview}>
      <ul aria-label="Teaching specializations" className={s.chips}>
        {teacher.teaching_focus.map(focus=><li key={focus}>{focus}</li>)}
      </ul>
      <dl className={s.facts}>
        <div className="flex items-baseline gap-1"><dt><ChartNoAxesColumnIncreasing aria-hidden="true" size={15} className="mr-1 inline"/>Levels:</dt><dd>{teacher.levels.join(", ")}</dd></div>
        <div className="flex min-w-0 items-baseline gap-1"><dt><Globe aria-hidden="true" size={15} className="mr-1 inline"/>Timezone:</dt><dd className="min-w-0 break-all">{teacher.timezone}</dd></div>
      </dl>
      <p className="line-clamp-3 break-words text-sm leading-relaxed">{teacher.biography}</p>
    </div>
    <div className={s.terms}>
      <div className={s.pricePanel}>
        <div><Clock size={22} aria-hidden="true"/><div><p>Trial lesson</p><strong>{teacher.trial_minutes} minutes</strong></div></div>
        <div><Tag size={22} aria-hidden="true"/><strong>{price} {!price.includes(teacher.currency)&&<span>{teacher.currency}</span>}</strong></div>
      </div>
      <EquivalentPrice offer={teacher}/>
      <Link href={href} className={s.primary}>
        View profile<span className="sr-only"> for {teacher.display_name}</span><ArrowRight size={16} aria-hidden="true"/>
      </Link>
    </div>
  </article>;
}
