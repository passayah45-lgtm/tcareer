"use client";
import Link from "next/link";
import {useState,useSyncExternalStore} from "react";
import {CalendarDays} from "lucide-react";
import {EquivalentPrice,useDisplayCurrency} from "./DisplayCurrency";
import {EnglishNav} from "./EnglishNav";
import {StartChat} from "./ChatActions";
import {useQuery} from "@tanstack/react-query";
import {isAxiosError} from "axios";
import {BadgeCheck, BookOpen, BriefcaseBusiness, ChartNoAxesColumnIncreasing, ChevronRight, Clock, Globe, GraduationCap, House, Languages, Target, UserRound} from "lucide-react";
import {Navbar} from "@/components/layout/Navbar";
import {teacher, type Teacher} from "@/lib/api/english.api";
import {Failure, money, queryPolicy} from "./Shell";
import {PublicSchedule} from "./PublicSchedule";
import {PublicRatings} from "./StudyReviews";
import market from "./Marketplace.module.css";
import s from "./TeacherDetail.module.css";

const directory = "/language-learning/teachers";
const defaultSection = () => "#about";
const currentSection = () => window.location.hash || defaultSection();
function watchSection(update:()=>void) {
  window.addEventListener("hashchange",update);
  return ()=>window.removeEventListener("hashchange",update);
}

function Profile({offer:t}:{offer:Teacher}) {
  const [booking,setBooking]=useState(false);
  const initials = t.display_name.trim().split(/\s+/).slice(0,2).map(word=>Array.from(word)[0]).join("").toLocaleUpperCase();
  const price = money(t.price,t.currency);
  const focus = t.teaching_focus.filter(Boolean);
  const experience = t.experience_years > 0;
  const qualifications = t.qualifications?.trim();
  const section=useSyncExternalStore(watchSection,currentSection,defaultSection);
  return <article aria-labelledby="teacher-name" className={s.profile}>
    <header className={s.hero}>
      <div aria-hidden="true" className={s.portrait}><Languages size={24}/><span>{initials}</span></div>
      <div className={s.identity}>
        <h1 id="teacher-name">{t.display_name} <BadgeCheck size={26} aria-hidden="true"/></h1>
        <p>Verified English Teacher</p>
        {t.rating&&<a href="#teacher-reviews">{t.rating.average} / 5 from {t.rating.count} verified {t.rating.count===1?"review":"reviews"}</a>}
        <ul className={s.facts}>
          {focus.length>0&&<li><BriefcaseBusiness/><span>{focus.join(" / ")}</span></li>}
          {t.levels.length>0&&<li><ChartNoAxesColumnIncreasing/><span>English levels: <strong>{t.levels.join(", ")}</strong></span></li>}
          {t.timezone&&<li><Globe/><span>Timezone: <strong>{t.timezone}</strong></span></li>}
        </ul>
      </div>
      <aside aria-label="Trial lesson" className={s.trial}>
        <h2>Trial lesson</h2><p className={s.price}>{price}{!price.includes(t.currency)&&<> {t.currency}</>}</p>
        <EquivalentPrice offer={t}/><p className={s.duration}><Clock size={19} aria-hidden="true"/>{t.trial_minutes} minutes</p>
        <div className={s.actions}>
          {Number(t.price)===0?<a className={s.book} href="#schedule" onClick={()=>setBooking(true)}><CalendarDays aria-hidden size={17}/>Book free trial</a>:
            <><button className={s.book} disabled aria-describedby="paid-notice">Book trial lesson</button><small id="paid-notice">Paid trial booking is not available yet.</small></>}
          <StartChat offer={t.id}/>
          <a className={s.checkTimes} href="#schedule" onClick={()=>setBooking(false)}>Check availability</a>
        </div>
      </aside>
    </header>
    <nav className={s.sections} aria-label="On this profile">
      <a href="#about" aria-current={section==="#about"?"location":undefined}>About</a>{focus.length>0&&<a href="#specializations" aria-current={section==="#specializations"?"location":undefined}>Teaching focus</a>}
      {(qualifications||experience)&&<a href="#background" aria-current={section==="#background"?"location":undefined}>Background</a>}
      <a href="#schedule" aria-current={section==="#schedule"?"location":undefined}>Schedule</a>
      <a href="#teacher-reviews">Reviews</a>
    </nav>
    <div className={s.body}>
      <div className={s.story}>
        <section id="about" tabIndex={-1}><h2><UserRound/>About me</h2>
          <p>{t.biography?.trim()||"This teacher has not added a public biography."}</p>
        </section>
        {focus.length>0&&<section id="specializations" tabIndex={-1}><h2><Target/>Teaching specializations</h2>
          <ul className={market.chips}>{focus.map(label=><li key={label}>{label}</li>)}</ul>
        </section>}
        {experience&&<section id={qualifications?"experience":"background"} tabIndex={-1}><h2><BookOpen/>Experience</h2>
          <p>{t.experience_years} {t.experience_years===1?"year":"years"} of teaching experience</p>
          <small>Reported by the teacher.</small>
        </section>}
      </div>
      {qualifications&&<section id="background" className={s.background} tabIndex={-1}>
        <h2><GraduationCap/>Qualifications</h2>
        <p>{qualifications}</p>
        <small>Teacher-reported qualifications. Approval to teach English does not verify individual qualifications.</small>
      </section>}
    </div>
    <PublicSchedule offer={t} booking={booking}/>
    <PublicRatings id={t.id} quality={t.quality} rating={t.rating}/>
  </article>;
}

export function TeacherDetail({id}:{id:string}) {
  const display=useDisplayCurrency();
  const q=useQuery({queryKey:["english-teacher",id,display.value],queryFn:()=>teacher(id,display.value),...queryPolicy});
  const name=q.isSuccess?q.data.display_name:"Teacher profile";
  const unavailable=isAxiosError(q.error)&&q.error.response?.status===404;
  return <><Navbar marketplace/><div className={market.shell}>
    <EnglishNav/><header><nav aria-label="Breadcrumb" className={s.crumb}>
      <Link href="/" aria-label="Home"><House size={17}/></Link><ChevronRight/>
      <Link href={directory} aria-label="Back to teachers">Teachers</Link><ChevronRight/><span aria-current="page">{name}</span>
    </nav>{display.control}</header>
    {q.isPending?<p role="status">Loading profile...</p>:q.isError?
      <section className={s.notice}><h1>Teacher profile unavailable</h1>{unavailable?
        <><Failure error={q.error}/><Link href={directory}>Browse English teachers</Link></>:
        <Failure error={q.error} retry={q.refetch}/>}</section>:<Profile offer={q.data}/>}
  </div></>;
}
