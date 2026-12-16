"use client";
import Link from "next/link";
import {usePathname,useRouter,useSearchParams} from "next/navigation";
import {Suspense,useRef,useState,type ReactNode} from "react";
import {Activity,Archive,BookOpen,Building2,CalendarClock,ChevronRight,ClipboardCheck,FileClock,GraduationCap,History,Inbox,KeyRound,LayoutDashboard,ListChecks,Mail,Menu,Network,ScanFace,Search,Settings2,ShieldCheck,SlidersHorizontal,UserRoundCheck,Users,X,type LucideIcon} from "lucide-react";
import {HeaderProvided,Navbar} from "@/components/layout/Navbar";
import {useData} from "@/components/english/StudyData";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import type {Navigation} from "@/lib/auth/workspace-contract";
import {sections,staffUrl,tabs,type Section,type Config,type Summary} from "@/components/staff/StaffTools";
import {FieldMark} from "@/components/shared/FieldMark";
import style from "./center.module.css";

const home="/platform/dashboard";
type Entry=[string,string,LucideIcon,number?];
const icons:Record<Section,LucideIcon>={overview:Users,directory:UserRoundCheck,appointments:KeyRound,requests:Inbox,departments:Building2,expiring:CalendarClock,access:ClipboardCheck,restricted:Archive,invitations:Mail,identities:ScanFace,academic:GraduationCap,catalog:Network,audit:History};
function StaffFrame({nav,children}:{nav:Navigation;children:ReactNode}){
 const config=useData<Config>("/staff/management/catalog/");
 const totals=useData<Summary>("/staff/management/overview/");
 return <Frame nav={nav} config={config.isError?undefined:config.data} counts={totals.isError?undefined:totals.data}>{children}</Frame>;
}
function Frame({children,nav,config,counts}:{children:ReactNode;nav:Navigation;config?:Config;counts?:Summary}){
 const path=usePathname(),params=useSearchParams(),router=useRouter();
 const [open,toggle]=useState(false);
 const trigger=useRef<HTMLButtonElement>(null);
 const platform=nav.links["Platform administration"],admin=nav.administration;
 const groups:Record<string,Entry[]>={};
 if(platform)groups.Platform=[
  ["Executive overview",home,LayoutDashboard],["Records",home+"?view=records",Search],["Services",home+"?view=services",Network],
  ["Operations","/platform/operations",SlidersHorizontal]
 ];
 if(config){
   const allowed=sections(config);
   const items=(keys:Section[]):Entry[]=>keys.filter(k=>allowed.includes(k)).map(k=>[tabs[k],staffUrl(k),icons[k],k==="requests"?counts?.attention:undefined]);
   groups["People & access"]=items(["requests","departments","overview","directory","appointments","catalog","invitations"]);
   groups.Governance=items(["access","expiring","restricted","identities","academic","audit"]);
   if(nav.departments?.length)groups["People & access"].splice(2,0,["Department workspace","/departments",Network]);
 }
 const trust:Entry[]=[];
 if(platform){
  trust.push(["Trust & security",home+"?view=security",ShieldCheck],["Audit center","/platform/audit",FileClock]);
  if(admin?.verification)trust.push(["Verification","/platform/verification",UserRoundCheck]);
  if(admin?.academic)trust.push(["Academic audit","/platform/academic-audit",BookOpen]);
  if(admin?.health)trust.push(["System health",home+"?view=health",Activity]);
  trust.push(["Configuration",home+"?view=configuration",Settings2]);
 }
 if(nav.links["Academic review"])trust.push(["Academic review","/platform/english-reviews",ListChecks]);
 if(trust.length)groups.Oversight=trust;
 const current=path===home&&params.get("view")?home+"?view="+params.get("view"):path==="/platform/staff"?path+"?section="+(params.get("section")||"overview"):path;
 const label=Object.values(groups).flat().find(([,href])=>href===current)?.[0];
 const scope=config?.root?"Highest-trust administrator":config?config.departments.map(d=>d.name).join(", "):platform?"Platform administration":"Academic review";
 const start=platform||nav.links["Staff and access"]||nav.links["Academic review"];
 const search=!!platform||!!config;
 const close=()=>{toggle(false);trigger.current?.focus()};
 return <div className={style.shell} onKeyDown={e=>{if(open&&e.key==="Escape")close()}}>
  <Navbar tools={<div className="flex min-w-0 flex-1 items-center gap-3">
   <button ref={trigger} type="button" aria-label="Control Center navigation" aria-expanded={open} aria-controls="center-menu" className="rounded-md border border-border p-2 lg:hidden" onClick={()=>toggle(!open)}>{open?<X size={19}/>:<Menu size={19}/>}</button>
   <Link className="hidden border-l border-border pl-4 font-semibold sm:block" href={start}>Control Center</Link>
   {search&&<form className={style.search} role="search" onSubmit={e=>{
     e.preventDefault();toggle(false);
     const term=String(new FormData(e.currentTarget).get("term")||"").trim();
     router.push((platform?home+"?view=records":staffUrl("directory"))+"&q="+encodeURIComponent(term));
   }}><label><Search size={16}/><span>{platform?"Search accounts":"Search staff"}<FieldMark required={false}/></span><input name="term" type="search" maxLength={100}/></label><button aria-label="Run search"><ChevronRight size={17}/></button></form>}
   {!!counts?.attention&&<Link className={style.badge} title="Your decisions" aria-label={counts.attention+" decisions waiting"} href={staffUrl("requests","&queue=attention")}><Inbox size={16}/>{counts.attention}</Link>}
  </div>}/>
  <div className={style.body}>
   <aside id="center-menu" className={style.rail} data-open={open}>
    <nav aria-label="Control Center">{Object.entries(groups).map(([name,items])=><div key={name}>
     <h2>{name}</h2>{items.map(([title,href,Icon,n])=><Link key={href} href={href} prefetch={false} aria-current={current===href?"page":undefined} onClick={()=>toggle(false)}><Icon size={17} aria-hidden/>{title}{!!n&&<b>{n}</b>}</Link>)}
    </div>)}</nav>
   </aside>
   <div className={style.content}>
    <div className={style.context}><nav aria-label="Breadcrumb"><Link href={start}>Control Center</Link><ChevronRight size={14}/>{label||"Administration"}</nav><span><ShieldCheck size={15}/>{scope}</span></div>
    <HeaderProvided.Provider value={true}>{children}</HeaderProvided.Provider>
   </div>
  </div>
 </div>;
}
export default function Layout({children}:{children:ReactNode}){
 const directory=useWorkspaceDirectory();
 const nav=directory.isError?undefined:directory.data?.navigation;
 if(!nav)return <><Navbar/><main className="p-8"><Link className="btn-base btn-primary" href="/login">Sign in to continue</Link></main></>;
 return <Suspense fallback={<p role="status">Opening Control Center...</p>}>
 {nav.links["Staff and access"]?<StaffFrame nav={nav}>{children}</StaffFrame>:<Frame nav={nav}>{children}</Frame>}
 </Suspense>;
}
