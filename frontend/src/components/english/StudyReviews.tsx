"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import Link from "next/link";
import {ShieldCheck, Star} from "lucide-react";
import type {OfferQuality, Teacher} from "@/lib/api/english.api";
import ui from "./WorkspaceUI.module.css";
import {useState} from "react";
import {useMutation} from "@tanstack/react-query";
import {useAuthStore} from "@/stores/auth.store";
import api from "@/lib/api/client";
import {Shell,Failure,Pager,button,input,titleCase} from "./Shell";
import {base,box,useData,usePage} from "./StudyData";

type Rating={id:string;stars:number;comment:string;response:string;teacher:string;version:number;visible:boolean;response_visible:boolean;instructor_id:string;demo:boolean;
 events?:{kind:string;evidence:{reason?:string;comment?:string;response?:string};created_at:string}[]};
type Booking={pk:string;instructor_id:string;teacher_name:string};
type Owned={reviews:Rating[];eligible:Booking[];can_moderate?:boolean;appealable?:string[];demo:boolean};
function Action({id,version,actions,refresh}:{id:string;version?:number;actions:string[];refresh:()=>void}){
 const [action,set]=useState(actions[0]),[value,write]=useState("");
 const m=useMutation({mutationFn:()=>api.post(base+"reviews/"+id+"/",{action,text:value,version}),onSuccess:()=>{write("");refresh()}});
 return <form className="space-y-2 mt-3" onSubmit={e=>{e.preventDefault();m.mutate()}}><RequiredFieldsKey/>
 <label>Action<select className={input} value={action} onChange={e=>{set(e.target.value);m.reset()}}>{actions.map(k=><option value={k} key={k}>{({respond:"Respond to review",report:"Report review",appeal:"Appeal decision",publish:"Publish review",hide:"Hide review",publish_reply:"Approve teacher response",reject_reply:"Withhold teacher response",dismiss:"Dismiss report or appeal"} as Record<string,string>)[k]}</option>)}</select></label>
 <label><span>{action==="respond"?"Public response (subject to moderation)":"Private reason"}<FieldMark required={true}/></span><textarea className={input} maxLength={800} required value={value} onChange={e=>write(e.target.value)}/></label><button className={button} disabled={m.isPending||!value.trim()}>Submit {action==="respond"?"response":"decision"}</button>
 {m.isError&&<Failure error={m.error}/>}<span role="status">{m.isSuccess?"Received.":""}</span></form>
}
function WriteReview({b,r,refresh}:{b:Booking;r?:Rating;refresh:()=>void}){
 const [stars,set]=useState(r?.stars??0),[comment,write]=useState(r?.comment??"");
 const m=useMutation({mutationFn:()=>api.put(base+"reviews/booking/"+b.pk+"/",{version:r?.version??0,stars,comment}),onSuccess:refresh});
 return <form className={box} onSubmit={e=>{e.preventDefault();m.mutate()}}><h3>{b.teacher_name}</h3><RequiredFieldsKey/><label><span>Rating<FieldMark required={true}/></span><select required className={input} value={stars||""} onChange={e=>set(Number(e.target.value))}><option value="">Choose a rating</option>{[1,2,3,4,5].map(i=><option key={i} value={i}>{i} of 5</option>)}</select></label><label><span>Your review<FieldMark required={false}/></span><textarea aria-required={false} maxLength={1200} className={input} value={comment} onChange={e=>write(e.target.value)}/></label><button className={button} disabled={m.isPending||!stars}>Submit for moderation</button>
 <p role="status">{m.isSuccess?"Submitted for moderation.":r?(r.visible?"Published":"Awaiting moderation"):""}</p>{r?.response&&<p>Teacher response: {r.response}</p>}{m.isError&&<Failure error={m.error}/>}</form>
}
function OwnedReviews({teacher}:{teacher:boolean}){
 const q=useData<Owned>(base+"reviews/"),d=q.data;
 if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;if(!d)return <p>Loading reviews...</p>;
 return <div className="space-y-4">{d.can_moderate&&<Link className={ui.action} href="/review/english-teacher-ratings"><ShieldCheck size={16} aria-hidden/>Review moderation</Link>}{d.demo&&<p>Local demo reviews do not count toward public teacher ratings.</p>}{teacher?<>{d.reviews.map(r=><article className={box} key={r.id}><h2>{r.stars} of 5</h2><p>{r.comment}</p>{r.response&&<p>Your response: {r.response}</p>}<Action id={r.id} version={r.version} actions={["respond","appeal"]} refresh={q.refetch}/></article>)}{d.appealable?.map(id=><article className={box} key={id}><h3>Previously published review</h3><Action id={id} actions={["appeal"]} refresh={q.refetch}/></article>)}{!d.reviews.length&&!d.appealable?.length&&<p>No moderated reviews yet.</p>}</>:<>{!d.eligible.length&&<p>No completed, verified teacher interactions are eligible for review yet.</p>}{Array.from(new Map(d.eligible.map(b=>[b.instructor_id,b])).values()).map(b=><WriteReview key={b.instructor_id} b={b} r={d.reviews.find(r=>r.instructor_id===b.instructor_id)} refresh={q.refetch}/>)}</>}</div>
}
type QualityDesk={languages:{code:string;name:string}[];code:string;offer:string;public:null|{quality:OfferQuality;rating:Teacher["rating"]}};
function TeacherQuality(){
 const [code,set]=useState("");
 const q=useData<QualityDesk>(base+"reviews/?quality=1"+(code?"&language="+encodeURIComponent(code):""));
 if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
 const d=q.data;if(!d)return <p role="status">Loading teacher feedback...</p>;
 const name=d.languages.find(l=>l.code===d.code)?.name;
 const href=(d.code==="en"?"/language-learning":"/language-learning/languages/"+encodeURIComponent(d.code))+"/teachers/"+d.offer;
 return <div className="space-y-5"><h2 className="font-semibold text-lg">Teaching activity and feedback</h2>
 {d.languages.length>1?<label>Teaching language<select className={input} value={d.code} onChange={e=>set(e.target.value)}>{d.languages.map(l=><option key={l.code} value={l.code}>{l.name}</option>)}</select></label>:<p>{name}</p>}
 {d.public?<><Link className={ui.action} href={href+"#teacher-reviews"}><Star aria-hidden size={17}/>{d.public.rating?d.public.rating.average+" / 5 · "+d.public.rating.count+" published reviews":"No published reviews yet"}</Link>
 <p>{d.public.quality.completed} verified completed {name} {d.public.quality.completed===1?"lesson":"lessons"}</p>
 <Distribution counts={d.public.quality.distribution} href={href}/></>:<p>This teaching offer has no public reputation summary.</p>}
 {d.code==="en"&&<section><h2 className="mb-3 font-semibold">Feedback and responses</h2><OwnedReviews teacher/></section>}</div>
}
export function ReviewDesk({teacher=false}:{teacher?:boolean}){return <Shell role={teacher?"instructor":"student"} title={teacher?"My teacher reviews":"Review your teacher"}>{teacher?<TeacherQuality/>:<OwnedReviews teacher={false}/>}</Shell>}
function Queue(){const [p,set]=useState(1),q=usePage<Rating>(base+"reviews/moderation/?page="+p);
 return q.isError?<Failure error={q.error}/>:!q.data?<p>Loading moderation queue...</p>:<div className="space-y-3">{!q.data.count&&<p>No reviews to moderate.</p>}{q.data.rows.map(r=><article className={box} key={r.id}><h2>{r.teacher} · {r.stars} of 5</h2><p>{r.demo?"Local demo · ":""}{r.visible?"Published":"Not published"}</p><p>{r.comment}</p>{r.response&&<p>Teacher response: {r.response}</p>}<details><summary>Moderation history</summary>{r.events?.map((e,i)=><p key={i}>{titleCase(e.kind)} · {new Date(e.created_at).toLocaleString()} · {e.evidence.reason??e.evidence.comment??e.evidence.response}</p>)}</details>
 <Action id={r.id} version={r.version} actions={["publish","hide","publish_reply","reject_reply","dismiss"]} refresh={q.refetch}/></article>)}<Pager page={p} count={q.data.count} set={set}/></div>}
export function ModerationDesk(){return <Shell title="Teacher review moderation" role="signed-in"><Queue/></Shell>}
function Distribution({counts,href,choose,selected}:{counts:number[];href?:string;choose?:(n:number)=>void;selected?:number}){
 const total=counts.reduce((a,b)=>a+b,0);
 return <ul aria-label="Rating distribution" className="my-3 max-w-md space-y-1">{[5,4,3,2,1].map(n=>{
 const count=counts[n-1],body=<><span>{n} {n===1?"star":"stars"}</span><span aria-hidden className="h-2 bg-muted"><span className="block h-full bg-primary" style={{width:(total?100*count/total:0)+"%"}}/></span><span>{count}</span></>;
 const cls="grid w-full grid-cols-[4rem_1fr_3rem] items-center gap-3 rounded-sm p-1 text-left hover:bg-muted focus-visible:outline-2";
 return <li key={n}>{href?<Link href={href+"?stars="+n+"#teacher-reviews"} className={cls}>{body}</Link>:<button type="button" className={cls} aria-pressed={selected===n} onClick={()=>choose?.(n)}>{body}</button>}</li>})}</ul>
}
export function PublicRatings({id,prefix="/english/",language="English",quality,rating}:{id:string;prefix?:string;language?:string;quality?:OfferQuality;rating?:Teacher["rating"]}){
 const [stars,filter]=useState<number|null>(null),[p,set]=useState(1),user=useAuthStore(s=>s.user);
 const initial=typeof window==="undefined"?0:Number(new URLSearchParams(window.location.search).get("stars"));
 const selected=stars??(Number.isInteger(initial)&&initial>=1&&initial<=5?initial:0);
 const q=usePage<Pick<Rating,"id"|"stars"|"comment"|"response">&{date:string}>(prefix+"teachers/"+id+"/reviews/?page="+p+(selected?"&stars="+selected:""));
 function select(n:number){filter(n);set(1)}
 return <section className="border-t border-border py-5 space-y-3" id="teacher-reviews"><h2 className="font-semibold text-lg">Verified learner reviews</h2>
 {quality&&<><p>{language} · {quality.completed} verified completed {quality.completed===1?"lesson":"lessons"}</p>
 {rating&&<><p className="font-semibold">{rating.average} / 5 · {rating.count} published {rating.count===1?"review":"reviews"}</p>
 <Distribution counts={quality.distribution} choose={select} selected={selected}/></>}</>}
 {selected>0&&<button className={ui.action} onClick={()=>select(0)}>Show all reviews</button>}
 {q.isError?<Failure error={q.error} retry={q.refetch}/>:!q.data?<p role="status">Loading reviews...</p>:<>
 {!q.data.count&&<p>{selected?"No published reviews with this rating.":"No published reviews yet."}</p>}
 {q.data.rows.map(r=><article className={box} key={r.id}><h3 className="font-semibold">{r.stars} of 5</h3><p className="text-sm text-muted-foreground">Verified {language} lesson · <time dateTime={r.date}>{new Date(r.date).toLocaleDateString()}</time></p>{r.comment&&<p>{r.comment}</p>}{r.response&&<p>Teacher response: {r.response}</p>}{user&&quality?.language==="en"&&<details><summary>Report this review</summary><Action id={r.id} actions={["report"]} refresh={q.refetch}/></details>}</article>)}
 <Pager page={p} set={set} count={q.data.count}/></>}</section>
}
