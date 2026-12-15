"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";


import { useEffect, useId, useRef, useState } from "react";
import { Globe2 } from "lucide-react";
import mapping from "@/lib/learner-timezones.json";
import styles from "./Journey.module.css";

const names = new Intl.DisplayNames(["en"], {type:"region"});
const city = (zone:string) => zone.split("/").at(-1)!.replaceAll("_", " ");
const countries = Object.entries(mapping.countries).map(([code,zones]) => ({
  code, name:names.of(code) ?? code, zones:[...zones].sort((a,b) => city(a).localeCompare(city(b), "en")),
})).sort((a,b) => a.name.localeCompare(b.name, "en"));
const searchKey = (name:string) => name.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
function describe(zone:string) {
  const country = countries.find(c => c.zones.includes(zone));
  return country ? city(zone) + ", " + country.name : zone.replaceAll("_", " ");
}

type Props = { saved:string; value:string; onChange:(value:string)=>void; invalid:boolean };
export function StudyTimezone({saved,value,onChange,invalid}:Props) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const editButton = useRef<HTMLButtonElement>(null);
  const moveFocus = useRef(false);
  const [editing,setEditing] = useState(!saved);
  const [country,setCountry] = useState<(typeof countries)[number] | null>(null);
  const [query,setQuery] = useState("");
  const [open,setOpen] = useState(false);
  const [active,setActive] = useState(0);
  const term = searchKey(query);
  const matches = countries.filter(c => searchKey(c.name).includes(term) || c.code.toLowerCase() === term)
    .sort((a,b) => Number(searchKey(b.name)===term)-Number(searchKey(a.name)===term));
  const activeId = open && matches[active] ? id + matches[active].code : undefined;

  useEffect(() => {
    input.current?.setCustomValidity(country ? "" : "Choose a country from the list.");
  }, [country, editing]);
  useEffect(() => {
    if (moveFocus.current) {
      (editing ? input.current : editButton.current)?.focus();
      moveFocus.current = false;
    }
  }, [editing]);
  useEffect(() => {
    if (activeId) document.getElementById(activeId)?.scrollIntoView({block:"nearest"});
  }, [activeId]);
  function choose(c:(typeof countries)[number]) {
    setCountry(c); setQuery(c.name); setOpen(false); setActive(0);
    onChange(c.zones.length === 1 ? c.zones[0] : "");
  }

  if (!editing) return <div className={styles.zoneSummary}>
    <span>Study timezone</span><div><Globe2 size={17} aria-hidden/><strong>{describe(saved)}</strong>
      <button type="button" ref={editButton} onClick={() => {moveFocus.current=true; setEditing(true); onChange("");}}>Change timezone</button></div>
  </div>;

  return <div className={styles.zonePicker}><RequiredFieldsKey/>
    <div className={styles.country}>
      <label htmlFor={id}><span>Country or territory<FieldMark required={true}/></span></label>
      <input ref={input} id={id} required role="combobox" autoComplete="off" aria-autocomplete="list"
        aria-expanded={open} aria-controls={id+"-list"} aria-activedescendant={activeId}
        placeholder="Search countries" value={query} onFocus={() => setOpen(true)} onBlur={() => setOpen(false)}
        onChange={e => { setQuery(e.target.value); setCountry(null); onChange(""); setOpen(true); setActive(0); }}
        onKeyDown={e => {
          if (e.key === "Escape" && open) { e.preventDefault(); setOpen(false); }
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault(); setOpen(true);
            setActive(open ? Math.max(0,Math.min(matches.length-1, active+(e.key === "ArrowDown"?1:-1))) : 0);
          }
          if (open && e.key === "Enter") { e.preventDefault(); if (matches[active]) choose(matches[active]); }
        }}/>
      <ul hidden={!open} id={id+"-list"} role="listbox" aria-label="Countries and territories" className={styles.countryList}>
        {open && matches.map((c,i) => <li role="option" key={c.code} id={id+c.code}
          aria-selected={active===i} onMouseDown={e => e.preventDefault()} onClick={() => choose(c)}>{c.name}</li>)}
      </ul>
      {open && !matches.length && <small role="status">No countries match. Try another name.</small>}
    </div>
    <label htmlFor={id+"-zone"}><span>City or region<FieldMark required={true}/></span><select id={id+"-zone"} required disabled={!country} value={value} aria-invalid={invalid}
        aria-describedby={invalid ? "language-error" : undefined} onChange={e => onChange(e.target.value)}>
        <option value="">{country ? "Choose a city or region" : "Choose a country first"}</option>
        {country?.zones.map(z => <option value={z} key={z}>{city(z)}</option>)}
      </select>
    </label>
    <div className={styles.zoneNote}><span role="status">{value && country?.zones.length === 1 ? "Suggested timezone: "+city(value)+". " : ""}
      {saved ? (value && value!==saved ? "Save preferences to change your timezone from "+describe(saved)+" to "+describe(value)+"." : "Your saved timezone is "+describe(saved)+".") : ""}</span>
      {saved && <button type="button" onClick={() => {moveFocus.current=true; onChange(saved); setEditing(false); setOpen(false); setCountry(null); setQuery("");}}>Keep saved timezone</button>}
    </div>
  </div>;
}
