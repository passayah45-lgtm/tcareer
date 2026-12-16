import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";
import {useEffect,useId,useState} from "react";
import mapping from "@/lib/learner-timezones.json";
import styles from "./Availability.module.css";

const names=new Intl.DisplayNames(["en"],{type:"region"});
const city=(zone:string)=>(zone.split("/").slice(1).join(" / ") || zone).replaceAll("_"," ");
const key=(s:string)=>s.trim().normalize("NFD").replace(/\p{M}/gu,"").toLowerCase();
const countries=Object.entries(mapping.countries).map(([code,ids])=>({
  code,name:names.of(code)??code,zones:[...ids].sort((a,b)=>city(a).localeCompare(city(b),"en"))
})).sort((a,b)=>a.name.localeCompare(b.name,"en"));
type Country=typeof countries[number];
export function CalendarZone({label,value,change}:{label:string;value:string;change:(z:string)=>void}){
  const id=useId();
  const [country,setCountry]=useState<Country|null>(()=>countries.find(c=>c.zones.includes(value))??null);
  const [query,setQuery]=useState(country?.name??"");
  const [open,setOpen]=useState(false),[active,setActive]=useState(0);
  const term=country?"":key(query);
  const matches=countries.filter(c=>key(c.name).includes(term)||key(c.code)===term)
    .sort((a,b)=>Number(key(b.name)===term)-Number(key(a.name)===term));
  const selected=open?matches[active]:undefined;
  useEffect(()=>{if(selected)document.getElementById(id+selected.code)?.scrollIntoView({block:"nearest"});},[selected,id]);
  function choose(c:Country){
    setCountry(c);setQuery(c.name);setOpen(false);
    change(c.zones.includes(value)?value:c.zones.length===1?c.zones[0]:"");
  }
  return <fieldset><legend>{label}</legend><RequiredFieldsKey/>
    <div className={styles.country}><label htmlFor={id}><span>Country<FieldMark required={true}/></span></label>
      <input aria-required={true} id={id} role="combobox" aria-expanded={open} aria-autocomplete="list" aria-controls={id+"-list"}
        aria-activedescendant={selected?id+selected.code:undefined} autoComplete="off" placeholder="Search countries"
        value={query} onFocus={()=>{setActive(Math.max(0,countries.indexOf(country!)));setOpen(true);}} onBlur={()=>setOpen(false)}
        onChange={e=>{setCountry(null);setQuery(e.target.value);setActive(0);setOpen(true);change("");}}
        onKeyDown={e=>{
          if(e.key==="Escape"){e.preventDefault();setOpen(false);}
          if(e.key==="ArrowDown"||e.key==="ArrowUp"){e.preventDefault();setOpen(true);setActive(open?Math.max(0,Math.min(matches.length-1,active+(e.key==="ArrowDown"?1:-1))):0);}
          if(e.key==="Enter"&&open){e.preventDefault();if(selected)choose(selected);}
        }}/>
      <ul className={styles.countryList} hidden={!open} id={id+"-list"} role="listbox" aria-label="Countries">
        {open&&matches.map((c,i)=><li role="option" key={c.code} id={id+c.code} aria-selected={i===active}
          onMouseDown={e=>e.preventDefault()} onClick={()=>choose(c)}>{c.name}</li>)}</ul>
      {open&&!matches.length&&<small role="status">No matching countries.</small>}
    </div>
    <div><label htmlFor={id+"-city"}><span>City or timezone<FieldMark required={true}/></span></label>
      <select aria-required={true} id={id+"-city"} disabled={!country} value={value} onChange={e=>change(e.target.value)}>
        <option value="">{country?"Choose a city or timezone":"Choose a country first"}</option>
        {!country&&value&&<option value={value}>{value.replaceAll("_"," ")} (current timezone)</option>}
        {country?.zones.map(z=><option key={z} value={z}>{city(z)}</option>)}</select></div>
  </fieldset>;
}
