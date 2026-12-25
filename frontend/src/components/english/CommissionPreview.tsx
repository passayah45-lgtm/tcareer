"use client";

import {useState} from "react";
import styles from "./CommissionPreview.module.css";

// This is an estimate only. No form names, API writes or booking authority.
const bands = [[1200,25],[3000,22],[12000,20],[24000,18],[Infinity,15]] as const;
function duration(minutes:number) {
  return Math.floor(minutes/60)+" h "+minutes%60+" min";
}

export function TrialEstimate({price,currency}:{price:string;currency:string}) {
  if(!price.trim()||!Number.isFinite(Number(price))||Number(price)<0||!currency) return null;
  return <Estimate amount={Number(price)} currency={currency} rate={Number(price)===0?0:90} label="Trial"/>;
}

function Estimate({amount,currency,rate,label}:{amount:number;currency:string;rate:number;label:string}){
  const money=(x:number)=>x.toLocaleString("en-US",{maximumFractionDigits:4})+" "+currency;
  return <div className={styles.summary}>
    <div>{label} price<strong>{money(amount)}</strong></div>
    <div>Platform ({rate}%)<strong>{money(amount*rate/100)}</strong></div>
    <div>Instructor gross<strong>{money(amount*(100-rate)/100)}</strong></div>
    <div>Fees / net earnings<strong>{amount===0?"0 / 0 "+currency:"Not confirmed"}</strong></div>
  </div>;
}

export default function CommissionPreview(){
  const [minutes,setMinutes]=useState("");
  const [price,setPrice]=useState("");
  const [trial,setTrial]=useState("none");
  const [trialPrice,setTrialPrice]=useState("");
  const [currency,setCurrency]=useState("GNF");
  const n=Number(minutes);
  const valid=minutes!==""&&Number.isSafeInteger(n)&&n>=0&&n<=100000000;
  const [end,rate]=bands.find(([limit])=>n<=limit)??bands[4];
  const allowed=(v:string)=>Number(v)>0&&Number(v)<=1e9&&
    (currency==="GNF"?/^\d+$/:/^\d+(\.\d{1,2})?$/).test(v);
  return <details className={styles.preview}>
    <summary>Commission planner &middot; estimates only</summary>
    <p>Verified teaching balance unavailable. These estimates do not change your offer or bookings.</p>
    <div className={styles.controls}>
      <label>Qualifying minutes (scenario)<input type="number" min={0} step={1} max={100000000} value={minutes}
        onChange={e=>setMinutes(e.target.value)} aria-invalid={!!minutes&&!valid}/></label>
      <label>Currency<select value={currency} onChange={e=>{setCurrency(e.target.value);setPrice("");setTrialPrice("");}}>
        <option>GNF</option><option>USD</option></select></label>
      <label>Regular lesson price<input type="number" min={currency==="GNF"?1:0.01} step={currency==="GNF"?1:0.01}
        value={price} onChange={e=>setPrice(e.target.value)} aria-invalid={!!price&&!allowed(price)}/></label>
      <label>Trial offer<select value={trial} onChange={e=>setTrial(e.target.value)}>
        <option value="none">No trial</option><option value="free">Free trial</option><option value="paid">Paid trial</option>
      </select></label>
      {trial==="paid"&&<label>Paid trial price<input type="number" min={currency==="GNF"?1:0.01} step={currency==="GNF"?1:0.01}
        value={trialPrice} onChange={e=>setTrialPrice(e.target.value)} aria-invalid={!!trialPrice&&!allowed(trialPrice)}/></label>}
    </div>
    <div aria-live="polite">
      {valid&&<p><strong>{duration(n)} qualifying &middot; {rate}% regular commission</strong>
        {" / "}{Number.isFinite(end)?duration(end+1-n)+" to the next tier":"Lowest commission tier"}</p>}
      {valid&&allowed(price)&&<Estimate amount={Number(price)} currency={currency} rate={rate} label="Regular"/>}
      {trial==="free"&&<TrialEstimate price="0" currency={currency}/>}
      {trial==="paid"&&allowed(trialPrice)&&<TrialEstimate price={trialPrice} currency={currency}/>}
    </div>
  </details>;
}
