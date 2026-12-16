"use client";

import Link from "next/link";
import {useRouter,useSearchParams} from "next/navigation";
import {Suspense,useState,type ReactNode} from "react";
import {
 Activity,ArrowRight,BookOpen,Building2,ChevronRight,ClipboardCheck,Clock3,FileText,
 GraduationCap,History,Inbox,Layers,Library,Network,RefreshCw,Search,ShieldCheck,Users,
 type LucideIcon,
} from "lucide-react";
import {Navbar} from "@/components/layout/Navbar";
import {CaseRow,type Case} from "@/components/staff/Lifecycle";
import {staffUrl} from "@/components/staff/StaffTools";
import {Failure,Pager,titleCase} from "@/components/english/Shell";
import {useData,usePage} from "@/components/english/StudyData";
import {FieldMark} from "@/components/shared/FieldMark";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import type {DepartmentScope,Navigation} from "@/lib/auth/workspace-contract";
import s from "./department.module.css";

type Snapshot={
 context:DepartmentScope;as_of:string;ends_at?:string;responsibility?:string;
 responsibilities:string[];delegated:string[];
 staff?:{assignments:number;pending:number;reviews:number;leaders:{name:string;acting:boolean;pathway:string}[]};
 curriculum?:{states:Record<string,number>;coverage:{level:string;count:number}[]};
 content?:{total:number;published:number;pending:number;updated:string|null;next:{id:string;title:string;kind:string;state:string}[]};
};
type Team={name:string;title:string;pathway:string;reports_to?:string;responsibility?:string;ends_at?:string};
type Material={title:string;kind:string;state:string;at:string};
type Item={id:string}&(Team|Material|Case|{action:string;at:string});
const api="/staff/management/workspace/?";
const stamp=(value:string)=>new Date(value).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});
const link=(key:string,view="summary")=>"/departments?"+new URLSearchParams({scope:key,view});
const labels:Record<string,string>={submitted:"Awaiting review",changes:"Changes requested",approved:"Ready to publish",published:"Published",draft:"Draft",archived:"Archived"};
const academic="/language-learning/academic";

function Block({title,icon:Icon,children}:{title:string;icon:LucideIcon;children:ReactNode}){
 return <section className={s.block}><h2><Icon size={18} aria-hidden/>{title}</h2>{children}</section>;
}
function Row({title,description,value,href}:{title:string;description?:string;value?:number;href?:string}){
 const content=<><span>{title}{description&&<small>{description}</small>}</span>{value!==undefined&&<strong>{value}</strong>}{href&&<ChevronRight size={16} aria-hidden/>}</>;
 return href?<Link className={s.row} href={href}>{content}</Link>:<div className={s.row}>{content}</div>;
}

function List({scope,view,title}:{scope:string;view:string;title:string}){
 const [q,search]=useState(""),[p,page]=useState(1);
 const query=usePage<Item>(api+new URLSearchParams({scope,view,q,page:String(p)}));
 const d=query.data;
 const label=view==="history"?"Activity":view==="team"?"Name or role":view==="materials"||view==="published"?"Material title":"Search";
 return <section>
  <div className={s.listHead}><h2>{title}</h2>
   <form role="search" className={s.filter} onSubmit={e=>{
    e.preventDefault();search(String(new FormData(e.currentTarget).get("query")||"").trim());page(1);
   }}>
    <label>{label}<FieldMark required={false}/><input type="search" name="query" maxLength={100}/></label>
    <button className={s.primary}><Search size={16} aria-hidden/>Search</button>
   </form>
  </div>
  {query.isError?<Failure error={query.error} retry={query.refetch}/>:!d?<p role="status">Loading records...</p>:<>
   <p role="status" className={s.note}>{d.count?d.count+" "+(d.count===1?"record":"records"):(q?"No matches. Try a shorter search.":"No records in this view.")}</p>
   <div className={s.entries}>{d.rows.map(r=>{
    if("can_decide" in r)return <CaseRow key={r.id} item={r}/>;
    if("action" in r)return <Row key={r.id} title={titleCase(r.action.replace(/^staff\./,""))} description={stamp(r.at)}/>;
    if("state" in r)return <Row key={r.id} title={r.title} description={[titleCase(r.kind),labels[r.state]||titleCase(r.state),stamp(r.at)].join(" · ")} href={academic+"?material="+encodeURIComponent(r.id)}/>;
    return <article key={r.id} className={s.person}>
      <div><strong>{r.name}</strong><small>{r.title}{r.pathway?" · "+titleCase(r.pathway):""}</small></div>
      <div>{r.responsibility}{r.reports_to&&<small>Reports to {r.reports_to}</small>}{r.ends_at&&<small>Until {stamp(r.ends_at)}</small>}</div>
    </article>;
   })}</div>
   <Pager count={d.count} page={p} set={page}/>
  </>}
 </section>;
}

function AcademicReport({report}:{report:NonNullable<Snapshot["curriculum"]>}){
 return <><Block title="English publishing pipeline" icon={Layers}>
  {Object.entries(labels).map(([key,label])=><Row key={key} title={label} value={report.states[key]??0}/>)}
 </Block>
 <Block title="Published curriculum coverage" icon={Library}>
  {report.coverage.length?report.coverage.map(item=><Row key={item.level} title={item.level} value={item.count}/>):<p className={s.note}>No live curricula in this scope.</p>}
 </Block></>;
}

function PlatformSignals({trust}:{trust:boolean}){
 const q=useData<{failed:number;pending:number;exceptions:number;enforced:number;unknown:number;as_of:string}>("/platform/management/dashboard/?view=overview&days=7");
 const d=q.data;
 return <Block title="Platform-wide signals" icon={Activity}>
  {q.isError?<Failure error={q.error} retry={q.refetch}/>:!d?<p role="status">Reading Control Center...</p>:<>
   <p className={s.note}>Executive access · {stamp(d.as_of)}</p>
   {trust?<><Row title="Platform suspensions" value={d.enforced} href="/platform/dashboard?view=records&group=enforced"/>
    <Row title="Unclassified suspensions" value={d.unknown} href="/platform/dashboard?view=records&group=unknown"/></>:
    <><Row title="Failed email deliveries" value={d.failed} href="/platform/operations"/>
    <Row title="Pending organizations" value={d.pending} href="/platform/dashboard?view=records&group=pending"/></>}
   <Row title="Recorded denials and failures" description="Last 7 days" value={d.exceptions} href="/platform/audit"/>
  </>}
 </Block>;
}

function Services({context:c,nav}:{context:DepartmentScope;nav:Navigation}){
 const executive=c.mode==="executive";
 const editorial=["author","review","publish"].includes(c.mode);
 const trust=c.department==="trust";
 const ops=c.department==="operations";
 const dept="&department="+encodeURIComponent(c.department);
 return <Block title="Related workspaces" icon={Network}>
  {editorial?<><Row title="Academic publishing" description="English materials and editions" href={academic}/>
    {Object.entries(nav.languages).map(([code,x])=><Row key={code} title={x.name+" publishing"} description="Separate language mandate" href={"/language-learning/languages/"+encodeURIComponent(code)+"/academic"}/>)}
    {nav.certification_desk&&<Row title="Certification" description="Separate programme authority" href={academic+"/certification"}/>}
  </>:<>
    <Row title="Staff and access" description="All your authorized assignments" href={staffUrl("access",dept)}/>
    {executive&&<Row title="Control Center" description="Executive overview" href="/platform/dashboard"/>}
  </>}
  {executive&&c.department==="academic"&&<>
    <Row title="Course management" description="Published course records" href="/platform/dashboard?view=records&group=courses"/>
    <Row title="Instructor directory" href="/platform/dashboard?view=records&group=instructors"/>
    <Row title="Language teachers" href="/platform/dashboard?view=records&group=teachers"/>
    <Row title="Learning & enrollment totals" description="Platform services" href="/platform/dashboard?view=services"/>
    {nav.administration?.academic&&<Row title="Academic audit" href="/platform/academic-audit"/>}
    {nav.links["Academic review"]&&<Row title="Academic review" href={nav.links["Academic review"]}/>}
    {nav.administration?.verification&&<Row title="Teacher verification" href="/platform/verification"/>}
  </>}
  {c.department==="academic"&&nav.links["LMS Review"]&&<Row title="Assigned course reviews" description="Independent LMS access" href="/reviewer/queue"/>}
  {c.department==="academic"&&nav.links["Course instructor"]&&<Row title="My courses" description="Instructor workspace" href="/instructor/courses"/>}
  {executive&&ops&&<><Row title="Operations queues" href="/platform/operations"/>
    {nav.administration?.health&&<Row title="System health" href="/platform/dashboard?view=health"/>}</>}
  {executive&&trust&&<><Row title="Trust & security" href="/platform/dashboard?view=security"/>
   <Row title="Administrative audit" href="/platform/audit"/>
   <Row title="Platform access reviews" href={staffUrl("requests","&queue=pending_reviews")}/></>}
 </Block>;
}

type Tab=[string,string,LucideIcon,number?];
function Home({d,nav,metrics}:{d:Snapshot;nav:Navigation;metrics:Tab[]}){
 const c=d.context;
 const executive=c.mode==="executive";
 const restricted=c.department==="trust"||c.department==="operations";
 return <>
  <div className={s.metrics}>{metrics.map(([view,title,Icon,n])=>
   <Link key={view} href={link(c.key,view)}>
    <span><Icon size={18} aria-hidden/>{title}</span><strong>{n}</strong><ArrowRight size={16} aria-hidden/>
   </Link>)}</div>
  <div className={s.columns}><div>
   {d.staff&&<Block title="Department leadership" icon={Users}>
    {d.staff.leaders.length?d.staff.leaders.map((lead,i)=><Row key={i} title={lead.name} description={[lead.acting?"Acting lead":"Current lead",lead.pathway?titleCase(lead.pathway):"Department-wide"].join(" · ")}/>):<p className={s.note}>No current leadership assignment in this scope.</p>}
   </Block>}
   {d.content&&<Block title="Next in your queue" icon={BookOpen}>
    {d.content.next.map(r=><Row key={r.id} title={r.title} description={titleCase(r.kind)+" · "+labels[r.state]} href={academic+"?material="+encodeURIComponent(r.id)}/>)}
    {!d.content.next.length&&<p className={s.note}>No items are waiting for this responsibility.</p>}
    <Row title="All visible materials" description={d.content.updated?"Latest material update · "+stamp(d.content.updated):"No material updates yet"} href={link(c.key,"materials")}/>
   </Block>}
   {d.curriculum&&<AcademicReport report={d.curriculum}/>}
   {restricted&&executive&&<PlatformSignals trust={c.department==="trust"}/>}
  </div>
  <div>
   <Block title="Your authority" icon={ShieldCheck}>
    <Row title={c.title} description={d.responsibility||(executive?"Existing Control Center oversight":d.responsibilities.join(". "))}/>
    {d.ends_at&&<Row title="Term ends" description={stamp(d.ends_at)}/>}
    {d.staff&&!executive&&<Row title="Delegated appointments" description={d.delegated.map(titleCase).join(", ")||"No delegated appointment authority"} href={d.delegated.length?staffUrl("appointments"):undefined}/>}
    {restricted&&<p className={s.note}>Department titles remain reserved. No operational powers are assigned by title.</p>}
   </Block>
   <Services context={c} nav={nav}/>
   {d.curriculum&&<Block title="Reporting" icon={FileText}>
    <Row title="Staff assignments" description="Current posts and reporting lines" href={link(c.key,"team")}/>
    <Row title="Staff activity" description="Recorded appointment events" href={link(c.key,"history")}/>
   </Block>}
  </div></div>
 </>;
}
function Panel({scope,nav,view}:{scope:DepartmentScope;nav:Navigation;view:string}){
 const query=useData<Snapshot>(api+new URLSearchParams({scope:scope.key}));
 const d=query.data;
 if(query.isError)return <Failure error={query.error} retry={query.refetch}/>;
 if(!d)return <p className={s.note} role="status">Checking departmental access...</p>;
 const c=d.context;
 const action=c.mode==="review"?"To review":c.mode==="publish"?"To publish":"Drafts & revisions";
 const metrics:Tab[]=d.content?[
  ["pending",action,Inbox,d.content.pending],["materials","Visible materials",Layers,d.content.total],["published","Live editions",Library,d.content.published]
 ]:[
  ["pending","Pending requests",Inbox,d.staff?.pending],["reviews","Access reviews",ClipboardCheck,d.staff?.reviews],["team","Current assignments",Users,d.staff?.assignments]
 ];
 const tabs:Tab[]=[["summary","Overview",Activity],...metrics,["history",d.content?"My activity":"Staff activity",History]];
 const selected=tabs.find(([key])=>key===view);
 const Icon=c.department==="academic"?GraduationCap:c.department==="trust"?ShieldCheck:Building2;
 return <>
  <header className={s.heading}>
   <div className={s.identity}><Icon aria-hidden size={30}/><div><h1>{c.name}</h1>
    <p>{c.title} · {c.pathway?titleCase(c.pathway)+" English":"Department-wide"}</p></div></div>
   <div className={s.fresh}><Clock3 size={15} aria-hidden/>{stamp(d.as_of)}
    <button aria-label="Refresh overview" title="Refresh overview" disabled={query.isFetching} onClick={()=>void query.refetch()}><RefreshCw size={16}/></button></div>
  </header>
  <nav className={s.tabs} aria-label="Department sections">{tabs.map(([key,title,I])=>
   <Link key={key} href={link(c.key,key)} aria-current={view===key?"page":undefined}><I size={16} aria-hidden/>{title}</Link>)}</nav>
  {!selected?<p role="alert">This section is not available for the selected appointment.</p>:
    view==="summary"?<Home d={d} nav={nav} metrics={metrics}/>:<List key={view} scope={c.key} view={view} title={selected[1]}/>}
 </>;
}

function Workspace({nav}:{nav:Navigation}){
 const params=useSearchParams(),router=useRouter();
 const choices=nav.departments||[];
 const key=params.get("scope")??choices[0]?.key;
 const scope=choices.find(item=>item.key===key);
 return <div className={s.workspace}>
  {(choices.length>1||nav.links["Staff and access"])&&<div className={s.context}>
   {nav.links["Staff and access"]&&<nav aria-label="Breadcrumb"><Link href={staffUrl("departments")}>Departments</Link><ChevronRight size={14}/>{scope?.name||"Appointments"}</nav>}
   {choices.length>1&&<label>Current responsibility
    <select value={scope?.key||""} onChange={e=>router.push(link(e.target.value))}>
     {!scope&&<option disabled value="">Select a responsibility</option>}
     {choices.map(c=><option key={c.key} value={c.key}>{c.name} · {c.title}{c.pathway?" / "+titleCase(c.pathway):""}</option>)}
    </select></label>}
  </div>}
  {scope?<Panel key={scope.key} scope={scope} nav={nav} view={params.get("view")||"summary"}/>:<div role="alert">This responsibility is unavailable. <Link className="underline" href="/departments">View current workspace</Link></div>}
 </div>;
}
export default function Departments(){
 const directory=useWorkspaceDirectory();
 const nav=directory.isError?undefined:directory.data?.navigation;
 return <><Navbar/><Suspense fallback={<p role="status">Opening department...</p>}>
 {nav?<Workspace nav={nav}/>:<Link className="btn-base btn-primary" href="/login?next=%2Fdepartments">Sign in to continue</Link>}
 </Suspense></>;
}
