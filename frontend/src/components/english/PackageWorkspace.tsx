"use client";
import {useRef,useState} from "react";
import {useQuery,useQueryClient} from "@tanstack/react-query";
import {BookOpen,Clock,Layers,Receipt,CalendarDays,CheckCircle,Users,ClipboardList} from "lucide-react";
import Link from "next/link";
import api from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {useDisplayCurrency} from "./DisplayCurrency";
import {Shell,Failure,button,input,money,queryPolicy} from "./Shell";
import styles from "./PackageWorkspace.module.css";
import {FieldMark,RequiredFieldsKey} from "@/components/shared/FieldMark";

type Terms={monthly:{quantity:number;total:string;display?:string|null}[];version:number;teacher:string;language:string;minutes:number;unit:string;currency:string;validity_days:number;options:{quantity:number;total:string;display?:string|null}[]};
export type Offer=Terms&{offer:string;language_name:string};
type Lesson={can_change:boolean;minutes:number;lesson_type:string;id:string;teacher:string;learner:string;language:string;start:string;end:string;status:string;zone:string;unresolved:boolean;review_required:boolean;proposal:{id:number;start:string;mine:boolean}|null;changes:{kind:string;at:string}[]};
type Purchase={zone:string;decision_at:string|null;source:"package"|"cycle";reference:string;status:string;quantity:number;total:string;terms:Terms;valid_until:string|null;restriction:string|null;created:string;
  balance:{available:number;reserved:number;consumed:number;allocated:number;restricted:number};events?:{kind:string;units:number;at:string}[];lessons?:Lesson[]};
type TeacherRow={approved_terms:Terms|null;last_approved:number|null;offer:string;teacher:string;language:string;currency:string;approved:boolean;eligible:boolean;offer_state:string;config:Terms|null};
const root="/local-packages/", panel="border-b border-border py-5 space-y-3",item="rounded-md border border-border p-4 space-y-2";
const notice="Local demonstration only. No money is collected.";
const label=(s:string)=>({quoted:"Awaiting synthetic confirmation",confirmed:"Confirmed demonstration",failed:"Unsuccessful demonstration"}[s]??s);
const languageName=(code:string)=>new Intl.DisplayNames(["en"],{type:"language"}).of(code)||code;
const stamp=(date:string,zone:string)=>new Date(date).toLocaleString(undefined,{timeZone:zone,dateStyle:"medium",timeStyle:"short"});
export function useData<T>(path:string){
  const me=useAuthStore(s=>s.user?.id);
  return useQuery({queryKey:["lesson-packages",me,path],enabled:!!me,queryFn:async({signal})=>(await api.get(root+path,{signal})).data.data as T,...queryPolicy});
}
export function PackageWorkspace(){return <Shell title="My lesson packages" role="student"><div className={styles.workspace}><Learner/></div></Shell>}
function Learner(){
  const fx=useDisplayCurrency(),options=useData<{offers:Offer[]}>("offers/?display_currency="+encodeURIComponent(fx.value||""));
  const [filter,filterBy]=useState("all"),[search,find]=useState(""),[selection,select]=useState<{o:Offer;n:number;key:string}|null>(null);
  const [page,setPage]=useState(1);
  const list=useData<{purchases:Purchase[];counts:Record<string,number>}>("purchases/?"+new URLSearchParams({status:filter,search,page:String(page)}));
  const [detail,open]=useState(""),[busy,wait]=useState(false),[error,fail]=useState<unknown>(),lock=useRef(false);
  const qc=useQueryClient();
  const preferred=typeof window!=="undefined"?new URLSearchParams(window.location.search).get("offer"):null;
  const offers=options.data?.offers.filter(o=>!preferred||o.offer===preferred);
  async function quote(){
    if(!selection||lock.current)return;
    lock.current=true;wait(true);fail(undefined);
    try{const {o,n,key}=selection;
      const p=(await api.post(root+"purchases/",{offer:o.offer,version:o.version,quantity:n,request:key})).data.data as Purchase;
      await qc.invalidateQueries({queryKey:["lesson-packages"]});open(p.reference);select(null);
    }catch(e){fail(e)}finally{lock.current=false;wait(false)}
  }
  const purchases=list.data?.purchases??[];
  return <><p>{notice}</p><Link className="btn-base border" href="/language-learning/subscriptions"><CalendarDays size={16}/> My teacher subscriptions</Link><section className={panel}><h2 className="text-xl font-semibold">Package history</h2>
    <label>Search by teacher (Optional)<input className={input} maxLength={80} value={search} onChange={e=>{find(e.target.value);setPage(1)}}/></label>
    <div className="flex flex-wrap gap-2">{["all","quoted","confirmed","failed"].map(k=><button key={k} onClick={()=>{filterBy(k);setPage(1)}} aria-pressed={filter===k} className="btn-base border">{k==="all"?"All":label(k)} ({list.data?.counts[k]??"…"})</button>)}</div>
    {list.isError?<Failure error={list.error} retry={list.refetch}/>:list.isPending?<p role="status">Loading history...</p>:<>
    {purchases.map(p=><p key={p.reference}><button className="btn-base border" onClick={()=>open(p.reference)}><Receipt size={16}/>{p.terms.teacher} · {p.quantity} {p.quantity===1?"lesson":"lessons"} · {label(p.status)} · {money(p.total,p.terms.currency)} · {new Date(p.created).toLocaleDateString(undefined,{timeZone:p.zone})}</button></p>)}
    {!purchases.length&&<p>No packages match this view.</p>}
    {page>1&&<button className="btn-base border" onClick={()=>setPage(page-1)}>Previous</button>}{(list.data?.counts[filter]??0)>page*20&&<button className="btn-base border" onClick={()=>setPage(page+1)}>Next</button>}</>}
    {detail&&<PackageDetail key={detail} id={detail} close={()=>open("")}/>}</section>
    <section className={panel}><h2 className="text-xl font-semibold">Regular lesson options</h2>
    {options.isError?<Failure error={options.error} retry={options.refetch}/>:options.isPending?<p role="status">Loading offers...</p>:!offers?.length?<p>No approved package options are available for this selection.</p>:offers.map(o=><div key={o.offer} className="space-y-3"><h3>{o.teacher} · {o.language_name}</h3><p><Clock className="inline" size={15}/> {o.minutes} minutes per lesson · Choose from available teaching times</p>
    {o.monthly.length>0&&<Link className="btn-base border" href={"/language-learning/subscriptions?offer="+o.offer}>Explore monthly teacher plans</Link>}<div className={styles.options}>{o.options.map(q=><article className={item} key={q.quantity}><Layers size={18}/><h4>{q.quantity} {q.quantity===1?"lesson":"lessons"}</h4><strong>{money(q.total,o.currency)}</strong>
    {q.display&&fx.value&&<p>Approximately {money(q.display,fx.value)}</p>}<p>{money(o.unit,o.currency)} per lesson</p><p>{o.validity_days}-day demonstration validity</p><button className={button} onClick={()=>{select({o,n:q.quantity,key:crypto.randomUUID()});fail(undefined)}}>Review option</button></article>)}</div></div>)}</section>
    {selection&&<section className={panel} aria-label="Checkout preview"><h2>Checkout preview</h2><p>{selection.o.teacher} · {selection.n} × {money(selection.o.unit,selection.o.currency)} = <strong>{money(selection.o.options.find(q=>q.quantity===selection.n)!.total,selection.o.currency)}</strong></p><p>A quote does not grant lesson credits.</p><button className={button} disabled={busy} onClick={quote}>{busy?"Saving quote...":"Save demonstration quote"}</button>{!!error&&<Failure error={error}/>}</section>}</>;
}
export type Agreement=Summary&{scheduled:number;avatar:string;funded:boolean;abandoned_at:string|null;allow_next_terms:boolean;restriction:string|null;zone:string;offer:string;renew:boolean;previous:number;future_revision:number;future_quantity:number;renewal_available:boolean;
 history:(Purchase&{number:number;starts:string;ends:string})[];instructions:{quantity:number;renew:boolean;at:string;version__number:number}[]};
export function PackageDetail({id,close}:{id:string;close:()=>void}){
  const q=useData<Purchase>("purchases/"+id+"/"),p=q.data;
  return <section className={item}><h3>{p?.source==="cycle"?"Subscription cycle details":"Package details"}</h3>{q.isError?<Failure error={q.error} retry={q.refetch}/>:!p?<p>Loading package...</p>:<>
    <p>{p.terms.teacher} · {languageName(p.terms.language)} · {p.terms.minutes} minutes</p><p>{p.quantity} {p.quantity===1?"lesson":"lessons"} · {money(p.total,p.terms.currency)} · {label(p.status)}</p>
    <p>Reference: {p.reference}</p><p>Quoted {stamp(p.created,p.zone)} · {p.zone}{p.valid_until&&" · Valid until "+stamp(p.valid_until,p.zone)}</p>
    <p>{p.balance.available} available · {p.balance.reserved} reserved · {p.balance.consumed} consumed{p.balance.restricted>0&&" · "+p.balance.restricted+" restricted"}</p><progress className={styles.progress} aria-label="Credits consumed" value={p.balance.consumed} max={p.quantity}/>
    {p.restriction&&<p role="status">{p.restriction}</p>}
    {p.balance.available>0&&!p.restriction&&<Schedule id={id}/>}
    <h4>Scheduled lessons</h4>{p.lessons?.length?p.lessons.map(l=><LessonRow key={l.id} lesson={l}/>):<p>No lessons scheduled.</p>}
    <h4>Confirmation history</h4><p>{p.decision_at?label(p.status)+" · "+new Date(p.decision_at).toLocaleString(undefined,{timeZone:p.zone})+" · "+p.zone:"No confirmation decision."}</p><h4>Credit history</h4>{p.events?.length?p.events.map(e=><p key={e.at}>{e.units} · {e.kind} · {new Date(e.at).toLocaleString(undefined,{timeZone:p.zone})} · {p.zone}</p>):<p>No credits have been issued.</p>}
    </>}<button onClick={close} className="btn-base border">Close details</button></section>
}
export function TeacherPackages(){return <Shell title="Regular lesson offers" role="instructor"><div className={styles.workspace}><Teacher/></div></Shell>}
export function Schedule({id}:{id:string}){
  const q=useData<{starts:string[];zone:string}>("purchases/"+id+"/times/"),qc=useQueryClient();
  const [start,choose]=useState(""),[busy,wait]=useState(false),[err,fail]=useState<unknown>();
  const request=useRef({start:"",key:""}),zone=q.data?.zone||"UTC";
  return <form className={panel} onSubmit={async e=>{e.preventDefault();if(busy||!start)return;
    if(request.current.start!==start)request.current={start,key:crypto.randomUUID()};
    wait(true);fail(undefined);try{await api.post(root+"purchases/"+id+"/times/",{start,request:request.current.key});
    choose("");request.current={start:"",key:""};await qc.invalidateQueries({queryKey:["lesson-packages"]});}catch(ex){fail(ex)}finally{wait(false)}}}>
    <h4>Schedule next lesson</h4>{q.isPending?<p>Checking availability...</p>:q.isError?<Failure error={q.error} retry={q.refetch}/>:q.data?.starts.length?<><RequiredFieldsKey/><label>Available time ({zone}) <FieldMark required/><select className={input} required value={start} onChange={e=>choose(e.target.value)}><option value="">Select a date and time</option>{q.data.starts.map(s=><option key={s} value={s}>{new Date(s).toLocaleString(undefined,{timeZone:zone})}</option>)}</select></label><button className={button} disabled={busy}>Reserve one credit</button></>:<p>No eligible lesson times are available.</p>}{!!err&&<Failure error={err}/>}</form>
}
function ReplacementTime({id,value,choose}:{id:string;value:string;choose:(s:string)=>void}){
  const q=useData<{starts:string[];zone:string}>("lessons/"+id+"/changes/");
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  return <label>Replacement start ({q.data?.zone??"UTC"}) <FieldMark required/><select className={input} required value={value} onChange={e=>choose(e.target.value)}><option value="">{q.isPending?"Loading available times...":q.data?.starts.length?"Choose a time":"No available times"}</option>{q.data?.starts.map(v=><option key={v} value={v}>{new Date(v).toLocaleString(undefined,{timeZone:q.data.zone})}</option>)}</select></label>;
}
function LessonRow({lesson:l,teacher=false}:{lesson:Lesson;teacher?:boolean}){
  const qc=useQueryClient(),[action,set]=useState(""),[start,time]=useState(""),[reason,note]=useState(""),[err,fail]=useState<unknown>(),[busy,wait]=useState(false);
  const [urgent,setUrgent]=useState(false);
  const key=useRef({payload:"",key:""});
  async function send(kind:string){
    if(busy)return;wait(true);fail(undefined);
    try{const data={action:kind,...(kind==="propose"?{start:new Date(start).toISOString()}:{}),...(kind==="cancel"||kind==="propose"?{reason}:{}),...(kind==="cancel"&&teacher?{urgent}:{}),...(["accept","decline"].includes(kind)?{proposal:l.proposal?.id}:{})};
      const payload=JSON.stringify(data);if(key.current.payload!==payload)key.current={payload,key:crypto.randomUUID()};
      await api.post(root+"lessons/"+l.id+"/changes/",{...data,request:key.current.key});set("");await qc.invalidateQueries({queryKey:["lesson-packages"]});
    }catch(ex){fail(ex)}finally{wait(false)}
  }
  return <article className={styles.lesson}><header><div><strong>{teacher?l.learner:l.teacher}</strong><p>{languageName(l.language)} · {l.lesson_type} · {l.minutes} minutes</p></div><span className={styles.badge}>{l.status}</span></header><p><CalendarDays size={16}/> {stamp(l.start,l.zone)} · {l.zone}</p><small>Lesson {l.id.slice(0,8).toUpperCase()}{l.status==="cancelled"&&l.changes.some(c=>c.kind==="cancel")&&" · Cancelled "+stamp(l.changes.find(c=>c.kind==="cancel")!.at,l.zone)}</small>
    {l.unresolved&&<p>Reservation retained pending review.</p>}
    {l.review_required&&<p>Delivery evidence has changed. Authorized review is required; no credit has been reversed.</p>}
    {l.can_change&&<>{l.proposal?<p>Proposed: {new Date(l.proposal.start).toLocaleString(undefined,{timeZone:l.zone})} {l.proposal.mine?" · Awaiting response":<><button className="btn-base border" disabled={busy} onClick={()=>send("accept")}>Accept</button><button className="btn-base border" disabled={busy} onClick={()=>send("decline")}>Decline</button></>}</p>:<button className="btn-base border" onClick={()=>set("propose")}>Propose another time</button>} <button className="btn-base border" onClick={()=>set("cancel")}>Cancel lesson</button></>}
    {action&&<form onSubmit={e=>{e.preventDefault();void send(action)}}><RequiredFieldsKey/>{action==="propose"&&<ReplacementTime id={l.id} value={start} choose={time}/>} 
    <label>Reason <FieldMark required={action==="cancel"&&teacher}/><input className={input} required={action==="cancel"&&teacher} maxLength={500} value={reason} onChange={e=>note(e.target.value)}/></label>
    {teacher&&action==="cancel"&&<label><input type="checkbox" checked={urgent} onChange={e=>setUrgent(e.target.checked)}/> Urgent cancellation inside the notice period</label>}
    <button className={button} disabled={busy}>{action==="cancel"?"Confirm cancellation":"Send proposal"}</button> <button type="button" className="btn-base border" onClick={()=>set("")}>Keep lesson</button></form>}
    {!!err&&<Failure error={err}/>}<details><summary>Lesson history</summary>{l.changes.map(c=><p key={c.at}>{({confirmed:"Lesson confirmed",cancel:"Cancelled",accept:"New time accepted",decline:"Proposal declined",propose:"New time proposed"}[c.kind]??c.kind)} · {stamp(c.at,l.zone)} · {l.zone}</p>)}</details></article>
}
type Summary={reference:string;learner:string;teacher:string;quantity:number;language:string;status:string;starts:string;ends:string};
type Teaching={subscriptions:Summary[];offers:TeacherRow[];counts:{published:number;upcoming:number;completed:number;packages:number;subscriptions:number};packages:{learner:string;language:string;quantity:number;started:string}[]};
function Teacher(){
  const [funding,setFunding]=useState("all"),[section,sectionTo]=useState("offers"),[status,filter]=useState("all"),[search,find]=useState(""),[page,paginate]=useState(1),[sort,order]=useState("latest"),[published,onlyPublished]=useState(false);
  const q=useData<Teaching>("teaching/?page="+(section==="packages"?page:1));
  const lessons=useData<{lessons:Lesson[];count:number}>("lessons/?"+new URLSearchParams({page:String(page),status:section==="lessons"?status:"all",funding,search,sort}));
  function go(dest:string,subset="all"){setFunding("all");sectionTo(dest);filter(subset);onlyPublished(subset==="published");find("");paginate(1)}
  const stats=[["Published teaching offers",q.data?.counts.published,BookOpen,"offers","published"],["Upcoming regular lessons",q.data?.counts.upcoming,CalendarDays,"lessons","upcoming"],["Active lesson packages",q.data?.counts.packages,Layers,"packages","all"],["Completed regular lessons",q.data?.counts.completed,CheckCircle,"lessons","completed"],["Active subscriptions",q.data?.counts.subscriptions,Users,"subscriptions","active"]] as const;
  return <><p>{notice}</p><div className={styles.stats}>{stats.map(([name,n,Icon,d,s])=><button key={name} onClick={()=>go(d,s)}><Icon size={19}/><strong>{n??"…"}</strong><span>{name}</span></button>)}</div>
    <nav className={styles.tabs} aria-label="Teaching records">{[["offers","Teaching offers"],["lessons","Regular lessons"],["packages","Lesson packages"],["subscriptions","Subscriptions"]].map(([k,v])=><button key={k} aria-pressed={section===k} onClick={()=>go(k)}>{v}</button>)}</nav>
    {section==="offers"&&(q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?<p role="status">Loading offers...</p>:<>{q.data.offers.filter(o=>!published||o.eligible&&o.offer_state==="published").map(o=><Edit key={o.offer+":"+o.config?.version} row={o} saved={()=>q.refetch()}/>)}{!q.data.offers.some(o=>!published||o.eligible&&o.offer_state==="published")&&<p>No matching teaching offers.</p>}</>)}
    {section==="packages"&&<section className={panel}><h2><Users size={18}/> Active lesson packages</h2>{q.isError?<Failure error={q.error}/>:!q.data?<p>Loading packages...</p>:!q.data.packages.length?<p>No active packages.</p>:q.data.packages.map((p,i)=><div key={i} className={styles.line}><strong>{p.learner}</strong><span>{p.language} · {p.quantity} lessons</span></div>)}</section>}
    {section==="subscriptions"&&<section className={panel}><h2>Teacher subscriptions</h2><button className="btn-base border" onClick={()=>{go("lessons");setFunding("cycle")}}>View subscription lessons</button>{q.isError?<Failure error={q.error}/>:!q.data?<p>Loading subscriptions...</p>:<>{!q.data.subscriptions.some(a=>status!=="active"||a.status==="Active")&&<p>No matching subscriptions.</p>}{q.data.subscriptions.filter(a=>status!=="active"||a.status==="Active").map(a=><article className={item} key={a.reference}><strong>{a.learner}</strong><p>{a.language} · {a.quantity} lessons per month · {a.status}</p></article>)}</>}</section>}
    {section==="lessons"&&<section className={panel}><h2><ClipboardList size={18}/> Regular lessons</h2><div className={styles.fields}><label>Search learners (Optional)<input className={input} value={search} maxLength={80} onChange={e=>{find(e.target.value);paginate(1)}}/></label><label>Lesson status<select className={input} value={status} onChange={e=>{filter(e.target.value);paginate(1)}}>{["all","upcoming","completed","cancelled","rescheduling"].map(k=><option key={k} value={k}>{k[0].toUpperCase()+k.slice(1)}</option>)}</select></label><label>Lesson funding<select className={input} value={funding} onChange={e=>{setFunding(e.target.value);paginate(1)}}><option value="all">All lesson sources</option><option value="cycle">Teacher subscription</option><option value="package">Single lesson or package</option></select></label><label>Sort by<select className={input} value={sort} onChange={e=>{order(e.target.value);paginate(1)}}><option value="latest">Latest first</option><option value="earliest">Earliest first</option></select></label></div>
    {lessons.isError?<Failure error={lessons.error} retry={lessons.refetch}/>:!lessons.data?<p>Loading lessons...</p>:lessons.data.lessons.length?lessons.data.lessons.map(l=><LessonRow teacher key={l.id} lesson={l}/>):<p>No lessons match this view.</p>}</section>}
    {(section==="lessons"||section==="packages")&&<nav aria-label="Record pages">{page>1&&<button onClick={()=>paginate(page-1)}>Previous</button>}{(section==="lessons"?lessons.data?.count??0:q.data?.counts.packages??0)>page*20&&<button onClick={()=>paginate(page+1)}>Next</button>}</nav>}</>;
}
function Edit({row:o,saved}:{row:TeacherRow;saved:()=>void}){
  const [unit,price]=useState(o.config?Number(o.config.unit).toFixed(new Intl.NumberFormat("en",{style:"currency",currency:o.currency}).resolvedOptions().maximumFractionDigits):""),[minutes,duration]=useState(String(o.config?.minutes??""));
  const [monthly,setMonthly]=useState(o.config?.monthly.map(m=>m.quantity)??[]);
  const [sizes,choose]=useState(o.config?.options.map(q=>q.quantity)??[]),[busy,wait]=useState(false),[err,fail]=useState<unknown>();
  return <form className={styles.offer} onSubmit={async e=>{e.preventDefault();if(busy)return;wait(true);fail(undefined);
    try{await api.put(root+"teaching/"+o.offer+"/",{previous:o.config?.version??0,unit,minutes:Number(minutes),quantities:sizes,monthly});saved()}catch(ex){fail(ex)}finally{wait(false)}}}>
    <header><h2><BookOpen size={20}/> {o.language} regular lessons</h2><span className={styles.badge}>{o.offer_state}</span></header><p>{o.teacher}</p>{o.approved_terms&&<section className={styles.revision}><h3>Published terms · Revision {o.last_approved}</h3><strong>{money(o.approved_terms.unit,o.approved_terms.currency)} per lesson</strong><span>{o.approved_terms.minutes} minutes</span></section>}{o.config&&!o.approved?<section className={styles.pending}><h3>Pending edits · Revision {o.config.version}</h3><strong>{money(o.config.unit,o.config.currency)} per lesson</strong><span>{o.config.minutes} minutes · Not available at checkout</span></section>:<p>{o.approved?"Approved demonstration revision "+o.config?.version:"No regular terms configured."}</p>}{!o.eligible&&<p>This teaching offer is unavailable.</p>}<RequiredFieldsKey/><div className={styles.fields}>
    <label>Price per lesson ({o.currency}) <FieldMark required/><input className={input} type="number" min={o.currency==="GNF"?1:0.01} step={o.currency==="GNF"?1:0.01} required value={unit} onChange={e=>price(e.target.value)}/></label>
    <label>Duration (minutes) <FieldMark required/><input className={input} type="number" min={5} max={120} required value={minutes} onChange={e=>duration(e.target.value)}/></label>
    </div><fieldset><legend>Available packages (Optional)</legend><div className={styles.options}>{[1,4,8,12].map(n=><label key={n} className={styles.choice} data-selected={sizes.includes(n)}><input type="checkbox" checked={sizes.includes(n)} onChange={e=>choose(e.target.checked?[...sizes,n]:sizes.filter(x=>x!==n))}/><strong>{n} {n===1?"lesson":"lessons"}</strong><b>{unit&&Number(unit)>0?money(String(n*Number(unit)),o.currency):"—"}</b><small>{Number(minutes)>0?n*Number(minutes)+" minutes total":"Duration not set"}</small></label>)}</div></fieldset>
    <fieldset><legend>Monthly subscription plans (Optional)</legend><div className={styles.options}>{[4,8,12,16].map(n=><label key={n} className={styles.choice} data-selected={monthly.includes(n)}><input type="checkbox" checked={monthly.includes(n)} onChange={e=>setMonthly(e.target.checked?[...monthly,n]:monthly.filter(x=>x!==n))}/><strong>{n} lessons per month</strong><b>{unit&&Number(unit)>0?money(String(n*Number(unit)),o.currency):"Not priced"}</b><small>{n*Number(minutes)} minutes per month</small></label>)}</div></fieldset>
    <button className={button} disabled={busy||!o.eligible}>Save for approval</button>{!!err&&<Failure error={err}/>}</form>;
}
