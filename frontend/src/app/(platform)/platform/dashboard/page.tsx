"use client";
import Link from "next/link";
import {useSearchParams} from "next/navigation";
import {useState,type ReactNode} from "react";
import {ArrowRight,BookOpen,Building2,ChevronRight,Clock3,GraduationCap,Inbox,RefreshCw,Search,ShieldCheck,Users} from "lucide-react";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import api from "@/lib/api/client";
import {Failure,Pager,titleCase} from "@/components/english/Shell";
import {useData} from "@/components/english/StudyData";
import {FieldMark,RequiredFieldsKey} from "@/components/shared/FieldMark";
import {staffUrl,type Summary} from "@/components/staff/StaffTools";
import s from "../center.module.css";

const endpoint="/platform/management/dashboard/",base="/platform/dashboard",operations="/platform/operations";
const preview=process.env.NODE_ENV==="development";
const view=(key:string)=>base+"?view="+key;
const records=(group:string)=>view("records")+"&group="+group;
const stamp=(at:string)=>new Date(at).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});
const founderGroups:Record<string,string>={alert_failures:"Founder alert failures",students:"All learners",active:"Active accounts",unverified:"Awaiting email verification",today:"Registered today",week:"Registered this week",month:"Registered this month",english_learners:"English learners",english_teachers:"Published English instructors",trials:"English trial bookings",completed:"Completed English lessons",incidents:"Security signals"};
const groups:Record<string,string>={...founderGroups,users:"Registered users",learners:"Active learners",instructors:"Instructors",teachers:"Language teachers",recruiters:"Recruiters",organizations:"Organizations",courses:"Published courses",pending:"Pending organizations",enforced:"Platform suspensions",voluntary:"Voluntary pauses",unknown:"Unclassified suspensions",inactive:"Inactive accounts",protected:"Protected accounts"};
type Customers={learners:number;instructors:number;recruiters:number;organizations:number;today:number;week:number;month:number;english_learners:number;completed:number};
type Founder={customers?:Customers|null;alert_failures:number;students:number;active:number;unverified:number;today:number;week:number;month:number;english_learners:number;english_teachers:number;trials:number;completed:number;incidents:number;pending_accounts?:number;pending_instructors?:number;backup:string;snapshot:string|null;free:number|null;total:number|null;
 registration_alerts?:RegistrationAlerts|null;
 verified_instructors?:number;published_offers?:number|null;free_trials?:number;paid_trials?:number;upcoming?:number};
type Totals={founder?:Founder|null;registered:number;learners:number;instructors:number;teachers:number;recruiters:number;organizations:number;courses:number;joined:number;previous:number;submissions:number;prior:number;days:number;failed:number;exceptions:number;inactive:number;protected:number|null;pending:number;enforced:number;voluntary:number;unknown:number;events:{action:string;created_at:string;target_type:string}[];as_of:string};
function Row({label,value,detail,href,warn}:{label:string;value?:ReactNode;detail?:string;href?:string;warn?:boolean}){
 const content=<><div>{label}{detail&&<small>{detail}</small>}</div><strong className={warn&&!!value?s.warn:""}>{value}</strong>{href&&<ChevronRight size={15}/>}</>;
 return href?<Link className={s.row} href={href}>{content}</Link>:<div className={s.row}>{content}</div>;
}
function Staff({security}:{security:boolean}){
 const query=useData<Summary>("/staff/management/overview/");
 const d=query.data;
 if(query.isError)return <Failure error={query.error} retry={query.refetch}/>;
 if(!d)return <p role="status">Checking staff responsibilities...</p>;
 return <section className={s.block}><h2><Inbox size={18}/>{security?"Access safeguards":"Staff & approvals"}</h2>
 {security?<><Row label="Legacy appointments" detail="Active state, pending verification review where needed" href={staffUrl("access","&source=legacy")} value={d.legacy}/>
 <Row label="Time-limited delegations" detail="Executed with a future end date" href={staffUrl("requests","&queue=expiring")} value={d.delegations}/></>:<>
 <Row label="Your decisions" warn value={d.attention} href={staffUrl("requests","&queue=attention")}/>
 <Row label="Pending approvals" value={d.pending} href={staffUrl("requests")}/>
 <Row label="Internal staff" detail="People with current assignments" value={d.active} href={staffUrl("directory","&source=current")}/>
 <Row label="Departments" value={d.departments} href={staffUrl("departments")}/></>}
 <Row label="Expiring appointments" detail="Active with a future end date" value={d.expiring} href={staffUrl("expiring")}/>
 <Row label="Outstanding access reviews" value={d.reviews} href={staffUrl("requests","&queue=pending_reviews")}/>
 <small className={s.sub}>Staff snapshot · {stamp(d.as_of)}</small></section>;
}
const registrationRoles={student:"Students",instructor:"Instructors",recruiter:"Organisations"};
type Choice={role:keyof typeof registrationRoles;enabled:boolean;version:string};
type RegistrationAlerts={choices:Choice[];history:{accepted:number;failed:number;pending:number;cancelled:number;last_sent:string|null}};
function RegistrationMail({data,refresh}:{data:RegistrationAlerts;refresh:()=>Promise<unknown>}){
 const [saving,setSaving]=useState<Choice["role"]|null>(null);
 const [error,setError]=useState(false);
 const [status,setStatus]=useState("");
 async function toggle(choice:Choice){
  setSaving(choice.role);
  setError(false);
  setStatus("Saving...");
  try{
   await api.put("/platform/management/registration-alerts/",{role:choice.role,version:choice.version,enabled:!choice.enabled});
   await refresh();
   setStatus(registrationRoles[choice.role]+(choice.enabled?": emails paused.":": emails enabled."));
  }catch{
   setStatus("");
   setError(true);
   await refresh().catch(()=>undefined);
  }finally{setSaving(null);}
 }
 const h=data.history;
 return <section className={s.block}>
  <h2><Inbox size={17}/>Registration emails</h2>
  {data.choices.map(choice=><label key={choice.role} className={s.row}>
   <span>{registrationRoles[choice.role]}</span>
   <input className="ml-auto h-5 w-5 accent-blue-700" type="checkbox" checked={choice.enabled}
    disabled={saving!==null} onChange={()=>void toggle(choice)}/>
  </label>)}
  {error?<p role="alert" className={s.warn}>Change not confirmed. Check the latest settings before trying again.</p>
    :<p role="status">{status}</p>}
  <small className={s.sub}>Last 7 days</small>
  <Row label="Accepted by mail server" value={h.accepted} detail={h.last_sent?stamp(h.last_sent):undefined}/>
  <Row label="Pending" value={h.pending}/>
  <Row label="Failed" value={h.failed} warn/>
  <Row label="Cancelled" value={h.cancelled}/>
 </section>;
}
function FounderSummary({data:f,inactive,activity,refresh}:{data:Founder;inactive:number;activity:ReactNode;refresh:()=>Promise<unknown>}){
 const gib=(bytes:number)=>(bytes/1024**3).toLocaleString(undefined,{maximumFractionDigits:1});
 return <div className={s.columns}>
 {f.customers && <section className={s.block}><h2><Users size={17}/>Customer registrations</h2>
 <div className={s.window}>
 {(["today","week","month"] as const).map((k,i)=><div key={k}><span>{["Today","This week","This month"][i]}</span><strong>{f.customers?.[k]}</strong></div>)}
 </div>
 <small className={s.sub}>Excludes founder and test accounts · UTC</small>
 <Row label="Active learners" value={f.customers.learners}/>
 <Row label="Active instructors" value={f.customers.instructors}/>
 <Row label="Active recruiters" value={f.customers.recruiters}/>
 <Row label="Organisations" value={f.customers.organizations}/>
 <Row label="English learners" value={f.customers.english_learners}/>
 <Row label="Completed English trials" value={f.customers.completed}/>
 </section>}
 {f.registration_alerts&&<RegistrationMail data={f.registration_alerts} refresh={refresh}/>}
 <section className={s.block}><h2><Users size={17}/>Accounts &amp; registrations</h2>
 <div className={s.window}>
 {(["today","week","month"] as const).map((k,i)=><Link key={k} href={records(k)}><span>{["Today","This week","This month"][i]}</span><strong>{f[k]}</strong></Link>)}
 </div>
 <small className={s.sub}>Calendar periods in UTC · Week starts Monday</small>
 <Row label="Active accounts" value={f.active} href={records("active")}/>
 <Row label="Verified instructors" detail="Active, current verification" value={f.verified_instructors??"Unavailable"}/>
 <Row label="Inactive accounts" value={inactive} href={records("inactive")}/>
 <Row label={groups.unverified} value={f.unverified} href={records("unverified")}/>
 {f.pending_accounts!==undefined?<Row label="Pending account reviews" detail={f.pending_instructors+" instructor requests"} value={f.pending_accounts} href="/platform/verification"/>:<Row label="Verification requests" value="Restricted"/>}
 </section>
 <section className={s.block}><h2><GraduationCap size={18}/>English teaching</h2>
 <Row label={groups.english_learners} detail="Active students with an English plan" value={f.english_learners} href={records("english_learners")}/>
 <Row label={groups.english_teachers} value={f.english_teachers} href={records("english_teachers")}/>
 <Row label="Published English offers" value={f.published_offers??"Unavailable"}/>
 <Row label="Trial bookings" detail={f.free_trials!=null&&f.paid_trials!=null?`All statuses · ${f.free_trials} free · ${f.paid_trials} paid`:"All statuses · All time"} value={f.trials} href={records("trials")}/>
 <Row label="Upcoming trials" detail="Confirmed, future start" value={f.upcoming??"Unavailable"}/>
 <Row label="Completed lessons" detail="Ended trials with confirmed attendance" value={f.completed} href={records("completed")}/>
 <Row label="Trial-to-paid conversion" value="Unavailable"/>
 <Row label="Active packages &amp; subscriptions" value="On hold"/>
 </section>
 <section className={s.block}><h2>Marketplace accounts</h2>
 <small className={s.sub}>No reconciled lesson ledger connected</small>
 <Row label="Gross sales &amp; commission" value="Unavailable"/>
 <Row label="Instructor earnings &amp; obligations" value="Unavailable"/>
 <Row label="Refunds" value="Unavailable"/>
 <Row label="Operating expenses &amp; net result" value="Unavailable"/>
 </section>
 <section className={s.block}><h2><ShieldCheck size={17}/>Recovery &amp; security</h2>
 <Row label={preview?"Photo backup · D: at preview setup":"Encrypted photo backup"} detail={f.snapshot?stamp(f.snapshot):"No verified timestamp"} value={titleCase(f.backup)} warn={f.backup!=="verified"}/>
 <Row label={preview?"Local media storage":"Media storage"} detail={f.total!==null?gib(f.total)+" GiB total":undefined} value={f.free!==null?gib(f.free)+" GiB free":"Unknown"} warn={f.free!==null&&f.free<18*1024**3}/>
 <Row label="Security signals" detail="Failed sign-ins and serious audit events · 24 hours" value={f.incidents} href={records("incidents")} warn/>
 <Row label="Founder alert failures" value={f.alert_failures} href={records("alert_failures")} warn/>
 </section>
 {activity}
 </div>;
}
function Overview({security}:{security:boolean}){
 const nav=useWorkspaceDirectory().data?.navigation;
 const [days,set]=useState(30);
 const query=useData<Totals>(endpoint+"?view=overview&days="+days);
 const d=query.data;
 if(query.isError)return <Failure error={query.error} retry={query.refetch}/>;
 if(!d)return <p role="status">Updating platform figures...</p>;
 return <>
 <header className={s.heading}><div><h1>{security?"Trust & security":"Executive overview"}</h1><p>{preview?"Local preview · Test accounts":"Platform snapshot"} · {stamp(d.as_of)}</p></div>
 <div className={s.line} role="group" aria-label="Activity period">{[7,30,90].map(n=><button key={n} aria-pressed={days===n} onClick={()=>set(n)}>{n} days</button>)}<button title="Refresh platform figures" aria-label="Refresh platform figures" disabled={query.isFetching} onClick={()=>void query.refetch()}><RefreshCw size={16}/></button></div></header>
 {!security&&<div className={s.grid}>{([["users",d.registered,Users],[d.founder?"students":"learners",d.founder?.students??d.learners,GraduationCap],["organizations",d.organizations,Building2],[d.founder?"instructors":"courses",d.founder?d.instructors:d.courses,BookOpen]] as const).map(([key,n,Icon])=><Link key={key} className={s.metric} href={records(key)}><span><Icon size={17}/>{groups[key]}</span><strong>{n.toLocaleString()}</strong></Link>)}</div>}
 {!security&&d.founder&&<FounderSummary data={d.founder} inactive={d.inactive} refresh={()=>query.refetch({throwOnError:true})} activity={<section className={s.block}>
 <h2><Clock3 size={17}/>Recent audit activity</h2>
 {d.events.map((e,i)=><Row key={i} label={titleCase(e.action.replaceAll("."," "))} detail={stamp(e.created_at)} href={"/platform/audit?action="+encodeURIComponent(e.action)}/>)}
 {!d.events.length&&<p className="py-3">No events recorded in this period.</p>}
 <Link className={s.link} href="/platform/audit">Open audit center <ArrowRight size={16}/></Link></section>}/>}
 <div className={s.columns}>
 <div>
 {nav?.links["Staff and access"]&&<Staff security={security}/>}
 {security?<section className={s.block}><h2><ShieldCheck size={17}/>Account protection</h2>
 {d.protected!==null&&<Row label="Protected accounts" value={d.protected} href={records("protected")}/>}
 <Row label="Inactive accounts" value={d.inactive} href={records("inactive")}/>
 {nav?.administration?.verification&&<Row label="Verification requests" href="/platform/verification"/>}</section>:
 <section className={s.block}><h2>Teaching & recruitment</h2>
 {d.founder?<Row label="Published courses" value={d.courses} href={records("courses")}/>:<Row label="Instructors" value={d.instructors} href={records("instructors")}/>}
 <Row label="Language teachers" detail="Published, opted-in offers" value={d.teachers} href={records("teachers")}/>
 <Row label="Recruiters" value={d.recruiters} href={records("recruiters")}/>
 <Link className={s.link} href={view("services")}>All services <ArrowRight size={16}/></Link></section>}
 </div>
 <div>
 {security?<section className={s.block}><h2>Organization enforcement</h2>
 {(["pending","enforced","voluntary","unknown"] as const).map(k=><Row key={k} label={groups[k]} value={d[k]} href={records(k)}/>)}</section>:
 <section className={s.block}><h2><Clock3 size={17}/>Last {d.days} days</h2>
 <Row label="New registrations" detail={d.previous+" in the preceding "+d.days+" days"} value={d.joined}/>
 <Row label="Language practice submissions" value={d.submissions} detail={d.prior+" in the preceding "+d.days+" days"}/>
 <Row label="Pending organizations" value={d.pending} href={records("pending")}/></section>}
 <section className={s.block}><h2>Operational signals</h2>
 <Row label="Failed email deliveries" value={d.failed} href={operations} warn/>
 <Row label="Recorded denials and failures" detail={"Last "+days+" days"} value={d.exceptions} href="/platform/audit" warn/>
 {nav?.administration?.health&&<Link className={s.link} href={view("health")}>System health <ArrowRight size={16}/></Link>}</section>
 {(security||!d.founder)&&<section className={s.block}><h2>Recent audit activity</h2>
 {d.events.slice(0,security?5:3).map((e,i)=><Row key={i} label={titleCase(e.action.replaceAll("."," "))} detail={stamp(e.created_at)} href={"/platform/audit?action="+encodeURIComponent(e.action)}/>)}
 {!d.events.length&&<p className="py-3">No events recorded in this period.</p>}
 <Link className={s.link} href="/platform/audit">Open audit center <ArrowRight size={16}/></Link></section>}
 </div></div></>;
}
function Records(){
 const params=useSearchParams(),admin=useWorkspaceDirectory().data?.navigation.administration;
 const [page,set]=useState(1),[group,choose]=useState(params.get("group")||"users"),[q,search]=useState(params.get("q")||"");
 const account=params.get("account");
 const result=useData<{as_of:string;total:number;results:{name:string;kind:string;status:string;created:string;id:string}[]}>(endpoint+"?"+new URLSearchParams({view:"records",group,q,...(account&&group==="users"?{account}:{}),page:String(page)}));
 const d=result.data;
 return <><header className={s.heading}><h1>Platform records</h1><Link className={s.link} href={operations}>Manage operations <ArrowRight size={16}/></Link></header>
 <form className={s.filters} onSubmit={e=>{e.preventDefault();const form=new FormData(e.currentTarget);search(String(form.get("q")).trim());choose(String(form.get("group")));set(1)}}><RequiredFieldsKey/>
 <label>Record group<FieldMark required={false}/><select name="group" defaultValue={group}>{Object.entries(groups).filter(([key])=>(key!=="protected"&&!(key in founderGroups))||admin?.highest).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
 <label>{group==="alert_failures"?"Subject":group==="incidents"?"Event":group==="trials"||group==="completed"?"Instructor":"Name or title"}<FieldMark required={false}/><input type="search" name="q" maxLength={100} defaultValue={q}/></label>
 <button className="btn-base btn-primary"><Search size={16}/>Search</button></form>
 {account&&<Link href={records("users")} className={s.link}>All registered users</Link>}
 {result.isError?<Failure error={result.error} retry={result.refetch}/>:!d?<p role="status">Checking records...</p>:<>
 <p role="status" className={s.sub}>{groups[group]} · {d.total} results · {stamp(d.as_of)}</p>
 {!d.results.length&&<p className="py-5">No matches. Try a shorter name or another group.</p>}
 {d.results.map(r=><Row key={r.id} label={r.name} detail={titleCase(r.kind)+" · "+stamp(r.created)} value={titleCase(r.status)}/>)}
 <Pager page={page} count={d.total} set={set}/></>}</>;
}
type Snapshot={local:boolean;as_of:string;database:boolean|null;storage:boolean|null;workers:string|null;delivery:{failed:number;sent:number;pending:number}};
function Health(){
 const query=useData<Snapshot>(endpoint+"?view=health"),d=query.data;
 if(query.isError)return <Failure error={query.error} retry={query.refetch}/>;
 if(!d)return <p role="status">Checking services...</p>;
 return <><header className={s.heading}><div><h1>System health</h1><p>{d.local?"Local verification":"Point-in-time checks"} · {stamp(d.as_of)} · Not continuous monitoring</p></div>
 <button className="btn-base btn-secondary" disabled={query.isFetching} onClick={()=>void query.refetch()}>Refresh checks</button></header>
 <div className={s.columns}><section className={s.block}><h2>Application</h2>
 <Row label="Management API" value="Responded"/><Row label="Database query" value={d.database?"Passed":"Not verified"}/>
 <Row label="Storage lookup" detail="Local path check only, not a write test" value={d.storage?"Responded":"Not verified"}/>
 <Row label="Enterprise worker" detail="Last recorded heartbeat" value={d.workers?stamp(d.workers):"Unavailable"}/>
 <Row label="Scheduled task execution" value="Unavailable"/></section>
 <section className={s.block}><h2>Email delivery records</h2>
 <Row label="Pending or retrying" value={d.delivery.pending}/><Row label="Recorded as sent" value={d.delivery.sent}/>
 <Row label="Failed" value={d.delivery.failed} href={operations} warn/></section></div></>;
}
const domains:Record<string,string>={summary:"User management & totals",learning:"Learning management",career:"Career development & recruitment",organizations:"Enterprise management",trust:"Trust & verification",notifications:"Notification processing",ai:"AI usage",revenue:"Subscription records (read only)"};
function Services(){
 const query=useData<Record<string,Record<string,unknown>>>(endpoint);
 const nav=useWorkspaceDirectory().data?.navigation;
 if(query.isError)return <Failure error={query.error} retry={query.refetch}/>;
 if(!query.data)return <p role="status">Checking service records...</p>;
 return <><header className={s.heading}><div><h1>Platform services</h1><p>Aggregate records · Retrieved {stamp(new Date(query.dataUpdatedAt).toISOString())}</p></div><Link href={operations} className="btn-base btn-secondary">Operations queues</Link></header>
 <div className={s.columns}><section className={s.block}><h2>Service oversight</h2>
 {Object.entries(domains).map(([key,label])=><details key={key} className="border-b border-border py-2"><summary>{label}</summary>
 {Object.entries(query.data?.[key]||{}).map(([k,v])=>typeof v==="number"?<Row key={k} label={titleCase(k)} value={v}/>:null)}
 {key==="career"&&<p className={s.sub}>Candidate files and hiring decisions require recruiting access.</p>}
 {key==="revenue"&&<p className={s.sub}>Counts only. Settlement and payment activation are deferred.</p>}
 </details>)}</section>
 <section className={s.block}><h2>Management access</h2>
 <Row label="User management" detail="Account records" href={records("users")}/>
 <Row label="Learning management" detail="Published course catalogue" href={records("courses")}/>
 <Row label="Language learning" detail="Public teaching offers" href={records("teachers")}/>
 {nav?.links["Academic review"]&&<Row label="Academic review" href={nav.links["Academic review"]}/>}
 <Row label="Enterprise management" detail="Organization records" href={records("organizations")}/>
 <Row label="Verification" detail={nav?.administration?.verification?"Assigned workbench":"Restricted to verification staff"} href={nav?.administration?.verification?"/platform/verification":undefined}/>
 <Row label="Customer support" detail="Delivery exceptions only. No dedicated support desk." href={operations}/>
 <Row label="Career & jobs" detail="Aggregate reporting only. No recruiting access conferred."/>
 </section></div></>;
}
function Configuration(){
 const nav=useWorkspaceDirectory().data?.navigation;
 return <><header className={s.heading}><h1>Configuration</h1></header><div className={s.columns}>
 <section className={s.block}><h2>Available controls</h2>
 {nav?.links["Staff and access"]&&<><Row label="Department status" detail={nav.administration?.highest?"Manage active and archived departments":"View your department"} href={staffUrl("departments")}/>
 <Row label="Roles & permissions" detail="Operational and reserved responsibilities" href={staffUrl("catalog")}/></>}
 <Row label="User and organization access" detail="Individual actions with policy checks" href={operations}/>
 <Row label="AI administration" detail="Provider and budget controls subject to separate permissions" href="/ai/admin"/>
 <Row label="Personal notifications" detail="Account preferences and delivery history" href="/settings/notifications"/></section>
 <section className={s.block}><h2>Control boundaries</h2>
 <Row label="Infrastructure & delivery settings" detail="Environment managed"/>
 <Row label="Reserved staff titles" detail="No operational permissions"/>
 <Row label="Payments & settlements" detail="Deferred · separate approval required"/>
 <Row label="Emergency elevation & privileged MFA" detail="Unavailable in this release"/></section></div></>;
}
export default function Dashboard(){
 const params=useSearchParams(),mode=params.get("view");
 return <main>{mode==="records"?<Records key={params.toString()}/>:mode==="services"?<Services/>:mode==="health"?<Health/>:mode==="configuration"?<Configuration/>:<Overview security={mode==="security"}/>}</main>;
}
