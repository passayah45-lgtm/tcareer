"use client";

import {useEffect, useRef, useState} from "react";
import {useQuery} from "@tanstack/react-query";
import {useRouter} from "next/navigation";
import {Bell, CheckCheck, ChevronLeft, ChevronRight, LoaderCircle, X} from "lucide-react";
import {useAuthStore} from "@/stores/auth.store";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import {isSafeInternalPath} from "@/lib/auth/role-redirects";
import {getNotifications, markAllRead, markRead} from "@/lib/api/notifications.api";

const labels: Record<string,string> = {
  all:"All notifications", account:"Account", learning:"Learning", language:"Language learning",
  career:"Career", recruitment:"Recruitment", organization:"Organization",
  staff:"Staff and governance", department:"Department", platform:"Platform administration",
};

// A display filter only. Every row and every action is authorized on the server.
function defaultContext(path:string) {
  if (path.startsWith("/staff/") || path === "/platform/staff") return "staff";
  if (path.startsWith("/departments")) return "department";
  if (path.startsWith("/platform/")) return "platform";
  if (/^\/(language-learning|instructor\/language-teaching)(\/|$)/.test(path)) return "language";
  if (/^\/(recruiter|ai\/recruiter)(\/|$)/.test(path)) return "recruitment";
  if (path.startsWith("/organization")) return "organization";
  if (/^\/(applications|jobs|saved-jobs|career-profile|portfolio|resumes?|ai\/career)(\/|$)/.test(path)) return "career";
  if (/^\/(dashboard|courses|instructor|learn|tracks|certificates|reviewer|quiz)(\/|$)/.test(path)) return "learning";
  return "account";
}

export function NotificationBell({path,inbox}:{path:string;inbox?:"career"|"learning"}) {
  const initial = inbox ?? defaultContext(path);
  const {user,isAuthenticated} = useAuthStore();
  const router = useRouter();
  const directory = useWorkspaceDirectory();
  const [open,setOpen] = useState(false);
  const [choice,setChoice] = useState(initial);
  const [page,setPage] = useState(1);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState("");
  const container = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const context = open ? choice : initial;
  const query = useQuery({
    queryKey:["inbox",user?.id,context,open ? page : 1,open],
    queryFn:({signal})=>getNotifications(context,open ? page : 1,signal),
    enabled:!!user && isAuthenticated, retry:false, gcTime:0, staleTime:0,
    refetchInterval:60000, refetchOnWindowFocus:"always",
  });
  const data = query.isError || query.isFetching ? undefined : query.data;
  const count = data?.unread_count ?? 0;

  useEffect(()=>{
    if (!open) return;
    function outside(event:Event) {
      if (!container.current?.contains(event.target as Node)) setOpen(false);
    }
    function hide() {if (document.hidden) setOpen(false);}
    document.addEventListener("pointerdown",outside);
    document.addEventListener("focusin",outside);
    document.addEventListener("visibilitychange",hide);
    return ()=>{
      document.removeEventListener("pointerdown",outside);
      document.removeEventListener("focusin",outside);
      document.removeEventListener("visibilitychange",hide);
    };
  },[open]);

  function close() {
    setOpen(false);
    trigger.current?.focus();
  }

  async function act(id?:string) {
    if (busy || !data) return;
    setBusy(true);
    setError("");
    try {
      const destination = id ? await markRead(id,context) : await markAllRead(context).then(()=>"");
      if (destination && isSafeInternalPath(destination)) {
        if (destination === "/staff/invitations") await directory.refetch();
        if (container.current && user?.id === useAuthStore.getState().user?.id) {
          close();
          router.push(destination);
        }
      }
    } catch {
      setError("This update could not be opened. Check your connection or refresh your notifications.");
    } finally {
      if (container.current) await query.refetch();
      setBusy(false);
    }
  }

  if (!isAuthenticated || !user) return null;
  return <div ref={container} className="relative" onKeyDown={e=>{if(e.key==="Escape") close();}}>
    <button ref={trigger} type="button" aria-label="Notifications" title={labels[context]+" notifications"}
      aria-expanded={open} onClick={()=>{setPage(1);setChoice(initial);setError("");setOpen(!open);}}
      className="relative flex h-10 w-10 items-center justify-center rounded-full hover:bg-muted">
      <Bell size={19} aria-hidden/>
      {count>0 && <span className="absolute right-0 top-0 min-w-4 rounded-full bg-red-600 px-1 text-xs text-white">{count>99?"99+":count}</span>}
    </button>
    {open && <section aria-label="Notifications" className="fixed inset-x-2 top-16 z-50 max-h-[80dvh] overflow-auto rounded-lg border bg-background shadow-lg sm:absolute sm:inset-x-auto sm:right-0 sm:top-12 sm:w-96">
      <header className="flex items-center justify-between px-4 pt-3">
        <h2 className="font-semibold">Notifications</h2>
        <button type="button" aria-label="Close notifications" title="Close" onClick={close} className="p-2"><X size={18}/></button>
      </header>
      <label className="block border-b px-4 pb-3 text-sm font-medium">View
        <select value={context} onChange={e=>{setPage(1);setError("");setChoice(e.target.value);}}
          className="mt-1 block min-h-10 w-full rounded-md border bg-background px-2 text-sm">
          {Object.entries(labels).map(([value,label])=><option key={value} value={value}>{label}{data?.unread_by_context?.[value] ? " ("+data.unread_by_context[value]+")":""}</option>)}
        </select>
      </label>
      {(query.isError || error) && <div role="alert" className="p-4 text-sm">{error || "Notifications unavailable."}
        <button className="ml-2 font-medium text-primary" onClick={()=>{setError("");void query.refetch();}}>Retry</button>
      </div>}
      {query.isFetching && <div role="status" className="flex gap-2 p-4 text-sm"><LoaderCircle className="animate-spin" size={18}/>Loading notifications...</div>}
      {data && <>
        <div className="flex items-center justify-between px-4 py-2 text-xs">
          <span role="status">{count} unread</span>
          {count>0 && <button disabled={busy} className="flex items-center gap-1 py-2 font-medium text-primary" onClick={()=>void act()}><CheckCheck size={16}/>Mark all read</button>}
        </div>
        {!data.notifications.length && <p className="px-4 pb-6 pt-3 text-sm text-muted-foreground">No notifications in this view.</p>}
        {data.notifications.map(n=>{
          const content=<>
            <span className="flex flex-wrap items-center justify-between gap-1 text-xs text-muted-foreground">
              {labels[n.context_name]}{!n.is_read && <span className="font-semibold text-primary">Unread</span>}
              <time dateTime={n.created_at}>{new Date(n.created_at).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"})}</time>
            </span>
            <strong className="mt-1 block text-sm">{n.title}</strong>
            <span className="mt-1 block text-sm text-muted-foreground">{n.body}</span>
          </>;
          const style="block w-full break-words border-t px-4 py-3 text-left";
          return n.unavailable || (n.is_read && !n.action_url)
            ? <div key={n.id} className={style}>{content}</div>
            : <button type="button" disabled={busy} key={n.id} onClick={()=>void act(n.id)}
              className={style+" hover:bg-muted "+(!n.is_read?"bg-primary/5":"")}>{content}</button>;
        })}
      </>}
      {(page>1 || data?.has_next) && <footer className="flex items-center justify-between border-t px-4 py-2 text-sm">
        <button aria-label="Previous notifications" title="Previous" disabled={page===1} onClick={()=>setPage(page-1)} className="p-2 disabled:opacity-40"><ChevronLeft size={18}/></button>
        Page {page}
        <button aria-label="Next notifications" title="Next" disabled={!data?.has_next} onClick={()=>setPage(page+1)} className="p-2 disabled:opacity-40"><ChevronRight size={18}/></button>
      </footer>}
    </section>}
  </div>;
}
