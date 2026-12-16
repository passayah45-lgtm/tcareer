import {useId,useState} from "react";
import {X} from "lucide-react";
import {input} from "./Shell";
import {FieldMark} from "@/components/shared/FieldMark";
export type MaterialOption={id:string;title:string;level?:string;industry?:string;category?:string;edition_label?:string;slug?:string};
export function MaterialSelector({name,rows,selected,update,requirement}:{name:string;rows:MaterialOption[];selected:string[];update:(v:string[])=>void;requirement?:"draft"|"publication"}){
 const hint=useId();
 const [search,find]=useState("");
 const byId=new Map(rows.map(r=>[r.id,r]));
 const describe=(r:MaterialOption)=>[r.level,r.industry,r.category,r.edition_label,r.slug].filter(Boolean).join(" · ");
 const matches=rows.filter(r=>(r.title+" "+describe(r)).toLowerCase().includes(search.trim().toLowerCase()));
 return <fieldset className="min-w-0 space-y-2" aria-describedby={requirement?hint:undefined}><legend className="font-medium">{name}<FieldMark required={!!requirement}/></legend>
 {requirement&&<small id={hint} className="text-muted-foreground">{requirement==="draft"?"Select at least one to save.":"Select at least one before submitting for review."}</small>}
 <label className="block text-sm text-muted-foreground">Search {name.toLowerCase()}<input type="search" className={input} value={search} onChange={e=>find(e.target.value)}/></label>
 <p className="text-sm text-muted-foreground" role="status">{selected.length} selected</p>
 {selected.length>0&&<div className="flex flex-wrap gap-1">{selected.map(id=>{const title=byId.get(id)?.title??"Previously selected item";return <button type="button" className="inline-flex items-center gap-1 rounded border px-2 py-1 text-sm" key={id} aria-label={"Remove "+title} onClick={()=>update(selected.filter(x=>x!==id))}>{title}<X size={13}/></button>})}</div>}
 <div className="max-h-40 overflow-auto rounded border border-border">{matches.map(r=><label className="flex items-center gap-2 border-b p-2 last:border-0" key={r.id}><input type="checkbox" checked={selected.includes(r.id)} onChange={e=>update(e.target.checked?[...selected,r.id]:selected.filter(id=>id!==r.id))}/><span>{r.title}{describe(r)&&<small className="block text-muted-foreground">{describe(r)}</small>}</span></label>)}{!matches.length&&<p className="p-2 text-sm">No matches.</p>}</div></fieldset>
}
