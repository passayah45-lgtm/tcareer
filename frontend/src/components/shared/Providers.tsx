"use client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { isAxiosError } from "axios";
import { useAuthStore } from "@/stores/auth.store";
import { getMe, refreshToken } from "@/lib/api/auth.api";
import { currentSession, getAccessToken, SESSION_EVENT, sessionGeneration } from "@/lib/api/client";
import { ToastContainer } from "@/components/shared/Toast";
import Link from "next/link";
import {Navbar, WorkspaceMemory} from "@/components/layout/Navbar";
import {activeWorkspace} from "@/lib/auth/workspace-contract";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import {messages} from "@/lib/api/friendly-error";

export function PersonalCareerBoundary({children}:{children:React.ReactNode}){
  const path=usePathname();
  const {user,isLoading}=useAuthStore();
  const query=useWorkspaceDirectory();
  const nav=query.isError?undefined:query.data?.navigation;
  const route=activeWorkspace(path,nav);
  // These layouts already handle their own redirect and access-denied states.
  if(path.startsWith("/verify/"))return <><Navbar/>{children}</>;
  if(!route || path.startsWith("/reviewer/") || path==="/instructor/dashboard")return children;
  if(isLoading || (user && query.isLoading))return <p role="status" className="p-6">Checking your session...</p>;
  const career=route.name==="Personal career";
  if(!user && !career && !path.startsWith("/ai"))return children;
  if(user && route.allowed)return /^\/(ai|onboarding|learn|subscribe|payment)(\/|$)/.test(path)?<><Navbar/>{children}</>:children;
  return <><Navbar/><section className="mx-auto max-w-3xl space-y-4 px-4 py-10">
    <h1 className="text-2xl font-bold">{career?"Personal career workspace":"Workspace access"}</h1>
    {!user?<Link className="btn-base btn-primary" href={"/login?next="+encodeURIComponent(path)}>Sign in to continue</Link>:
      query.isError?<><p role="alert">We could not check workspace access.</p><button className="btn-base btn-secondary" onClick={()=>void query.refetch()}>Retry</button></>:
      path==="/staff/invitations"?<p role="status">No current staff invitations are available for this account.</p>:
      path==="/recruiter/dashboard" && user.role==="recruiter"?
        <p role="status">Your account is ready. Ask your organisation administrator for an invitation and recruiting access.</p>:
      <p role="alert">{path.startsWith("/language-learning/languages/")?"This workspace is not available.":messages[403]}</p>}
    {career?<Link href="/jobs" className="btn-base btn-secondary">Browse jobs</Link>:nav&&<Link href={nav.home} className="btn-base btn-secondary">Return to my workspace</Link>}
  </section></>;
}
function AuthInitializer({ children }: { children: React.ReactNode }) {
  const { setAuth, clearAuth, setLoading, isLoading } = useAuthStore();
  const path = usePathname();
  useEffect(() => {
    let active = true;
    const at = sessionGeneration();
    const valid = () => active && currentSession(at);
    function resetDocument() {
      document.documentElement.style.visibility = "hidden";
      clearAuth();
      window.location.reload();
    }
    function storage(event: StorageEvent) {
      if (event.key === SESSION_EVENT || event.key === null) resetDocument();
    }
    function hide(event: PageTransitionEvent) {
      if (event.persisted) document.documentElement.style.visibility = "hidden";
    }
    function restore(event: PageTransitionEvent) {
      if (event.persisted) resetDocument();
    }
    window.addEventListener("storage", storage);
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", restore);
    async function initAuth() {
      try {
        const tokens = await refreshToken();
        if (!valid()) return;
        const user = await getMe();
        if (valid()) setAuth(user, tokens.access);
      } catch (error) {
        const currentPath = window.location.pathname;
        const englishPrivate = currentPath === "/language-learning" || currentPath.startsWith("/language-learning/placement") ||
          currentPath === "/instructor/language-teaching" || currentPath === "/platform/english-reviews";
        if (valid() && englishPrivate && localStorage.getItem(SESSION_EVENT)?.startsWith("in:") &&
            isAxiosError(error) && [400,401].includes(error.response?.status ?? 0)) {
          window.location.replace("/login?reason=session-ended&next=" + encodeURIComponent(currentPath));
          active = false;
          return;
        }
        if (valid() && !getAccessToken()) clearAuth();
      }
      finally { if (valid()) setLoading(false); }
    }
    initAuth();
    return () => {
      active = false;
      window.removeEventListener("storage", storage);
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", restore);
    };
  }, [setAuth, clearAuth, setLoading]);
  if (isLoading && (path === "/login" || path === "/register")) {
    return <p role="status" className="p-6 text-center">Checking your session...</p>;
  }
  return <>{children}</>;
}
function AccountScope({ children }: { children: React.ReactNode }) {
  // AccountScope is remounted on sign-out or identity change.
  const [name,remember]=useState<string>();
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { staleTime: 60 * 1000, retry: 1 } } }));
  useEffect(() => () => client.clear(), [client]);
  return (
    <QueryClientProvider client={client}>
        <WorkspaceMemory.Provider value={{name,remember}}>{children}</WorkspaceMemory.Provider>
        <ToastContainer />
    </QueryClientProvider>
  );
}
export function Providers({ children }: { children: React.ReactNode }) {
  const owner = useAuthStore(state => state.user?.id ?? "guest");
  return <AuthInitializer><AccountScope key={owner}>{children}</AccountScope></AuthInitializer>;
}
