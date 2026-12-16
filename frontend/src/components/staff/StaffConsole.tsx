"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import Link from "next/link";
import {useRouter,useSearchParams} from "next/navigation";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import {toast} from "@/components/shared/Toast";
import {useState,type ReactNode} from "react";
import {Lookup,timeValue,useAction,type Appointment,type Person,type Config} from "./StaffTools";
import {Leaders,Requests,Schedule,Terms} from "./Lifecycle";
import {CalendarClock,ArrowRight,Building2,ClipboardCheck,History,KeyRound,Mail,ShieldCheck,Users} from "lucide-react";
import {Navbar} from "@/components/layout/Navbar";
import {useAuthStore} from "@/stores/auth.store";
import api from "@/lib/api/client";
import {useData,usePage} from "@/components/english/StudyData";
import {Failure,Pager,button,input,titleCase} from "@/components/english/Shell";
import ui from "@/components/english/WorkspaceUI.module.css";

const base="/staff/",m=base+"management/",action=ui.action;
import {tabs,sections as allowedSections,staffUrl,type Section,type Summary} from "./StaffTools";


const date=(v:string)=>new Date(v).toLocaleString();
function Frame({title,children}:{title:string;children:ReactNode}){
 const {user,isLoading}=useAuthStore();
 return <><Navbar/><main className={ui.workspace+" mx-auto max-w-6xl space-y-5 px-4 py-6 sm:px-6"}><header className="border-b border-border pb-4"><p className="flex items-center gap-2 text-sm font-semibold text-primary"><ShieldCheck size={18}/>Platform administration</p><h1 className="mt-2 text-2xl font-semibold">{title}</h1></header>{isLoading?<p role="status">Checking account...</p>:!user?<Link href="/login" className={action}>Sign in to continue</Link>:<div key={user.id}>{children}</div>}</main></>;
}
function Appoint({cfg}:{cfg:Config}){
 const [person,choose]=useState<Person|null>(null),[dept,department]=useState(cfg.departments.find(d=>!d.archived&&d.code==="academic")?.code??cfg.departments.find(d=>!d.archived)?.code??""),[role,select]=useState(""),[scope,setScope]=useState(""),[delegation,delegate]=useState<string[]>([]),[review,confirm]=useState(false);
 const a=useAction(),leads=cfg.delegation.filter(d=>d.department_id===dept);
 const available=cfg.roles.filter(r=>r.status!=="protected"&&(cfg.root?(r.department===dept||r.code==="platform_administrator"):leads.some(d=>d.delegate_roles.includes(r.code))));
 const selected=available.find(r=>r.code===role);
 const [acting,setActing]=useState(false);
 const leadership=["academic_director","platform_administrator"].includes(role);
 return <section className="space-y-3 border-y border-border py-4"><h3 className="text-lg font-semibold">Appoint a staff member</h3><Lookup onSelect={p=>{choose(p);confirm(false)}}/>{person&&<><p><strong>{person.name}</strong> · {person.verified?"Identity attested":"Verified email and identity attestation required"}</p>
 {person.verified&&<form className="grid gap-3 sm:grid-cols-2" onSubmit={e=>{e.preventDefault();const d=new FormData(e.currentTarget);if(!review){confirm(true);return}void a.run(async()=>{await api.post(m+"appointments/",{account:person.id,department:dept,role,pathway:scope,delegation,
 kind:leadership&&acting?"acting":"appoint",reason:d.get("reason"),starts_at:timeValue(d,"starts_at"),ends_at:timeValue(d,"ends_at")});choose(null);confirm(false)},selected?.status==="reserved"&&!d.get("starts_at")&&!d.get("ends_at")?"Catalog invitation sent. No operational access.":"Proposal submitted. Independent approval and recipient acceptance are required.")}}><RequiredFieldsKey/>
 <label><span>Department<FieldMark required={true}/></span><select aria-required={true} className={input} value={dept} onChange={e=>{department(e.target.value);select("");setScope("");delegate([]);confirm(false)}}>{cfg.departments.filter(d=>!d.archived).map(d=><option key={d.code} value={d.code}>{d.name}</option>)}</select></label>
 <label><span>Role<FieldMark required={true}/></span><select className={input} required value={role} onChange={e=>{select(e.target.value);delegate([]);confirm(false)}}><option value="">Choose a role</option>{available.map(r=><option key={r.code} value={r.code}>{r.name}</option>)}</select></label>
 {dept==="academic"&&<label><span>English pathway<FieldMark required={!cfg.root&&!leads.some(d=>!d.pathway&&d.delegate_roles.includes(role))}/></span><select className={input} required={!cfg.root&&!leads.some(d=>!d.pathway&&d.delegate_roles.includes(role))} value={scope} onChange={e=>{setScope(e.target.value);confirm(false)}}><option value="">{cfg.root||leads.some(d=>!d.pathway&&d.delegate_roles.includes(role))?"All English pathways":"Choose a pathway"}</option>{Object.entries(cfg.pathways).filter(([k])=>cfg.root||leads.some(d=>d.delegate_roles.includes(role)&&(!d.pathway||d.pathway===k))).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>}
 {cfg.root&&dept==="academic"&&["academic_director","platform_administrator"].includes(role)&&<fieldset><legend>Roles this manager may appoint (optional)</legend>{cfg.roles.filter(r=>["academic_author","academic_reviewer","academic_publisher"].includes(r.code)).map(r=><label key={r.code} className="block"><input type="checkbox" checked={delegation.includes(r.code)} onChange={e=>{confirm(false);delegate(e.target.checked?[...delegation,r.code]:delegation.filter(k=>k!==r.code))}}/> {r.name}</label>)}</fieldset>}
 {leadership&&<label className="sm:col-span-2"><input type="checkbox" checked={acting} onChange={e=>{setActing(e.target.checked);confirm(false)}}/> Temporary acting appointment</label>}
 <Schedule required={leadership&&(acting||delegation.length>0)}/>
 <label className="sm:col-span-2">Business reason<FieldMark required/><textarea name="reason" required maxLength={240} className={input}/></label>
 {selected&&<div className="sm:col-span-2"><strong>Assigned responsibilities</strong><p>{selected.permissions.map(k=>cfg.permissions[k]).join("; ")||"Catalog appointment only. No operational permissions."}</p></div>}
 {review&&<p className="sm:col-span-2" role="status">Invite {person.name} as {selected?.name} in {cfg.departments.find(d=>d.code===dept)?.name}, {scope?cfg.pathways[scope]:"department-wide"}?</p>}
 <div><button className={button} disabled={a.busy||!selected}>{review?"Submit proposal":"Review appointment"}</button></div></form>}</>}{a.notice}</section>
}
function Identity(){
 const [person,choose]=useState<Person|null>(null),a=useAction();
 return <section className="space-y-3"><h3 className="font-semibold">Record a staff identity decision</h3><Lookup onSelect={choose}/>{person&&<form onSubmit={e=>{e.preventDefault();const d=new FormData(e.currentTarget);void a.run(async()=>{await api.post(m+"identities/",{account:person.id,...Object.fromEntries(d)});choose(null)},"Identity decision recorded.")}} className="grid gap-3 sm:grid-cols-2"><RequiredFieldsKey/>
 <strong className="sm:col-span-2">{person.name}</strong><label>Decision<select className={input} name="status"><option value="verified">Attest identity</option><option value="rejected">Reject</option><option value="revoked">Revoke identity attestation</option></select></label><label><span>Verification method<FieldMark required={true}/></span><select aria-required={true} className={input} name="method"><option value="in_person">In person</option><option value="approved_procedure">Approved internal procedure</option><option value="qa_fixture">Local QA demonstration</option></select></label><label><span>Administrative remarks<FieldMark required={false}/></span><textarea aria-required={false} className={input} name="remarks" maxLength={300}/></label><label className="self-center"><input type="checkbox" required/><span>I confirm this decision for the selected account.<FieldMark required={true}/></span></label><div><button className={button} disabled={a.busy}>Record decision</button></div></form>}{a.notice}</section>
}
function Academic(){
 const q=useData<{staff:number;published:number;states:Record<string,number>;coverage:{live__content__level:string;count:number}[]}>(m+"academic/");
 return q.isError?<Failure error={q.error}/>:!q.data?<p>Loading academic overview...</p>:<><dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">{Object.entries({"Academic staff":q.data.staff,"Live materials":q.data.published,"Private drafts":q.data.states.draft??0,"Pending review":q.data.states.submitted??0,"Changes requested":q.data.states.changes??0,"Awaiting publication":q.data.states.approved??0}).map(([k,v])=><div key={k}><dt>{k}</dt><dd className="text-2xl font-semibold">{v}</dd></div>)}</dl><h3 className="font-semibold">Published curriculum coverage</h3>{q.data.coverage.map(r=><p key={r.live__content__level}>{r.live__content__level}: {r.count}</p>)}<p>CEFR labels describe reviewed learning objectives. A published curriculum is not a proficiency award.</p></>
}
function Inspection({account}:{account:string}){
 const [open,set]=useState(false);
 return open?<Explanation account={account}/>:<button type="button" className={action} onClick={()=>set(true)}>Check account permissions</button>;
}
function Explanation({account}:{account:string}){
 const result=useData<{current_checks:Record<string,unknown>;classification:string;limits:string}>(m+"explain/?account="+encodeURIComponent(account));
 if(result.isError)return <Failure error={result.error}/>;
 if(!result.data)return <p role="status">Checking permissions...</p>;
 return <section className="mt-2 border-l-2 border-primary pl-3"><h4 className="font-semibold">Account prerequisites · {titleCase(result.data.classification)}</h4>
 {Object.entries(result.data.current_checks).map(([key,value])=>typeof value==="boolean"?<p key={key}>{titleCase(key)}: {value?"Met":"Not met"}</p>:null)}
 <p className="text-sm text-muted-foreground">{result.data.limits}</p></section>;
}
function Records({section,cfg}:{section:Section;cfg:Config}){
 const params=useSearchParams(),profile=params.get("profile")||"",source=params.get("source")||"";
 const [p,page]=useState(1),[q,search]=useState(params.get("q")||""),[dept,department]=useState(params.get("department")||""),[sort,order]=useState("recent"),[pending,select]=useState<Appointment|null>(null);const a=useAction();
 type RecordRow=Appointment&{profile?:string;roles?:string[];departments?:string[];action?:string;at?:string;actor?:string;verifier?:string;method?:string;status?:string;local_qa?:boolean;remarks?:string};
 const list=usePage<RecordRow>(m+section+"/?"+new URLSearchParams({page:String(p),profile,source,q,department:dept,sort}));
 return <div className="space-y-4">{section==="appointments"&&(cfg.root||cfg.delegation.some(d=>d.delegate_roles.length))&&<Appoint cfg={cfg}/>} {source&&<Link className={action} href={staffUrl(section)}>{source==="current"?"Current assignments":"Legacy appointments"} · Clear filters</Link>} {section==="identities"&&<Identity/>}
 <form className="flex flex-wrap items-end gap-3" onSubmit={e=>{e.preventDefault();const d=new FormData(e.currentTarget);search(String(d.get("query")||""));department(String(d.get("department")||""));order(String(d.get("sort")||"recent"));page(1)}}><RequiredFieldsKey/>
 <label><span>{section==="audit"?"Event search":"Staff name"}<FieldMark required={false}/></span><input aria-required={false} name="query" defaultValue={q} type="search" maxLength={100} className={input}/></label>{!["audit","identities"].includes(section)&&<><label><span>Department<FieldMark required={false}/></span><select aria-required={false} className={input} name="department" defaultValue={dept}><option value="">All authorized departments</option>{cfg.departments.map(d=><option key={d.code} value={d.code}>{d.name}</option>)}</select></label><label><span>Sort by<FieldMark required={false}/></span><select aria-required={false} name="sort" className={input}><option value="recent">{section==="expiring"?"Ending soonest":"Recently appointed"}</option><option value="name">Name A to Z</option></select></label></>}<button className={action}>Search</button></form>
 {list.isError?<Failure error={list.error} retry={list.refetch}/>:!list.data?<p role="status">Loading records...</p>:<><div className="divide-y divide-border">{list.data.rows.map((r,i)=><article key={r.id??i} className="space-y-1 py-3 [overflow-wrap:anywhere]"><strong>{r.action?titleCase(r.action.replace("staff.","")):r.name}</strong>
 {r.roles?<><p>{r.roles.map(titleCase).join(", ")} · {r.departments?.join(", ")}</p>{r.profile&&<Link className={action} href={staffUrl("access","&profile="+r.profile)}>Staff profile <ArrowRight size={15}/></Link>}</>:r.action?<p>{r.actor} · {date(r.at!)} · {r.state||r.department}</p>:r.verifier?<p>{titleCase(r.status!)} · {r.verifier} · {date(r.at!)} · {titleCase(r.method!)}{r.local_qa?" · Local QA":""} {r.remarks}</p>:<>
 <p>{titleCase(r.role)} · {titleCase(r.department)} · {r.scope} · {titleCase(r.state)}</p><Terms row={r} cfg={cfg}/><details><summary>Inspect access</summary><dl className="space-y-1 py-2"><dt>Assignment source</dt><dd>{r.source==="legacy"?"Recorded legacy Django permission":"Staff appointment"}{r.appointed_by?" · "+r.appointed_by:""}</dd><dt>Effective responsibilities</dt><dd>{r.effective_permissions.map(k=>cfg.permissions[k]).join("; ")||"No operational access"}</dd></dl>{r.needs_review&&<p>Legacy identity verification needs review.</p>}{cfg.root&&r.account&&<Inspection account={r.account}/>}</details>
 {r.can_manage&&!["expired","revoked"].includes(r.state)&&<button className={action} onClick={()=>select(r)}>Change access</button>}</>}</article>)}</div>{!list.data.count&&<p>No matching records.</p>}<Pager page={p} count={list.data.count} set={page}/></>}
 {pending&&<form className="grid max-w-xl gap-3 border-t border-border pt-4" onSubmit={e=>{e.preventDefault();const d=new FormData(e.currentTarget);void a.run(async()=>{await api.post(base+"appointments/"+pending.id+"/",{...Object.fromEntries(d),token:pending.token});select(null)},"Access updated.")}}><h3 className="font-semibold">Change access for {pending.name}</h3><RequiredFieldsKey/><label><span>Action<FieldMark required={true}/></span><select aria-required={true} name="state" className={input}>{!["suspended","invited","pending approval"].includes(pending.state)&&<option value="suspended">Suspend</option>}<option value="revoked">Revoke</option></select></label><label><span>Reason<FieldMark required={true}/></span><textarea className={input} name="reason" required maxLength={240}/></label><div className="flex gap-2"><button disabled={a.busy} className={button}>Confirm change</button><button type="button" className={action} onClick={()=>select(null)}>Cancel</button></div></form>}{a.notice}</div>
}
function Departments({cfg}:{cfg:Config}){
 const a=useAction();return <><Leaders cfg={cfg}/>{cfg.root&&<form className="grid max-w-lg gap-3" onSubmit={e=>{e.preventDefault();const d=new FormData(e.currentTarget);void a.run(()=>api.post(m+"departments/",{code:d.get("code"),name:d.get("name"),archived:d.has("archived")}),"Department saved.")}}><h3 className="font-semibold">Create or update a department</h3><RequiredFieldsKey/><label><span>Department code<FieldMark required={true}/></span><input className={input} name="code" required maxLength={50} pattern="[a-z0-9_-]+"/></label><label><span>Department name<FieldMark required={true}/></span><input className={input} name="name" required maxLength={100}/></label><label><input name="archived" type="checkbox"/> Archive department</label><button className={action}>Save department</button></form>}{a.notice}</>
}
function Desk(){
 const cfg=useData<Config>(m+"catalog/"),overview=useData<Summary>(m+"overview/");
 const params=useSearchParams(),router=useRouter();
 const section=(params.get("section")||"overview") as Section;
 const go=(k:Section)=>router.push(staffUrl(k));
 if(cfg.isError||overview.isError)return <Failure error={cfg.error??overview.error}/>;
 if(!cfg.data||!overview.data)return <p role="status">Loading staff workspace...</p>;
 const c=cfg.data,s=overview.data;
 if(!allowedSections(c).includes(section))return <p role="alert">This staff section is not available.</p>;
 return <div className="[overflow-wrap:anywhere]">
 <section className="min-w-0 space-y-4"><h2 className="text-xl font-semibold">{params.get("profile")?"Staff profile":tabs[section]}</h2>{section==="requests"?<Requests cfg={c} key={params.toString()}/>:section==="overview"?<><p className="text-sm text-muted-foreground">All visible records, including pending and past posts · {date(s.as_of)}</p><div className="grid gap-x-7 sm:grid-cols-2">{([
 ["directory","Staff members",s.staff,Users],["appointments","Appointments",s.appointments,KeyRound],["invitations","Pending invitations",s.invited,Mail],["departments","Departments",s.departments,Building2],["expiring","Expiring terms",s.expiring,CalendarClock],["restricted","Suspended",s.suspended,ClipboardCheck],["restricted","Revoked",s.revoked,History]
 ] as const).map(([k,label,n,Icon])=><button key={label} className="flex items-center gap-3 border-b border-border py-4 text-left hover:bg-muted" onClick={()=>go(k)}><Icon aria-hidden className="text-primary"/><span className="flex-1">{label}</span><strong className="text-xl">{n}</strong><ArrowRight size={16}/></button>)}</div><Link className={action} href={staffUrl("requests","&queue=attention")}>Your decisions: {s.attention} <ArrowRight size={16}/></Link></>
 :section==="catalog"?<section className="grid gap-4 sm:grid-cols-2">{c.departments.map(d=><div key={d.code} className="border-t border-border pt-3"><h3 className="font-semibold">{d.name}</h3><ul>{c.roles.filter(r=>r.department===d.code).map(r=><li key={r.code} className="py-1">{r.name} · {titleCase(r.status)}{r.permissions.map(k=><small key={k} className="block text-muted-foreground">{c.permissions[k]}</small>)}</li>)}</ul></div>)}</section>:section==="departments"?<Departments cfg={c}/>:section==="academic"?<Academic/>:<Records key={params.toString()} section={section} cfg={c}/>}</section></div>
}
function Recipient(){
 const router=useRouter();
 const directory=useWorkspaceDirectory();
 const {user}=useAuthStore();
 const [p,page]=useState(1),list=usePage<Appointment>(base+"invitations/?page="+p),[selected,choose]=useState<Appointment|null>(null),a=useAction();
 return <div className="space-y-3">{list.isError?<Failure error={list.error} retry={list.refetch}/>:!list.data?<p role="status">Checking invitations...</p>:<>{list.data.rows.map(r=><article key={r.id} className="border-b border-border py-3"><strong>{titleCase(r.role)}</strong><p>{titleCase(r.department)} · {r.scope}</p><button className={action} disabled={a.busy} onClick={()=>a.run(async()=>{await api.post(base+"invitations/"+r.id+"/review/",{});choose(r)},"Review your appointment before accepting.")}>Review invitation</button></article>)}{!list.data.count&&<p>No pending staff invitations.</p>}<Pager page={p} set={page} count={list.data.count}/></>}
 {selected&&<div><p>{titleCase(selected.role)} · {titleCase(selected.department)} · {selected.scope} · Invited by {selected.appointed_by}</p>
 {selected.starts_at&&<p>Starts {date(selected.starts_at)}</p>}{selected.ends_at&&<p>Ends {date(selected.ends_at)}</p>}<button className={button} disabled={a.busy||!user} onClick={()=>a.run(async()=>{
   if(!user)return;
   await api.post(base+"invitations/"+selected.id+"/accept/",{});
   choose(null);
   toast("Appointment accepted.");
   // Refresh the same directory the route guard uses before changing workspaces.
   const current=await directory.refetch();
   const nav=current.isError?undefined:current.data?.navigation;
   if(nav?.links["Staff invitations"]){
     page(1);
     if(p===1)await list.refetch();
   }else router.replace(nav?.home??"/settings/notifications");
 },"Access follows the approved term and responsibilities.",false)}>Accept appointment</button></div>}{a.notice}</div>
}
export function StaffConsole(){return <main className={ui.workspace}><h1>Staff and access</h1><Desk/></main>}
export function StaffInvitations(){return <Frame title="Staff invitations"><Recipient/></Frame>}
