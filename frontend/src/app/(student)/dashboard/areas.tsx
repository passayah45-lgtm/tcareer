import Link from "next/link";
import type { ReactNode } from "react";
import {
  ArrowRight, Award, BookOpen, Bookmark, BriefcaseBusiness, CalendarClock, ChartNoAxesColumn,
  ChevronRight, ClipboardList, Clock3, Compass, FileText, FolderOpen, GraduationCap, Languages,
  LibraryBig, ListChecks, LockKeyhole, Map, MessageSquareText, PencilLine, Target, UserRound, Video,
  type LucideIcon,
} from "lucide-react";
import type { AgendaItem, CourseSummary, LearnerHome } from "@/types/learner-home";
import { trackRecommendedJobClick } from "@/lib/api/student-career.api";
import s from "./home.module.css";

type Props = { d: LearnerHome };
const lang = "/language-learning";
const learn = "/dashboard?view=learning";
const career = "/dashboard?view=career";
const modes = { disabled:"Off", unavailable:"Unavailable", simulation:"Simulation only", available:"Configured" };

export function date(at:string, timeZone:string, options:Intl.DateTimeFormatOptions = {month:"short", day:"numeric"}) {
  return new Date(at).toLocaleString("en-US", { timeZone, ...options });
}
function Title({children, href, action}: {children: ReactNode; href?:string; action?:string}) {
  return <div className={s.title}><h2>{children}</h2>
    {href && <Link href={href}>{action}<ArrowRight size={15}/></Link>}</div>;
}
function Row({icon:Icon, href, title, note, score, tone, click}:{
  icon:LucideIcon; href:string; title:string; note?:ReactNode; score?:number; tone?:string; click?:()=>void;
}) {
  return <Link href={href} className={s.row} onClick={click} prefetch={false}>
    <span className={s.icon} data-tone={tone}><Icon size={19}/></span>
    <span className={s.body}><strong>{title}</strong>{note && <small>{note}</small>}
      {score !== undefined && <progress aria-label={title} max={100} value={score}/>}
    </span>
    {score !== undefined && <b>{score}%</b>}<ChevronRight size={16}/>
  </Link>;
}
function Metric({icon:Icon, href, value, label, tone}:{
  icon:LucideIcon; href:string; value:number; label:string; tone?:string;
}) {
  return <Link className={s.metric} href={href}>
    <span className={s.icon} data-tone={tone}><Icon size={21}/></span>
    <span><b>{value}</b><small>{label}</small></span>
  </Link>;
}
function courseLink(c:CourseSummary) {
  return c.next ? `/learn/${c.course__slug}/${c.next.id}` : "/courses/"+c.course__slug;
}
function Continue({d}:Props) {
  const c = d.courses.items.find(item => item.next) ?? d.courses.items[0];
  const review = c?.status === "completed";
  if (!c) return <Link className={s.focus} href="/courses">
    <span className={s.icon}><BookOpen/></span>
    <span className={s.body}><small>Get started</small><strong>Find your first course</strong>
    <span className={s.action}>Browse courses <ArrowRight size={16}/></span></span>
  </Link>;
  return <Link href={courseLink(c)} className={s.focus} prefetch={false}>
    <span className={s.ring} aria-hidden>
      <svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="44" />
        <circle cx="50" cy="50" r="44" pathLength="100" strokeDasharray={`${c.percentage} 100`} />
      </svg><b>{c.percentage}%</b>
    </span>
    <span className={s.body}>
      <small>{review ? "Completed" : "Continue learning"} · {c.completed_lessons} of {c.total_lessons} {c.total_lessons===1?"lesson":"lessons"}</small>
      <strong>{c.course__title}</strong>{c.next && <span>Next: {c.next.title}</span>}
      <span className={s.action}>{review ? "Review course" : c.next ? "Open lesson" : "View course"} <ArrowRight size={16}/></span>
    </span>
  </Link>;
}
function Responsibilities({d}:Props) {
  const { homework:h, feedback:f } = d.tasks;
  return <>
    <Row icon={ClipboardList} tone="gold" href={lang+"/progress?view=homework"} title="My Homework"
      note={`${h.new} new · ${h.in_progress} in progress · ${h.history} in history`}/>
    <Row icon={MessageSquareText} tone="green" href={lang+"/progress?view=feedback"} title="Lesson Feedback"
      note={`${f.new} new · ${f.previous} previous`}/>
  </>;
}

function ProgrammeStep({d}:Props) {
  const c=d.english?.curriculum;
  if(d.practice)return <Row icon={PencilLine} tone="green" title={d.practice.resource__title}
    note="Resume English practice" href={lang+"/practice/attempt/"+d.practice.id}/>;
  if(!c)return null;
  if(c.unavailable || c.blocked)return <Row icon={LibraryBig} href={lang+"/curriculum"}
    title="Review your English programme" note="A selected activity is unavailable."/>;
  if(!c.next)return <Row icon={ListChecks} href={lang+"/plan"} title={c.title} note="Programme activities completed"/>;
  return <Row icon={BookOpen} tone="green" title={c.next.title} note="Next in your English programme"
    href={c.next.href || lang+"/plan"}/>;
}

function EnglishEvidence({d}:Props) {
  const e=d.english;
  if(!e)return null;
  const c=e.curriculum;
  const placement=lang+"/placement"+(e.placement_id?"/"+e.placement_id:"");
  return <section>
    <Title href={lang+"/plan"} action="My plan">English progress</Title>
    <p>Week of {date(e.week_start+"T00:00:00Z","UTC",{dateStyle:"medium"})} · {e.timezone}</p>
    <div className={s.links}>
      <Link href={lang+"/plan"}>{e.active_days} active {e.active_days===1?"day":"days"}</Link>
      <Link href={lang+"/practice/history"}>First completions: {e.first_completions}</Link>
      <Link href={lang+"/vocabulary"}>Vocabulary reviews: {e.reviews}</Link>
    </div>
    {c&&!c.unavailable&&<Row icon={LibraryBig} href={lang+"/plan"} title={c.title}
      note={c.finished+" of "+c.total+" modules complete"+(c.newer?" · Updated edition available":"")}/>}
    <ProgrammeStep d={d}/>
    <Row icon={ListChecks} href={placement} title={e.placement_id?"Provisional placement: "+e.suggested:"Take English placement"}
      note={e.placement_id?"Assessed: "+e.measured.join(", ")+". Not assessed: "+e.unmeasured.join(", "):"Check grammar, vocabulary and reading"}/>
    <Row icon={Clock3} href={lang+"/progress"} title="Recorded classroom time"
      note={e.verified_seconds===null?"No verified connection intervals":Math.floor(e.verified_seconds/60)+" min "+e.verified_seconds%60+" sec · Verified learner connection"}/>
    <Row icon={ChartNoAxesColumn} href={lang+"/practice/history"} title={"Practice submissions: "+e.submitted}
      note={Object.entries(e.by_skill).map(([k,n])=>k.replaceAll("_"," ")+": "+n).join(" · ") || "Practice history"}/>
    <div className={s.links}>
      <Link href={lang+"/curriculum"}>Programmes</Link><Link href={lang+"/courses"}>English courses</Link>
      <Link href={lang+"/teachers"}>Find a teacher</Link>
    </div>
  </section>;
}
const kind = {homework:"Deadline", interview:"Interview", lesson:"Lesson"};
function Event({event:e, now}:{event:AgendaItem; now:string}) {
  const when = (at:string) => date(at,e.zone,{hour:"numeric",minute:"2-digit"});
  const endDay = e.end && date(e.end,e.zone)!==date(e.at,e.zone) ? date(e.end,e.zone)+" " : "";
  const late = e.kind==="homework" && Date.parse(e.at)<Date.parse(now);
  return <Link className={s.event} href={e.href} prefetch={false}>
    <span className={s.when}>{e.on_demand ? <Clock3/> : <>{date(e.at,e.zone,{month:"short"})}
      <b>{date(e.at,e.zone,{day:"numeric"})}</b></>}</span>
    <span className={s.body}>
      <small data-tone={late ? "late" : e.kind==="lesson" ? "green" : e.kind==="homework" ? "gold" : ""}>
        {late ? "Overdue" : e.live ? "In progress" : kind[e.kind]}{e.synthetic && " · Demo"}
      </small>
      <strong>{e.title}{e.subtitle && " · "+e.subtitle}</strong>
      <small>{e.on_demand ? "On demand" : when(e.at) + (e.end ? " to "+endDay+when(e.end) : "")} · {e.zone}</small>
    </span><ChevronRight size={16}/>
  </Link>;
}
function Schedule({d}:Props) {
  const {events, now} = d.schedule;
  return <section id="schedule" tabIndex={-1} className="scroll-mt-24">
    <Title>My schedule</Title>
    {events.length===0 && <p>No lessons, homework deadlines or interviews scheduled.</p>}
    {events.slice(0,4).map(e=><Event key={e.id} event={e} now={now}/>)}
    {events.length>4 && <details><summary>More dates ({events.length} shown in total)</summary>
      {events.slice(4).map(e=><Event key={e.id} event={e} now={now}/>)}</details>}
    <div className={s.links}><Link href={lang+"/lessons"}><Video size={16}/>My lessons</Link>
      <Link href="/applications"><CalendarClock size={16}/>Interviews</Link></div>
  </section>;
}
export function Today({d}:Props) {
  const {totals,events} = d.schedule;
  const priority = events.find(e=>e.live) ?? events.find(e=>!e.on_demand &&
    date(e.at,e.zone)===date(d.schedule.now,e.zone) && Date.parse(e.at)>=Date.parse(d.schedule.now)) ?? events[0];
  const draft = d.student_analytics.applications_by_status.draft;
  return <>
    <div className={s.metrics}>
      <Metric icon={BookOpen} href={learn} label="Active courses" value={d.courses.active}/>
      <Metric icon={Languages} tone="green" href="#schedule" label="Scheduled lessons" value={totals.lesson}/>
      <Metric icon={BriefcaseBusiness} tone="blue" href="/applications" label="Applications sent" value={d.applications_submitted}/>
      <Metric icon={CalendarClock} tone="gold" href="#schedule" label="Upcoming interviews" value={totals.interview}/>
    </div>
    <div className={s.grid}>
      <div>
        {priority && !priority.on_demand && (priority.live || Date.parse(priority.at)<=Date.parse(d.schedule.now)
          || date(priority.at,priority.zone)===date(d.schedule.now,priority.zone)) &&
          <div className={s.priority}>
            <Row icon={priority.live?Video:CalendarClock} href={priority.href}
              title={(priority.live?"In progress":priority.kind==="homework"?"Due":"Up next")+" · "+priority.title}
              note={date(priority.at,priority.zone,{dateStyle:"medium",timeStyle:"short"})+" · "+priority.zone}/>
          </div>}
        <Continue d={d}/>
        <section>
          <Title href={career} action="Career progress">Next actions</Title>
          <ProgrammeStep d={d}/>
          {d.languages.length || totals.homework || d.tasks.feedback.new || d.tasks.feedback.previous ?
            <Responsibilities d={d}/> : <Row href={lang} icon={Languages} title="Start learning a language" tone="green"/>}
          {!!draft && <Row href="/applications" icon={FileText} title="Finish your applications"
            note={draft+" saved "+(draft===1?"draft":"drafts")}/>}
          {!d.development.goal ? <Row icon={Target} href="/ai/career/goals" title="Set a career goal"/> :
            <Row icon={Target} href="/ai/career/goals" title={d.development.goal.title}
              note="Career goal" score={d.development.goal.progress_percentage}/>}
          {!d.resume_count && !d.has_original && <Row icon={PencilLine} href="/resumes/new" title="Create your resume"/>}
        </section>
      </div>
      <Schedule d={d}/>
    </div>
  </>;
}

function Courses({d:{courses:c}}:Props) {
  const total=c.active+c.completed;
  return <section>
    <Title href="/courses" action="Browse courses">My courses</Title>
    <p>{c.active} active · {c.completed} completed</p>
    {c.items.map(item=><Row icon={item.status==="completed"? Award:BookOpen} key={item.id}
      href={courseLink(item)} title={item.course__title} score={item.percentage}
      note={item.status==="completed" ? "Review course" : `${item.completed_lessons} of ${item.total_lessons} ${item.total_lessons===1?"lesson":"lessons"}`+(item.next ? " · Next: "+item.next.title:"")}/>)}
    {!total && <Row icon={LibraryBig} href="/courses" title="Find your first course"/>}
    {(c.page>1 || total>6) && <div className={s.links}>
      {c.page>1 && <Link href={learn+"&course_page="+(c.page*6-6>=total?1:c.page-1)}>Previous courses</Link>}
      {c.page*6<total && <Link href={learn+"&course_page="+(c.page+1)}>More courses</Link>}
    </div>}
  </section>;
}
function Credits({d:{credits:c}}:Props) {
  if (!c || !(c.packages+c.agreements)) return null;
  const plans=lang+"/subscriptions", packs=lang+"/packages";
  return <section>
    <Title>Lesson credits</Title>
    <p>Local simulation · No billing</p>
    {c.items.map(({teacher,source,language,balance:b,valid_until,zone},i)=>
      <Row key={i} icon={CalendarClock} href={source==="cycle"?plans:packs} title={teacher+" · "+language.toUpperCase()}
        note={<>{source==="cycle"?"Subscription":"Package"} · {b.available} of {b.allocated} available
          <br/>{b.reserved} reserved · {b.consumed} used · {b.restricted} restricted
          <br/>Valid until {date(valid_until,zone,{dateStyle:"medium",timeStyle:"short"})} · {zone}</>}/>)}
    <div className={s.links}><Link href={plans}>Subscriptions ({c.active} active)</Link>
      <Link href={packs}>Packages ({c.packages})</Link></div>
  </section>;
}
function Skills({d}:Props) {
  const {priority_skills, courses} = d.development;
  return <section>
    <Title href="/portfolio/edit" action="Edit portfolio">Skills</Title>
    <p>{d.skills_total} listed in your portfolio</p>
    <div className={s.chips}>{d.skills_summary.map(skill=><span key={skill}>{skill}</span>)}</div>
    {priority_skills.length>0 && <p>Saved priorities: {priority_skills.join(", ")}</p>}
    <Row href="/ai/career/history" icon={ListChecks} title="Career assessments" note="Saved results and skill gaps"/>
    {courses.map(c=><Row key={c.id} icon={BookOpen} href={"/courses/"+c.slug} title={c.title} note="Related course"/>)}
    <Row href="/tracks" icon={Map} tone="green" title="Explore career tracks"/>
    {d.tracks.map(t=><Row key={t.track__slug} icon={Target} href={"/tracks/"+t.track__slug} title={t.track__title}/>)}
  </section>;
}
export function Learning({d}:Props) {
  return <div className={s.grid}>
    <div>
      <Courses d={d}/>
      <EnglishEvidence d={d}/>
      <section>
        <Title href={lang} action="Language learning">My languages</Title>
        {d.languages.map(l=><Row key={l.code} href={l.code==="en"?lang+"/dashboard":lang+"/languages/"+l.code}
          icon={Languages} tone="green" title={l.name}
          note={[l.current, l.target && "Target "+l.target,l.goal?.replaceAll("_"," ")].filter(Boolean).join(" · ")}/>)}
        {d.languages.length===0 && <Row icon={Languages} href={lang+"/languages"} title="Choose a language"/>}
        {d.languages.some(l=>l.code==="en") && <>
          <Row icon={PencilLine} href={lang+"/practice"+(d.english?.suggested?"?level="+d.english.suggested:"")}
            title="English practice" note={d.english?.priorities.length?"My priorities: "+d.english.priorities.join(", "):undefined}/>
          <div className={s.links}>
            <Link href={lang+"/plan"}>English plan</Link><Link href={lang+"/vocabulary"}>Vocabulary ({d.vocabulary_due} due)</Link>
            <Link href={lang+"/continue"}>Continue with a teacher</Link>
          </div>
        </>}
        <Row icon={CalendarClock} href={lang+"/lessons"} title="My lessons"/>
        <div className={s.links}><Link href={lang+"/languages"}>Language catalogue</Link>
          <Link href={lang+"/messages"}>Messages</Link></div>
        <Responsibilities d={d}/>
      </section>
      <Credits d={d}/>
    </div>
    <div>
      <Skills d={d}/>
      <section>
        <Title href="/certificates" action="View all">Certificates</Title>
        <p>Course certificates earned: {d.certificates_earned}</p>
        {d.awards.map((a,i)=><Row key={i} icon={Award} tone="gold" href="/certificates" title={a.course__title}
          note={date(a.issued_at,d.schedule.zone,{dateStyle:"medium"})}/>)}
        <Row href={lang+"/progress"} icon={ChartNoAxesColumn} title="Language progress and achievements"/>
      </section>
      <section>
        <Title>Study tools</Title>
        <Row href="/ai/learning/plans" icon={ClipboardList} title="General study plans"/>
        <Row href="/ai/learning" icon={GraduationCap} title="Learning tutor"
          note={modes[d.ai_usage_summary.tutor]+" · "+d.ai_usage_summary.ai_tutor_used+" recorded uses"}/>
      </section>
    </div>
  </div>;
}

function Profile({d}:Props) {
  const resume = d.resume_id ? "/resumes/"+d.resume_id : d.has_original ? "/resume/edit" : "/resumes/new";
  return <section>
    <Title>Professional profile</Title>
    <Row icon={UserRound} href="/career-profile" title="Career profile" score={d.profile_completion}
      note={d.career_goals.desired_role || "Career preferences"}/>
    <Row icon={FileText} href={resume} title={d.resume_title || "Create a resume"} score={d.resume_completion}
      note={d.resume_source==="original"?"Original resume":"Resume completeness"}/>
    <Row icon={FolderOpen} tone="gold" href="/portfolio" title="Portfolio" score={d.portfolio_completion}/>
    <Row icon={LockKeyhole} tone="green" href="/settings/privacy" title="Privacy settings"
      note={`Public profile: ${d.career_goals.public_profile?"On":"Off"} · Open to work: ${d.career_goals.open_to_work?"On":"Off"}`}/>
    <div className={s.links}><Link href="/resumes">Resumes ({d.resume_count})</Link>
      {d.has_original && <Link href="/resume/edit">Original resume</Link>}
      <Link href="/certificates">Certificates</Link></div>
  </section>;
}
function Activity({d}:Props) {
  const a = d.student_analytics;
  return <section>
    <Title>Recorded activity</Title>
    <dl className={s.stats}>
      <dt>Profile views</dt><dd>{a.profile_views}</dd>
      <dt>Recruiter views</dt><dd>{a.recruiter_views}</dd>
      <dt>Portfolio view events</dt><dd>{a.portfolio_views}</dd>
      <dt>Resume downloads</dt><dd>{a.resume_downloads}</dd>
      <dt>Job alert matches</dt><dd>{a.job_alert_matches}</dd>
      <dt>Recommendation clicks</dt><dd>{a.recommended_job_clicks}</dd>
    </dl>
    <details><summary>Recent recruiter activity</summary>
      {!d.recent_recruiter_activity.length && <p>No activity recorded.</p>}
      {d.recent_recruiter_activity.map(a=><p key={a.id}>
        {a.name==="candidate_unlocked"?"Profile unlocked":"Profile viewed"} · {date(a.occurred_at,d.schedule.zone,{dateStyle:"medium"})}
      </p>)}
    </details>
    <details><summary>AI review availability</summary>
      <p>Resume: {modes[d.ai_usage_summary.resume]} · Portfolio: {modes[d.ai_usage_summary.portfolio]}</p>
    </details>
  </section>;
}
export function Career({d}:Props) {
  const {goal,roadmap}=d.development;
  const stages=Object.entries(d.student_analytics.applications_by_status);
  return <div className={s.grid}>
    <div>
      <section>
        <Title href="/ai/career/history" action="Recommendations">Career roadmap</Title>
        <Row icon={Target} href="/ai/career/goals" title={goal?.title || "Set a career goal"}
          score={goal?.progress_percentage} note="Career goals"/>
        <Row icon={Map} tone="green" href="/ai/career/roadmap" title={roadmap?.title || "My roadmap"}
          score={roadmap?.progress_percentage} note={roadmap?.next_step?"Next: "+roadmap.next_step:roadmap?"Saved roadmap":"Explore your plan"}/>
        {d.english?.pathways.map(path=><Row key={path.id} icon={BriefcaseBusiness} href={lang+"/career-english/"+path.id}
          title={path.title} note={path.goal_match?"Matches your English learning goal":"Interview preparation"}/>)}
        {d.english&&<Row icon={Languages} href={lang+"/practice?category=speaking"+(d.english.suggested?"&level="+d.english.suggested:"")}
          title="Practise professional communication" note="Speaking rehearsal and self-review"/>}
        <div className={s.links}><Link href={learn}>Skills and learning</Link>
          <Link href={lang+"/career-english"}>Career English</Link></div>
      </section>
      <section>
        <Title href="/applications" action="Manage">Applications</Title>
        <div className={s.chips}>{stages.map(([key,count])=><span key={key}>{key.replaceAll("_"," ")} · {count}</span>)}</div>
        <Row icon={CalendarClock} tone="gold" href="/dashboard#schedule" title="Upcoming interviews" note={d.schedule.totals.interview+" scheduled"}/>
        {d.applications.map(a=><Row key={a.id} icon={BriefcaseBusiness} href={"/applications?application="+a.id}
          title={a.job_title} note={a.company_name+" · "+a.stage_display}/>)}
        {!stages.length && <p>No current applications.</p>}
      </section>
      <section>
        <Title href="/jobs" action="Find jobs">Recommended jobs</Title>
        {d.recommended_jobs.map(job=><Row key={job.id} icon={Compass} tone="green" href={"/jobs/"+job.id}
          title={job.title} note={[job.company_name,...(job.applied?["In application history"]:job.recommendation_reasons)].join(" · ")}
          click={()=>void trackRecommendedJobClick(job.id).catch(()=>undefined)}/>)}
        {!d.recommended_jobs.length && <p>No matching jobs right now.</p>}
      </section>
    </div>
    <div>
      <Profile d={d}/>
      <section>
        <Title href="/saved-jobs" action="View all">Saved jobs ({d.student_analytics.saved_jobs})</Title>
        {d.saved_jobs.map(j=><Row key={j.id} icon={Bookmark} href={j.available?"/jobs/"+j.job_id:"/saved-jobs"}
          title={j.title} note={j.company_name+(j.available?"":" · Unavailable")}/>)}
        {!d.saved_jobs.length && <Row icon={Bookmark} href="/jobs" title="Browse jobs to save"/>}
      </section>
      <Activity d={d}/>
    </div>
  </div>;
}
