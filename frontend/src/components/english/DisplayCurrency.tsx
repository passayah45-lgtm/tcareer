"use client";
import {useQuery,useMutation,useQueryClient} from "@tanstack/react-query";
import {useSyncExternalStore} from "react";
import api,{getAuthCsrfHeader} from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {friendlyError} from "@/lib/api/friendly-error";
import type {Teacher} from "@/lib/api/english.api";

const path="/english/display-currency/",storage="english-visitor-price-currency";
function subscribe(fn:()=>void){window.addEventListener("storage",fn);return()=>window.removeEventListener("storage",fn);}
function guestValue(){try{return localStorage.getItem(storage)||"";}catch{return "";}}
export function useDisplayCurrency(){
  const id=useAuthStore(s=>s.user?.id),qc=useQueryClient(),key=["english-display-currency",id];
  const guest=useSyncExternalStore(subscribe,guestValue,()=>"");
  const q=useQuery({queryKey:key,enabled:!!id,queryFn:async({signal})=>(await api.get(path,{signal})).data.data.currency as string|null});
  const mutation=useMutation({mutationFn:async(currency:string)=>{
    if(id){await api.put(path,{currency},{headers:getAuthCsrfHeader()});qc.setQueryData(key,currency);}
    else{localStorage.setItem(storage,currency);window.dispatchEvent(new Event("storage"));}
  }});
  const value=(id?q.data:guest)||"";
  return {value,control:<label className="flex flex-wrap items-center gap-2 text-sm font-medium">Display currency
    <select className="rounded border bg-background p-2" value={value} disabled={mutation.isPending} onChange={e=>mutation.mutate(e.target.value)}>
      {!value&&<option value="">Original price</option>}<option>GNF</option><option>USD</option></select>
    {mutation.isError&&<span role="alert">{friendlyError(mutation.error).message}</span>}</label>};
}
export function EquivalentPrice({offer}:{offer:Pick<Teacher,"equivalent"|"currency">}){
  const p=offer.equivalent;
  if(!p||p.currency===offer.currency)return null;
  return <p className="text-sm">{p.amount===null?"Conversion currently unavailable.":"Equivalent: "+p.amount+" "+p.currency}
    {p.amount!==null&&<small className="block">Estimated conversion. The listed price is unchanged.</small>}</p>;
}
