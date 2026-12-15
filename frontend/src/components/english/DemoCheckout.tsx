"use client";
import {FieldMark,RequiredFieldsKey} from "@/components/shared/FieldMark";
import {WalletCards} from "lucide-react";
import {useRef,useState} from "react";
import {useQuery,useQueryClient} from "@tanstack/react-query";
import api,{getAuthCsrfHeader} from "@/lib/api/client";
import {friendlyError} from "@/lib/api/friendly-error";
import {useAuthStore} from "@/stores/auth.store";
import {Failure,button,queryPolicy,money} from "./Shell";

type Quote={quote:string;status:string;snapshot:{teacher:string;original:string;original_currency:string;total:string;currency:string;source:string|null}};
type Demo={offers:{id:string;display_name:string;price:string;currency_id:string}[];history:Quote[]};
const path="/english/local-commerce/";
export function DemoCheckout(){
 const me=useAuthStore(s=>s.user?.id),qc=useQueryClient(),key=["lesson-commercial-demo",me];
 const [open,setOpen]=useState(false),[offer,setOffer]=useState(""),[currency,setCurrency]=useState("USD"),[busy,setBusy]=useState(false),[error,tell]=useState("");
 const lock=useRef(false),attempt=useRef({input:"",id:""});
 const q=useQuery({queryKey:key,queryFn:async({signal})=>(await api.get(path,{signal})).data.data as Demo,enabled:open&&!!me,...queryPolicy});
 async function act(payload:Record<string,string>,method:"post"|"put"){
   if(lock.current)return;
   lock.current=true;setBusy(true);tell("");
   const input=JSON.stringify(payload);
   if(input!==attempt.current.input)attempt.current={input,id:crypto.randomUUID()};
   try{await api[method](path,{...payload,request_id:attempt.current.id},{headers:getAuthCsrfHeader()});
     await qc.invalidateQueries({queryKey:key});attempt.current.input="";
   }catch(e){tell(friendlyError(e).message);}finally{lock.current=false;setBusy(false);}
 }
 return <details id="commercial-demo" onToggle={e=>setOpen(e.currentTarget.open)}><summary className="cursor-pointer py-2 font-semibold"><WalletCards aria-hidden size={17} className="mr-2 inline text-primary"/>Local payment simulation</summary>
 <p>No money moves and no lesson is booked.</p>
 {q.isError?<Failure error={q.error} retry={q.refetch}/>:q.data&&<><fieldset disabled={busy} className="my-3 flex flex-wrap items-end gap-3">
 <RequiredFieldsKey/><label>Demo offer<FieldMark required/><select aria-required="true" className="input block" value={offer} onChange={e=>setOffer(e.target.value)}><option value="">Select a published offer</option>{q.data.offers.map(o=><option key={o.id} value={o.id}>{o.display_name} · {money(o.price,o.currency_id)}{o.currency_id==="USD"&&" USD"}</option>)}</select></label>
 <label>Simulation currency<FieldMark required/><select aria-required="true" className="input block" value={currency} onChange={e=>setCurrency(e.target.value)}><option>USD</option><option>GNF</option></select></label>
 <button className={button} disabled={!offer} onClick={()=>act({offer,currency},"post")}>Create demo quote</button></fieldset>
 {q.data.history.map(r=><article key={r.quote} className="border-t py-3"><strong>{r.snapshot.teacher}</strong><p>{money(r.snapshot.original,r.snapshot.original_currency)}{r.snapshot.original_currency==="USD"&&" USD"} · Simulated total {r.snapshot.total} {r.snapshot.currency} · {r.status}</p>
 {r.status==="quoted"&&<div className="flex gap-3">{["success","failure"].map(outcome=><button className={button} disabled={busy} key={outcome} onClick={()=>act({quote:r.quote,outcome},"put")}>Simulate {outcome}</button>)}</div>}</article>)}</>}
 <p role="status">{busy?"Saving simulation...":error}</p></details>;
}
