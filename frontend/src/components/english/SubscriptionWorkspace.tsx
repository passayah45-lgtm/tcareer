"use client";
import {useRef,useState} from "react";
import Image from "next/image";
import {useDisplayCurrency} from "./DisplayCurrency";
import Link from "next/link";
import {useQueryClient} from "@tanstack/react-query";
import {CalendarDays,BookOpen,Clock,Layers,ArrowLeft,ArrowRight,Copy,Check} from "lucide-react";
import api from "@/lib/api/client";
import {Shell,Failure,button,money} from "./Shell";
import {useData,PackageDetail,Schedule,type Offer,type Agreement} from "./PackageWorkspace";
import s from "./PackageWorkspace.module.css";

const day=(v:string,z:string,exact=false)=>new Intl.DateTimeFormat(undefined,{timeZone:z,dateStyle:"medium",...(exact?{timeStyle:"long" as const}:{})}).format(new Date(v));
const period=(a:Agreement)=>day(a.starts,a.zone)+" – "+day(a.ends,a.zone)+" · "+a.zone;
const awaiting=(a:Agreement)=>a.status==="Awaiting confirmation";
const ended=(a:Agreement)=>["Ended","Renewal window ended","Confirmation window ended","Unsuccessful cycle","Abandoned"].includes(a.status);
type Review={kind:"start"|"terms";offer:Offer;quantity:number;renew:boolean;a?:Agreement}|{kind:"stop"|"abandon";a:Agreement};
type Panel="overview"|"schedule"|"terms"|"credits";
export function SubscriptionWorkspace(){return <Shell title="My teacher subscriptions" role="student"><div className={s.workspace}><Dashboard/></div></Shell>}

function Dashboard(){
 const fx=useDisplayCurrency();
 const list=useData<{subscriptions:Agreement[]}>("subscriptions/"),catalog=useData<{offers:Offer[]}>("offers/?display_currency="+encodeURIComponent(fx.value||"")),qc=useQueryClient();
 const [tab,filter]=useState("Active"),[id,open]=useState(""),[panel,setPanel]=useState<Panel>("overview");
 const [plan,pick]=useState(""),[renew,consent]=useState(false),[review,setReview]=useState<Review|null>(null);
 const [busy,wait]=useState(false),[err,fail]=useState<unknown>(),[notice,say]=useState(""),[copied,copy]=useState(false);
 const key=useRef({body:"",key:""}),lock=useRef(false);
 const all=list.data?.subscriptions??[],offers=catalog.data?.offers??[],a=all.find(x=>x.reference===id);
 const active=all.filter(x=>x.status==="Active"),pending=all.filter(awaiting);
 const credit=(x:Agreement)=>x.history.reduce((v,h)=>v+h.balance.available,0);
 const stats=[["Active subscriptions",active.length,"Active",Layers],["Available lesson credits",all.reduce((v,x)=>v+credit(x),0),"Available credits",BookOpen],
   ["Scheduled lessons",all.reduce((v,x)=>v+x.scheduled,0),"Scheduled",CalendarDays],["Pending subscription requests",pending.length,"Pending",Clock]] as const;
 const rows=all.filter(x=>tab==="Active"?x.status==="Active":tab==="Pending"?awaiting(x):tab==="Ended"?ended(x):tab==="Scheduled"?x.scheduled>0:tab==="Available credits"?credit(x)>0:true);
 function navigate(t:string,ref="",p:Panel="overview"){filter(t);open(ref);setPanel(p);setReview(null);pick("");consent(false);fail(undefined);copy(false);requestAnimationFrame(()=>document.getElementById("subscription-heading")?.focus())}
 function show(x:Agreement,p:Panel="overview"){navigate(tab,x.reference,p)}
 function confirm(v:Review){setReview(v);fail(undefined);requestAnimationFrame(()=>document.getElementById("subscription-heading")?.focus())}
 async function submit(){
   if(!review||lock.current)return;lock.current=true;wait(true);fail(undefined);
   const v=review,target=v.kind==="start"?"subscriptions/":"subscriptions/"+v.a!.reference+(v.kind==="abandon"?"/abandon/":"/preference/");
   const body=v.kind==="abandon"?{}:v.kind==="stop"?{quantity:v.a.future_quantity,version:v.a.future_revision,renew:false,previous:v.a.previous}:
     "offer" in v?{version:v.offer.version,quantity:v.quantity,renew:v.renew,...(v.kind==="start"?{offer:v.offer.offer}:{previous:v.a!.previous})}:{};
   const fingerprint=JSON.stringify([target,body]);if(key.current.body!==fingerprint)key.current={body:fingerprint,key:crypto.randomUUID()};
   try{const saved=(await api.post("/local-packages/"+target,v.kind==="abandon"?{}:{...body,request:key.current.key})).data.data as Agreement;
     await qc.invalidateQueries({queryKey:["lesson-packages"]});navigate(awaiting(saved)?"Pending":ended(saved)?"Ended":"Active",saved.reference);
     say(v.kind==="start"?"Checkout request ready. No payment or credits issued.":v.kind==="abandon"?"Checkout abandoned. Its history is retained.":v.kind==="stop"?"Future renewal stopped. Current lessons are unchanged.":"Next-cycle terms saved. Current lessons are unchanged.");key.current={body:"",key:""};
   }catch(e){fail(e);await qc.invalidateQueries({queryKey:["lesson-packages"]})}finally{lock.current=false;wait(false)}
 }
 function planner(o:Offer,managed?:Agreement){
   const selected=o.monthly.find(m=>plan===o.offer+":"+m.quantity);
   return <section key={o.offer} className={s.product}><h3>{o.teacher} · {o.language_name}</h3><p>{money(o.unit,o.currency)} per lesson · {o.minutes} minutes</p>
     <div className={s.planGrid} role="group" aria-label="Monthly lesson quantity">{o.monthly.map(m=><button type="button" key={m.quantity} aria-pressed={selected===m} onClick={()=>{pick(o.offer+":"+m.quantity);consent(false)}}><span>{m.quantity} lessons per month</span><strong>{money(m.total,o.currency)}</strong><small>{o.minutes*m.quantity} teaching minutes</small>{m.display&&fx.value&&<small>Approx. {money(m.display,fx.value)}</small>}{selected===m&&<Check size={16} aria-label="Selected"/>}</button>)}</div>
     {selected&&<div className={s.checkout}><strong>{selected.quantity} lessons · {money(selected.total,o.currency)} per cycle</strong>{!managed&&<label><input type="checkbox" checked={renew} onChange={e=>consent(e.target.checked)}/> Allow future demonstration renewal (Optional)</label>}
     <button className={button} onClick={()=>confirm({kind:managed?"terms":"start",a:managed,offer:o,quantity:selected.quantity,renew:managed?true:renew})}>{managed?"Review next-cycle change":"Review checkout"} <ArrowRight size={16}/></button></div>}</section>
 }
 function manage(x:Agreement){const o=offers.find(o=>o.offer===x.offer);return <section><h3>Next-cycle terms</h3><p>{x.renew?"Renewal enabled":"Renewal off"} · Cycle ends {day(x.ends,x.zone)}</p>
   {x.renew&&<><p>{x.future_quantity} lessons · Accepted revision {x.future_revision}</p><button className="btn-base border" onClick={()=>confirm({kind:"stop",a:x})}>Stop future renewal</button></>}
   {x.allow_next_terms&&o?planner(o,x):<p>{x.restriction??"No approved plan is currently available for renewal."}</p>}</section>}
 if(list.isError)return <Failure error={list.error} retry={list.refetch}/>;if(!list.data)return <p role="status">Loading subscriptions...</p>;
 return <><p className={s.demo}>Local demonstration · No real payments</p><p role="status">{notice}</p>
 {review?<section className={s.detail}><h2 id="subscription-heading" tabIndex={-1}>{review.kind==="abandon"?"Abandon this checkout?":review.kind==="stop"?"Stop future renewal?":review.kind==="terms"?"Review next-cycle change":"Review checkout"}</h2>
 {"offer" in review?<><h3>{review.offer.teacher} · {review.offer.language_name}</h3><dl className={s.facts}><div><dt>Monthly lessons</dt><dd>{review.quantity} × {review.offer.minutes} minutes</dd></div><div><dt>Monthly total</dt><dd>{money(review.offer.monthly.find(x=>x.quantity===review.quantity)!.total,review.offer.currency)}</dd></div><div><dt>Future renewal</dt><dd>{review.renew?"Enabled on these terms":"Off"}</dd></div></dl><p>{review.kind==="start"?"Confirmation is required before credits can be issued. No times are reserved.":"Only the next eligible cycle changes. No current credits or lessons are modified."}</p></>:<p>{review.kind==="abandon"?"No credits have been issued. This request will remain in your history.":"Your current cycle, credits and scheduled lessons remain unchanged."}</p>}
 <div className={s.actions}><button className={button} disabled={busy} onClick={submit}>{busy?"Saving...":review.kind==="start"?"Confirm checkout request":review.kind==="terms"?"Confirm next-cycle terms":review.kind==="stop"?"Confirm stop renewal":"Confirm abandonment"}</button><button className="btn-base border" disabled={busy} onClick={()=>{setReview(null);fail(undefined)}}>Back</button></div>{!!err&&<><Failure error={err}/>{active.filter(x=>"offer" in review&&x.offer===review.offer.offer).map(x=><button key={x.reference} onClick={()=>show(x)}>Manage existing subscription</button>)}</>}</section>
 :a?<section className={s.detail}><button className="btn-base border" onClick={()=>navigate(tab)}><ArrowLeft size={16}/> Back to subscriptions</button><header><div><h2 id="subscription-heading" tabIndex={-1}>{a.teacher} · {a.language}</h2><p>{period(a)}</p></div><span className={s.badge}>{a.status}</span></header>
 <nav className={s.tabs} aria-label="Subscription details">{([["overview","Current cycle"],["schedule","Schedule lessons"],["terms","Plan and renewal"],["credits","History and references"]] as const).filter(([k])=>k==="overview"||k==="credits"||a.funded&&(k!=="schedule"||credit(a)>0||a.scheduled>0)&&(k!=="terms"||!ended(a))).map(([k,v])=><button key={k} aria-pressed={panel===k} onClick={()=>setPanel(k)}>{v}</button>)}</nav>
 {panel==="overview"&&<><Balance a={a}/>{awaiting(a)?<><p>Awaiting authorized confirmation. No credits allocated, no real payment, and no scheduling yet.</p><button className="btn-base border" onClick={()=>confirm({kind:"abandon",a})}>Abandon checkout</button></>:a.funded&&<p>Renewal {a.renew?"enabled":"off"}</p>}</>}
 {panel==="schedule"&&a.funded&&<>{a.scheduled>0?<PackageDetail id={a.history[0].reference} close={()=>setPanel("overview")}/>:<Schedule id={a.history[0].reference}/>}</>}
 {panel==="terms"&&a.funded&&manage(a)}
 {panel==="credits"&&<><h3>Purchase and credit history</h3>{a.history.map(h=><details key={h.reference}><summary>Cycle {h.number} · {money(h.total,h.terms.currency)} · {h.status==="quoted"?(a.abandoned_at?"Abandoned":"Not confirmed"):h.status}</summary><p>{day(h.starts,a.zone,true)} to {day(h.ends,a.zone,true)}</p><PackageDetail id={h.reference} close={()=>setPanel("overview")}/></details>)}
 <h3>Renewal instructions</h3>{a.instructions.map(i=><p key={i.at}>{day(i.at,a.zone,true)} · {i.quantity} lessons · Renewal {i.renew?"on":"off"}</p>)}{a.abandoned_at&&<p>Abandoned {day(a.abandoned_at,a.zone,true)}</p>}
 <h3>Subscription reference</h3><code>{a.reference}</code> <button className="btn-base border" onClick={async()=>{try{await navigator.clipboard.writeText(a.reference);copy(true)}catch{say("Select the displayed reference to copy it.")}}}><Copy size={15}/>{copied?"Copied":"Copy reference"}</button></>}</section>
 :<><div className={s.stats}>{stats.map(([name,n,t,I])=><button key={name} onClick={()=>navigate(t)}><I size={19}/><strong>{n}</strong><span>{name}</span></button>)}</div>
 <nav className={s.tabs} aria-label="My subscription records">{["Active","Pending","Ended","History","Monthly plans"].map(t=><button key={t} aria-pressed={t===tab} onClick={()=>navigate(t)}>{t}</button>)}</nav>
 <h2 className={s.sectionTitle} id="subscription-heading" tabIndex={-1}>{tab==="Monthly plans"?tab:tab==="History"?"Subscription history":tab==="Pending"?"Pending requests":tab==="Active"?"Active subscriptions":tab}</h2>
 {tab==="Monthly plans"?catalog.isError?<Failure error={catalog.error} retry={catalog.refetch}/>:!catalog.data?<p role="status">Loading plans...</p>:<>{offers.filter(o=>o.monthly.length).map(o=>{const existing=active.find(x=>x.offer===o.offer);return existing?<div key={o.offer} className={s.product}><h3>{o.teacher} · {o.language_name}</h3><p>Your {existing.quantity}-lesson subscription is active.</p><button className={button} onClick={()=>show(existing,"terms")}>Manage existing plan</button></div>:planner(o)})}{!offers.some(o=>o.monthly.length)&&<p>No approved monthly plans are available for checkout.</p>}</>
 :<div className={s.records}>{!rows.length&&<p>No {tab.toLowerCase()} records in this view.</p>}{rows.map(x=><article className={s.record} key={x.reference}><header>{x.avatar?<Image unoptimized referrerPolicy="no-referrer" src={x.avatar} alt="" width={40} height={40}/>:<span className={s.initial} aria-hidden="true">{x.teacher.charAt(0)}</span>}<div><h3>{x.teacher}</h3><p>{x.language} · {x.history[0].terms.minutes}-minute lessons</p></div><span className={s.badge}>{x.status}</span></header>
 <Balance a={x}/>{x.funded?<p>Renewal {x.renew?"on":"off"} · {period(x)}</p>:<p>{awaiting(x)?"No credits issued. Scheduling is unavailable until confirmation.":"No payment or lesson credits."}</p>}
 <div className={s.actions}>{x.status==="Active"&&credit(x)>0&&<button className={button} onClick={()=>show(x,"schedule")}><CalendarDays size={15}/> Schedule lessons</button>}{x.status==="Active"&&<button className="btn-base border" onClick={()=>show(x,"terms")}>Manage renewal</button>}<button className="btn-base border" onClick={()=>show(x,tab==="History"?"credits":"overview")}>{awaiting(x)?"Review request":"View details"} <ArrowRight size={15}/></button></div></article>)}</div>}
 <Link className="btn-base border" href="/language-learning/packages">One-time lesson packages</Link></>}</>
}
function Balance({a}:{a:Agreement}){const h=a.history[0],b=h.balance;return <><p><strong>{h.quantity} lessons per month</strong> · {money(h.total,h.terms.currency)}</p>{a.funded&&<><dl className={s.facts}>{(["available","reserved","consumed","restricted"] as const).map(k=><div key={k}><dt>{k}</dt><dd>{b[k]}</dd></div>)}</dl><progress className={s.progress} aria-label="Credits consumed this cycle" value={b.consumed} max={h.quantity}/></>}</>}
