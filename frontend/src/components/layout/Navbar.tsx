"use client";

import Link from "next/link";
import Image from "next/image";
import {usePathname, useRouter} from "next/navigation";
import {createContext, useContext, useEffect, useRef, useState, type ReactNode} from "react";
import {ArrowRight, ChevronDown, LogOut, Menu, Search, X} from "lucide-react";
import {Brand} from "@/components/shared/Brand";
import {FieldMark} from "@/components/shared/FieldMark";
import {NotificationBell} from "@/components/notifications/NotificationBell";
import {useAuthStore} from "@/stores/auth.store";
import {logout} from "@/lib/api/auth.api";
import {activeWorkspace, siteLinks} from "@/lib/auth/workspace-contract";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import {getInitials} from "@/lib/utils";
import styles from "./Navbar.module.css";

export const HeaderProvided=createContext(false);
export function GuestOnly({children}:{children:ReactNode}) {
  const {user,isLoading}=useAuthStore();
  return !user && !isLoading ? children : null;
}
export const WorkspaceMemory=createContext<{
  name?:string;
  remember:(name:string)=>void;
}>({remember:()=>{}});

type Props={tools?:ReactNode;inbox?:"career"|"learning"};
type Panel="account"|"menu"|"search";

export function Navbar(props:Props) {
  const nested=useContext(HeaderProvided);
  const path=usePathname();
  return nested?null:<NavigationBar key={path} path={path} {...props}/>;
}

function NavigationBar({path,tools,inbox}:Props & {path:string}) {
  const {user, isLoading, clearAuth}=useAuthStore();
  const router=useRouter();
  const directory=useWorkspaceDirectory();
  const nav=directory.isError?undefined:directory.data?.navigation;
  const active=user?activeWorkspace(path,nav):null;
  const {name,remember}=useContext(WorkspaceMemory);
  const current=active?.allowed && (nav?.links[active.name] || active.name==="Department workspace") ? active.name : undefined;
  useEffect(()=>{if(current)remember(current)},[current,remember]);
  const sections=siteLinks(path,nav,current??name);
  const [panel,setPanel]=useState<Panel|null>(null);
  const [logoutPending,setLogoutPending]=useState(false);
  const [logoutError,setLogoutError]=useState("");
  const header=useRef<HTMLElement>(null);
  const trigger=useRef<HTMLButtonElement|null>(null);
  const search=useRef<HTMLInputElement>(null);

  useEffect(()=>{
    if(!panel)return;
    if(panel==="search")search.current?.focus();
    function outside(event:Event){
      if(!header.current?.contains(event.target as Node))setPanel(null);
    }
    document.addEventListener("pointerdown",outside);
    document.addEventListener("focusin",outside);
    return ()=>{
      document.removeEventListener("pointerdown",outside);
      document.removeEventListener("focusin",outside);
    };
  },[panel]);

  function toggle(next:Panel,button:HTMLButtonElement) {
    trigger.current=button;
    setPanel(panel===next?null:next);
  }

  async function handleLogout() {
    if (logoutPending) return;
    setLogoutPending(true);
    setPanel(null);
    setLogoutError("");
    try {
      await logout();
      clearAuth();
      window.location.replace("/login");
    } catch {
      setLogoutError("We couldn't confirm sign-out. Check your connection and try again, or reload to check your session before leaving this device.");
      setLogoutPending(false);
    }
  }

  const accountLinks=[
    ...(nav?.personal?[["Career profile","/career-profile"]]:[]),
    ["Notification settings","/settings/notifications"],
    ["Privacy settings","/settings/privacy"],
  ];
  const workspaces=[
    ...(nav?.departments?.length?[["Department workspace","/departments"]]:[]),
    ...Object.entries(nav?.links??{}),
  ];
  const mine=current==="Course instructor";
  return (
    <nav ref={header} aria-label={active?"Workspace header":"Site header"}
      className={styles.header} data-tools={!!tools || undefined}
      onKeyDown={e=>{
        if(panel && e.key==="Escape"){e.stopPropagation();setPanel(null);trigger.current?.focus()}
      }}
      onClick={e=>{
        if((e.target as Element).closest("a, [aria-controls='center-menu']"))setPanel(null);
      }}>
      {logoutError && <div role="alert" className="px-4 py-2 text-sm text-destructive">{logoutError} <button className="underline" disabled={logoutPending} onClick={handleLogout}>Retry sign-out</button></div>}
      <div className={styles.bar}>
        <Link href="/" className={styles.logo} aria-label="T-Career home"><Brand/></Link>
        {tools}
        <button type="button" className={styles.menuButton} aria-label="Menu" title="Menu"
          aria-controls="site-sections" aria-expanded={panel==="menu"} onClick={e=>toggle("menu",e.currentTarget)}>
          {panel==="menu"?<X size={20}/>:<Menu size={20}/>}
        </button>
        <div id="site-sections" className={styles.links} data-open={panel==="menu"}>
          {sections.map(({href,label,current})=>(
            <Link key={href} href={href} prefetch={false} aria-current={current?"page":undefined}>{label}</Link>
          ))}
          {mine && <Link href="/instructor/courses" aria-current={path.startsWith("/instructor/courses")?"page":undefined}>My Courses</Link>}
          {!user && !isLoading && <Link className={styles.mobileSignIn} href="/login">Sign in</Link>}
        </div>
        <div className={styles.actions}>
          {!tools && <button type="button" aria-label="Search the platform" title="Search the platform"
            className={styles.icon} aria-expanded={panel==="search"} onClick={e=>toggle("search",e.currentTarget)}>
            {panel==="search"?<X size={19}/>:<Search size={19}/>}
          </button>}
          {user ? <>
            <div onFocus={()=>setPanel(null)} onPointerDown={()=>setPanel(null)}>
              <NotificationBell key={user.id+":"+inbox} path={path} inbox={inbox}/>
            </div>
            <button type="button" title="Account and workspaces" aria-label="Account and workspaces"
              aria-expanded={panel==="account"} onClick={e=>toggle("account",e.currentTarget)} className={styles.account}>
              <span className={styles.avatar}>{user.avatar_url?
                <Image src={user.avatar_url} alt="" width={32} height={32}/>:getInitials(user.full_name)}</span>
              <ChevronDown size={15} aria-hidden/>
            </button>
            {panel==="account" && <div className={styles.dropdown}>
              <div className={styles.identity}>
                <strong>{user.full_name}</strong>
                <span>{user.email}</span>
              </div>
              <nav aria-label="Switch workspace">
                {workspaces.length>0 && <strong>Workspaces</strong>}
                {workspaces.map(([label,href])=><Link key={label} href={href} prefetch={false}
                  aria-current={path===href?"page":current===label?"location":undefined}>{label}</Link>)}
                {directory.isError && <button type="button" onClick={()=>void directory.refetch()}>Reload workspaces</button>}
              </nav>
              <div>
                <strong>Account settings</strong>
                {accountLinks.map(([label,href])=><Link key={href} href={href} aria-current={path===href?"page":undefined}>{label}</Link>)}
              </div>
              <button type="button" className="text-destructive" disabled={logoutPending} onClick={handleLogout}>
                <LogOut size={16} aria-hidden/>Sign out
              </button>
            </div>}
          </>:!isLoading && <>
            <Link className={styles.signIn} href="/login">Sign in</Link>
            <Link className={styles.join} href="/register">Get started</Link>
          </>}
        </div>
        {panel==="search" && <form role="search" className={styles.search} onSubmit={e=>{
          e.preventDefault();
          const term=search.current?.value.trim();
          if(!term)return;
          router.push("/search?q="+encodeURIComponent(term));
          setPanel(null);
        }}>
          <label htmlFor="site-search" className="font-medium">Search<FieldMark required={true}/></label>
          <input ref={search} id="site-search" type="search" required placeholder="Search courses, tracks..."/>
          <button type="submit" className={styles.icon} aria-label="Submit search" title="Submit search"><ArrowRight size={18}/></button>
        </form>}
      </div>
    </nav>
  );
}
