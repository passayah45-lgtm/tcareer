"use client";

import Link from "next/link";
import {useRef, useState, type FormEvent} from "react";
import {useQuery, useQueryClient} from "@tanstack/react-query";
import {ArrowUpRight, Award, BookOpen, Camera, CheckCircle2, LockKeyhole, Trash2} from "lucide-react";
import {Navbar} from "@/components/layout/Navbar";
import {AccountPhoto} from "@/components/shared/AccountPhoto";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";
import {useAuthStore} from "@/stores/auth.store";
import api from "@/lib/api/client";
import type {User} from "@/types/user.types";
import {friendlyError} from "@/lib/api/friendly-error";
import s from "./profile.module.css";

type Option=[string,string];
type Details={
  first_name:string;last_name:string;phone:string;country:string;city:string;date_of_birth:string|null;
  preferred_language:string;bio:string;learning_interests:string;learning_goals:string;
};
type Achievement={id:string;course__title:string;completed_at?:string;issued_at?:string};
type Profile={
  account:User;email_verified:boolean;photo_available:boolean;details:Details;
  countries:Option[];languages:Option[];
  learning:{active:number;completed:number;certificates:number;courses:Achievement[];awards:Achievement[]};
};
const endpoint="/auth/me/learner/";
const photoEndpoint="/auth/me/photo/";

function Picture({data,update}:{data:Profile;update:(user:User)=>void}){
  const {account:user,photo_available:available}=data;
  const exists=!!(user.avatar_url||user.photo_version);
  const fileInput=useRef<HTMLInputElement>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [removing,setRemoving]=useState(false);
  async function change(file?:File){
    if(busy)return;
    setError("");
    if(file && (!["image/jpeg","image/png","image/webp"].includes(file.type)|| file.size>5*1024*1024)){
      setError("Choose a JPEG, PNG or WebP up to 5 MB.");
      return;
    }
    setBusy(true);
    try{
      const body=new FormData();
      if(file)body.set("photo",file);
      const result=file?await api.put(photoEndpoint,body,{headers:{"Content-Type":"multipart/form-data"}}):await api.delete(photoEndpoint);
      update(result.data.data);
      setRemoving(false);
    }catch{setError("Could not update your photo. Check the file and try again.")}
    finally{setBusy(false)}
  }
  return <div className={s.picture}>
    <AccountPhoto user={user} size={92}/>
    <h2>{user.full_name}</h2>
    <p>Student</p>
    {available && !removing && <>
      <label className="sr-only" htmlFor="profile-image">Profile photograph</label>
      <input hidden ref={fileInput} id="profile-image" type="file" accept="image/png,image/jpeg,image/webp"
        onChange={event=>{const file=event.target.files?.[0];event.target.value="";if(file)void change(file)}}/>
      <div className={s.actions}>
        <button type="button" disabled={busy} onClick={()=>fileInput.current?.click()}><Camera size={16}/>{exists?"Replace photo":"Upload photo"}</button>
        {exists && <button type="button" aria-label="Remove photo" title="Remove photo" disabled={busy} onClick={()=>setRemoving(true)}><Trash2 size={16}/></button>}
      </div>
      <small>JPEG, PNG or WebP up to 5 MB</small>
    </>}
    {!available && <small>Photo uploads are currently unavailable.</small>}
    {!available && exists && !user.photo_version && !removing && <button type="button" onClick={()=>setRemoving(true)}>Remove photo</button>}
    {removing && <><p>Remove your profile photo?</p><div className={s.actions}>
      <button disabled={busy} onClick={()=>void change()}>Remove</button>
      <button disabled={busy} onClick={()=>setRemoving(false)}>Cancel</button>
    </div></>}
    {busy && <p role="status">Updating photo...</p>}
    {error && <p role="alert">{error}</p>}
  </div>;
}

function Email({data,update}:{data:Profile;update:(user:User)=>void}){
  const [stage,setStage]=useState<"idle"|"address"|"current"|"new">("idle");
  const [pending,setPending]=useState("");
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const [error,setError]=useState("");
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(busy)return;
    const values=new FormData(event.currentTarget);
    setBusy(true);setError("");setMessage("");
    try{
      if(!data.email_verified){
        await api.post("/auth/resend-verification/");
        setMessage("Check your inbox for a verification link, then reload this page.");
        return;
      }
      const payload=Object.fromEntries(values);
      const {data:response}=await api.post("/auth/me/email-change/",payload);
      if(response.data.step==="complete"){
        update(response.data.account);
        setStage("idle");setMessage("Email updated.");
      }else{
        if(stage==="address")setPending(String(payload.email));
        setStage(response.data.step);
      }
    }catch{
      setError(stage==="address"||stage==="idle"?"Unable to send verification. Check your email address and try again.":"This code is invalid, expired or the address is unavailable.");
    }finally{setBusy(false)}
  }
  return <form onSubmit={submit} className={s.email}>
    <div className={s.row}>
      <div><strong>Sign-in email</strong><p>{data.account.email}</p></div>
      {data.email_verified && <span className={s.verified}><CheckCircle2 size={14}/>Verified</span>}
      {stage==="idle" && (data.email_verified?
        <button type="button" onClick={()=>{setError("");setMessage("");setStage("address")}}>Change email</button>:
        <button type="submit" disabled={busy}>Verify email</button>)}
    </div>
    {stage!=="idle" && <div key={stage} className={s.challenge}>
      {stage!=="address" && <p>Enter the code sent to {stage==="current"?data.account.email:pending}. It expires in 15 minutes.</p>}
      <label>{stage==="address"?"New email address":"Verification code"}<FieldMark required={true}/>
        <input required type={stage==="address"?"email":"text"} name={stage==="address"?"email":"token"}
          autoComplete={stage==="address"?"email":"one-time-code"} maxLength={stage==="address"?254:128}/>
      </label>
      <div className={s.actions}><button type="submit" className={s.primary} disabled={busy}>
        {busy?"Checking...":stage==="address"?"Verify current email":stage==="current"?"Verify new email":"Confirm change"}</button>
        <button type="button" disabled={busy} onClick={()=>{setStage("idle");setError("")}}>Cancel</button></div>
    </div>}
    {message && <p role="status">{message}</p>}
    {error && <p role="alert">{error}</p>}
  </form>;
}

function Achievements({learning}:{learning:Profile["learning"]}){
  const entries=(rows:Achievement[])=>rows.map(item=>{
    const when=item.completed_at || item.issued_at;
    return <li key={item.id}>{item.course__title}{when && <small>{new Date(when).toLocaleDateString(undefined,{dateStyle:"medium"})}</small>}</li>;
  });
  return <section className={s.progress}>
    <h2>My learning</h2>
    <dl>{[["Active courses",learning.active],["Completed",learning.completed],["Certificates",learning.certificates]].map(([label,count])=>
      <div key={label}><dt>{label}</dt><dd>{count}</dd></div>)}</dl>
    <Link href="/dashboard?view=learning"><BookOpen size={16}/>Completed courses<ArrowUpRight size={15}/></Link>
    {learning.courses.length?<ul>{entries(learning.courses)}</ul>:<p>No completed courses yet.</p>}
    <Link href="/certificates"><Award size={17}/>My certificates<ArrowUpRight size={15}/></Link>
    {learning.awards.length?<ul>{entries(learning.awards)}</ul>:<p>No course certificates yet.</p>}
  </section>;
}

function Options({items,current}:{items:Option[];current:string}){
  return <><option value="">Select</option>
    {current && !items.some(([code])=>code===current) && <option value={current}>{current}</option>}
    {items.map(([code,label])=><option value={code} key={code}>{label}</option>)}</>;
}

function Editor({data,save}:{data:Profile;save:(data:Profile)=>void}){
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [done,setDone]=useState(false);
  const [latestBirthDate]=useState(()=>new Date(Date.now()-86400000).toISOString().slice(0,10));
  const info=data.details;
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault();
    if(busy)return;
    const values=Object.fromEntries(new FormData(e.currentTarget));
    const body={...values,date_of_birth:values.date_of_birth || null};
    setError("");setDone(false);
    if(!String(values.first_name).trim() || (String(values.first_name)+" "+values.last_name).trim().length>255){
      setError("Enter a first name and keep your full name within 255 characters.");return;
    }
    const phone=String(values.phone??"").trim();
    if(phone && (!/^\+?\d[\d ()-]{5,28}\d$/.test(phone) || !/^\d{7,15}$/.test(phone.replace(/\D/g,"")))){
      setError("Enter a phone number with 7 to 15 digits.");return;
    }
    setBusy(true);
    try{
      const response=await api.patch(endpoint,body);
      save(response.data.data);
      setDone(true);
    }catch(err){setError(friendlyError(err).message)}finally{setBusy(false)}
  }
  return <form className={s.editor} onSubmit={submit} onChange={()=>{setDone(false);setError("")}}>
    <div className={s.row}><h2>Personal details</h2><RequiredFieldsKey/></div>
    <fieldset disabled={busy} className={s.grid}>
      <label>First name<FieldMark required={true}/><input name="first_name" required maxLength={255} autoComplete="given-name" defaultValue={info.first_name}/></label>
      <label>Last name<input name="last_name" maxLength={255} autoComplete="family-name" defaultValue={info.last_name}/></label>
      <label>Phone number<input name="phone" type="tel" maxLength={30} autoComplete="tel" defaultValue={info.phone}/></label>
      <label>Date of birth<FieldMark required={false}/><input type="date" name="date_of_birth" defaultValue={info.date_of_birth??""} max={latestBirthDate}/></label>
      <label>Country<select name="country" autoComplete="country" defaultValue={info.country}><Options items={data.countries} current={info.country}/></select></label>
      <label>City<input name="city" maxLength={100} autoComplete="address-level2" defaultValue={info.city}/></label>
      <label className={s.wide}>Personal biography<textarea name="bio" maxLength={1000} defaultValue={info.bio} rows={3}/></label>
      <h2 className={s.wide}>Learning preferences</h2>
      <label>Preferred language<select name="preferred_language" defaultValue={info.preferred_language}><Options items={data.languages} current={info.preferred_language}/></select></label>
      <label>Learning interests<input name="learning_interests" maxLength={300} defaultValue={info.learning_interests}/></label>
      <label className={s.wide}>Learning goals<textarea name="learning_goals" maxLength={1000} rows={3} defaultValue={info.learning_goals}/></label>
    </fieldset>
    <div className={s.actions}>
      {error && <p role="alert">{error}</p>}
      {done && <p role="status">Changes saved.</p>}
      <button type="submit" className={s.primary} disabled={busy}>{busy?"Saving...":"Save changes"}</button>
    </div>
  </form>;
}

function Learner({user}:{user:User}){
  const cache=useQueryClient();
  const updateAccount=useAuthStore(state=>state.updateAccount);
  const key=["my-learner-profile",user.id];
  const query=useQuery<Profile>({queryKey:key,gcTime:0,refetchOnWindowFocus:false,
    queryFn:async({signal})=>(await api.get(endpoint,{signal})).data.data});
  const data=query.data;
  if(!data)return query.isError?<div role="alert">Could not load your profile. <button onClick={()=>void query.refetch()}>Retry</button></div>:<p role="status">Loading profile...</p>;
  function update(account:User){
    updateAccount(account);
    cache.setQueryData<Profile>(key,previous=>previous?{...previous,account}:previous);
  }
  return <>
    <header><h1>My profile</h1><Link href="/settings/privacy"><LockKeyhole size={15}/>Privacy settings</Link></header>
    <div className={s.columns}>
      <aside><Picture data={data} update={update}/><Achievements learning={data.learning}/></aside>
      <section className={s.main}>
        <Email data={data} update={update}/>
        <Editor data={data} save={next=>{cache.setQueryData(key,next);updateAccount(next.account)}}/>
        <div className={s.note}>Your account name is shared with your <Link href="/career-profile">Career profile</Link>. Your contact details, birth date and learning goals stay private.</div>
      </section>
    </div>
  </>;
}

export default function MyProfile(){
  const user=useAuthStore(state=>state.user);
  return <><Navbar/><div className={s.page}><div className={s.wrap}>
    {user?<Learner key={user.id} user={user}/>:<Link href="/login?next=%2Fprofile">Sign in to view your profile</Link>}
  </div></div></>;
}
