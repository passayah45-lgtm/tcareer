"use client";
import {LanguageFilter} from "./LanguageFilter";
import {useProgramme} from "./Programme";
import {FieldMark} from "@/components/shared/FieldMark";

import {useId,useState,type FormEvent} from "react";
import {useQuery} from "@tanstack/react-query";
import {BriefcaseBusiness,ChartNoAxesColumnIncreasing,Coins,FileSearch,GraduationCap,RotateCcw,Search} from "lucide-react";
import * as api from "@/lib/api/english.api";
import {Shell,Failure,Pager,input,queryPolicy} from "./Shell";
import {useDisplayCurrency} from "./DisplayCurrency";
import {TeacherCard} from "./TeacherCard";
import s from "./Marketplace.module.css";
import {useAuthStore} from "@/stores/auth.store";

export function Directory() {
  const {name,apiRoot,english}=useProgramme();
  const formId=useId(),display=useDisplayCurrency();
  const [filter,setFilter]=useState(""),[p,setPage]=useState(1);
  const [sort,setSort]=useState("best_match");
  const viewer=useAuthStore(state=>state.user?.id??null);
  const opts=useQuery({queryKey:["english-options",apiRoot],queryFn:()=>api.options(apiRoot),...queryPolicy});
  const list=useQuery({queryKey:["english-teachers",apiRoot,viewer,filter,sort,p,display.value],networkMode:"always",...queryPolicy,queryFn:async({signal})=>{
    const params=new URLSearchParams(filter);
    if(display.value)params.set("display_currency",display.value);
    if(sort!=="best_match")params.set("sort",sort);
    params.set("page",String(p));
    const result=await api.teachers(params.toString(),signal,apiRoot);
    // A filtered count alone cannot tell whether any public offers exist.
    const noMatches=result.count===0 && !!filter && (await api.teachers("page=1",signal,apiRoot)).count>0;
    return {...result,noMatches};
  }});
  const applied=new URLSearchParams(filter);
  const validation=list.isError&&!list.isFetching?api.teacherSearchValidation(list.error):null;
  const feedbackId=formId+"-validation";
  function fieldProps(name:string){
    return validation?.fields.includes(name)
      ? {className:input+" input-error","aria-invalid":true as const,"aria-describedby":feedbackId}
      : {className:input};
  }
  const criteria=[applied.get("q"),applied.get("level"),opts.data?.specialization_labels[applied.get("specialization")??""],
    applied.get("currency"),applied.has("min_price")&&"Min "+applied.get("min_price"),
    applied.has("max_price")&&"Max "+applied.get("max_price"),
    applied.has("min_experience")&&applied.get("min_experience")+"+ years",
    applied.has("min_rating")&&applied.get("min_rating")+"+ stars",
    applied.get("timezone"),applied.has("availability")&&(applied.get("availability")==="week"?"Free trial within 7 days":"Free trial")
  ].filter(Boolean).join(" / ");
  function apply(e:FormEvent<HTMLFormElement>) {
    e.preventDefault(); const params=new URLSearchParams();
    new FormData(e.currentTarget).forEach((v,k)=>{if(typeof v==="string"&&v.trim())params.set(k,v.trim());});
    const next=params.toString();
    if(next===filter && p===1) {
      void list.refetch({cancelRefetch:false});
    } else {
      setFilter(next);setPage(1);
    }
  }
  function clear(e:FormEvent<HTMLFormElement>){
    const url=new URL(window.location.href);
    for(const name of ["q","level","specialization","currency","min_price","max_price","page","min_rating","min_experience","timezone","availability"])url.searchParams.delete(name);
    if(url.href!==window.location.href)window.history.replaceState(window.history.state,"",url);
    if(!filter&&p===1)void list.refetch({cancelRefetch:false});
    else {setFilter("");setPage(1);}
    e.currentTarget.querySelector<HTMLInputElement>('[name="q"]')?.focus();
  }
  return <Shell title={name+" teachers"} header={<div className={s.intro}><header className={s.header}>
    <span><GraduationCap size={34} aria-hidden="true"/></span>
    <div><h1>{name} teachers</h1><p>{english?"Find verified "+name+" teachers for conversation, work and exam preparation.":"Explore verified teaching profiles and trial lesson prices."}</p></div>
  </header><LanguageFilter/></div>}><form id={formId} onSubmit={apply} onReset={clear} className={s.filters}>
    <div className={s.filterRow}>
      {([["specialization","Specialization",opts.data?.specializations,BriefcaseBusiness],["level",name+" level",opts.data?.levels,ChartNoAxesColumnIncreasing]] as const)
        .map(([name,label,values,Icon])=><label key={name}><span>{label}<FieldMark required={false}/></span><span className={s.control}><Icon size={16} aria-hidden/><select aria-required={false} name={name} {...fieldProps(name)}><option value="">Any</option>{values?.map(x=><option key={x} value={x}>{name==="specialization"?opts.data?.specialization_labels[x]:x}</option>)}</select></span></label>)}
      <fieldset className={s.priceRange}><legend>Trial lesson price</legend>
        <div className={s.priceFields}>
          <label><span>Currency<FieldMark required={false}/></span><span className={s.control}><Coins size={16} aria-hidden/><select aria-required={false} name="currency" {...fieldProps("currency")}><option value="">Any</option>{opts.data?.currencies.map(code=><option key={code}>{code}</option>)}</select></span></label>
          {([["min_price","Minimum price"],["max_price","Maximum price"]] as const).map(([name,label])=>
            <label key={name}><span>{label}<FieldMark required={false}/></span><input aria-required={false} {...fieldProps(name)} name={name} type="number" inputMode="decimal" min="0" step="0.001"/></label>)}
        </div>
      </fieldset>
      <button type="submit" className={s.primary}>Search teachers</button><button type="reset" className={s.secondary}><RotateCcw size={16} aria-hidden/>Clear filters</button>
    </div>
    <div className={s.more}><label><span><Search size={15} aria-hidden/><span>Teacher search</span><FieldMark required={false}/></span><input aria-required={false} {...fieldProps("q")} name="q" type="search" maxLength={80} placeholder="Name, specialization or keyword"/></label></div>
    <details className="border-t border-border pt-2">
      <summary className="cursor-pointer py-1 text-sm font-semibold">Experience, ratings and availability</summary>
      <div className="grid gap-3 py-3 sm:grid-cols-2 lg:grid-cols-4">
        <label>Teaching experience<FieldMark required={false}/>
          <select name="min_experience" aria-required={false} {...fieldProps("min_experience")}><option value="">Any</option>
            {[1,2,3,5,10].map(n=><option value={n} key={n}>{n}+ {n===1?"year":"years"}</option>)}</select></label>
        <label>Minimum rating<FieldMark required={false}/>
          <select name="min_rating" aria-required={false} {...fieldProps("min_rating")}><option value="">Any</option>
            {[3,4,5].map(n=><option key={n} value={n}>{n} stars or higher</option>)}</select></label>
        {english&&<label>Teacher timezone<FieldMark required={false}/>
          <select name="timezone" aria-required={false} {...fieldProps("timezone")}><option value="">Any</option>
            {opts.data?.timezones?.map(zone=><option key={zone}>{zone}</option>)}</select></label>}
        <label>Trial availability<FieldMark required={false}/>
          <select name="availability" aria-required={false} {...fieldProps("availability")}><option value="">Any</option>
            <option value="free">Free trial offered</option>
            {english&&<option value="week">Free slot within 7 days</option>}</select></label>
      </div>
    </details>
    {validation&&<p id={feedbackId} role="alert" className="text-sm font-medium text-destructive">{validation.message}</p>}
  </form>{opts.isError&&<Failure error={opts.error} retry={opts.refetch}/>}
    <div className={s.resultBar}>
      <p role="status">{list.isFetching||list.isPending?"Loading teachers...":list.data&&!list.isError?
        list.data.count+" verified "+name+" teacher"+(list.data.count===1?"":"s"):""}</p>
      {criteria&&!list.isFetching&&list.isSuccess&&<small>Applied filters: {criteria}</small>}
      {display.control}<label className={s.sort}>Sort by<select value={sort} onChange={e=>{setSort(e.target.value);setPage(1);}}>
        <option value="best_match">Best Match</option><option value="newest">Newest Teachers</option><option value="name">Name A to Z</option>
      </select></label>
    </div>
    {list.isPending||list.isFetching?null:list.isError?(validation?null:<Failure error={list.error} retry={list.refetch}/>):list.data.count===0?(
      list.data.noMatches?<section aria-label="No matching teachers" className={s.empty}>
        <span aria-hidden="true"><FileSearch size={68} strokeWidth={1.5}/></span>
        <div><h2 role="status">No published teachers match this search.</h2>
        <p>Try increasing the maximum price or clearing your filters.</p>
        <button type="reset" form={formId} className={s.secondary}><RotateCcw size={16} aria-hidden/>Clear filters</button></div>
      </section>:<p role="status" className="my-6">No {name} teachers are available yet. Please check back for new teaching offers.</p>
    ):<>
      <ul aria-label="Verified teacher profiles" className="mb-6 grid gap-4">{list.data.rows.map(t=><li key={t.id}><TeacherCard teacher={t}/></li>)}</ul>
      <Pager count={list.data.count} page={p} set={setPage}/></>}
  </Shell>;
}
