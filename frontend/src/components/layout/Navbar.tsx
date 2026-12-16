"use client";

import Link from "next/link";
import Image from "next/image";
import { useRouter, usePathname } from "next/navigation";
import { createContext, useContext, useState, type ReactNode } from "react";
import { Search } from "lucide-react";
import { useAuthStore } from "@/stores/auth.store";
import { logout } from "@/lib/api/auth.api";
import { getInitials } from "@/lib/utils";
import { NotificationBell } from "@/components/notifications/NotificationBell";
import {activeWorkspace} from "@/lib/auth/workspace-contract";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";

const NAV_LINKS = [
  { href: "/courses", label: "Courses" },
  { href: "/tracks", label: "Tracks" },
  { href: "/jobs", label: "Jobs" },
];


export const HeaderProvided=createContext(false);
export function Navbar({marketplace=false,tools,inbox}:{marketplace?:boolean;tools?:ReactNode;inbox?:"career"|"learning"}={}) {
  const nested=useContext(HeaderProvided);
  const { user, isAuthenticated, clearAuth } = useAuthStore();
  const router = useRouter();
  const pathname = usePathname();
  const [search, setSearch] = useState("");
  const [showSiteSearch, setShowSiteSearch] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [logoutPending, setLogoutPending] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  const directory=useWorkspaceDirectory();
  const nav=directory.isError?undefined:directory.data?.navigation;
  const active=user?activeWorkspace(pathname,nav):null;
  const links=nav?.links;

  async function handleLogout() {
    if (logoutPending) return;
    setLogoutPending(true);
    setUserMenuOpen(false);
    setMobileOpen(false);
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

  function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (search.trim()) {
      router.push(`/search?q=${encodeURIComponent(search.trim())}`);
      setSearch("");
      setMobileOpen(false);
    }
  }

  if(nested)return null;
  return (
    <nav aria-label={active?"Workspace header":"Site header"} className="sticky top-0 z-50 w-full border-b border-border bg-background/95 backdrop-blur-sm">
      {logoutError && <div role="alert" className="px-4 py-2 text-sm text-destructive">{logoutError} <button className="underline" disabled={logoutPending} onClick={handleLogout}>Retry sign-out</button></div>}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16 gap-4">

          <Link href={active?.href??"/"} className={marketplace?"shrink-0 text-2xl font-bold text-blue-700 dark:text-blue-300":"flex-shrink-0 text-lg font-bold text-primary tracking-tight hover:opacity-80 transition-opacity"}>
            T-Career
          </Link>

          {tools??(active?<div className="min-w-0 flex-1 border-l border-border pl-3 text-sm font-semibold">
            {active.allowed && active.href?<Link className="hover:text-primary" href={active.href}>{active.name}</Link>:"Account"}
            {active.name==="Course instructor"&&active.allowed&&<Link className="ml-4 hidden text-sm font-normal text-primary sm:inline" href="/instructor/courses">My Courses</Link>}
          </div>:<>
          <div className="hidden md:flex items-center gap-1">
            {isAuthenticated && <span className="px-2 text-xs text-muted-foreground">Browse</span>}
            {NAV_LINKS.map((link) => (
              <Link key={link.href} href={link.href} aria-current={pathname===link.href?"page":undefined} className={`px-3 py-2 rounded-md text-sm font-medium transition-colors duration-150 ${pathname === link.href ? "text-primary bg-primary/8" : "text-muted-foreground hover:text-foreground hover:bg-muted"}`}>
                {link.label}
              </Link>
            ))}
            {marketplace&&<Link href={nav?.language_learner?"/language-learning":"/language-learning/teachers"} className="rounded-md bg-blue-50 px-3 py-2 text-sm font-bold text-blue-800 dark:bg-blue-950 dark:text-blue-200">Language Learning</Link>}
          </div>

          <form onSubmit={handleSearch} className={marketplace?"hidden":"hidden md:flex flex-1 max-w-xs"}>
            <div className="relative w-full">
              <label className="absolute left-3 top-1/2 -translate-y-1/2 text-xs font-medium" htmlFor="desktop-search">Search</label>
              <input id="desktop-search" type="text" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search courses, tracks..." className="w-full h-9 pl-16 pr-3 text-sm rounded-lg border border-input bg-muted/50 text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:bg-background transition-all duration-150" />
            </div>
          </form></>)}

          <div className="flex items-center gap-2">
            {!active&&marketplace&&<button type="button" onClick={()=>setShowSiteSearch(v=>!v)} aria-label="Search the platform" aria-expanded={showSiteSearch} className="grid size-10 place-items-center rounded-md hover:bg-muted"><Search aria-hidden size={18}/></button>}
            {isAuthenticated && user ? (
              <>
                <NotificationBell key={user?.id + ":" + pathname + ":" + inbox} path={pathname} inbox={inbox} />

                <div className="relative" onKeyDown={e=>{if(e.key==="Escape")setUserMenuOpen(false)}}>
                  <span id="account-workspaces-hint" className="sr-only">Open your account menu and switch workspaces</span>
                  <button title="Account and workspaces" aria-describedby="account-workspaces-hint" aria-expanded={userMenuOpen} onClick={() => setUserMenuOpen(!userMenuOpen)} className="flex items-center gap-2 p-1 rounded-lg hover:bg-muted transition-colors duration-150">
                    <div className="w-8 h-8 rounded-full bg-primary/10 text-primary flex items-center justify-center text-xs font-semibold overflow-hidden flex-shrink-0">
                      {user.avatar_url ? (
                        <Image src={user.avatar_url} alt={user.full_name} width={32} height={32} className="w-full h-full object-cover" />
                      ) : (
                        getInitials(user.full_name)
                      )}
                    </div>
                    <svg className="hidden lg:block w-3.5 h-3.5 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
                    </svg>
                  </button>

                  {userMenuOpen && (
                    <>
                      <div className="fixed inset-0 z-40" onClick={() => setUserMenuOpen(false)} />
                      <div className="absolute max-h-[75vh] overflow-y-auto right-0 top-11 w-52 bg-background border border-border rounded-xl shadow-lg z-50 overflow-hidden animate-scale-in">
                        <div className="px-4 py-3 border-b border-border">
                          <p className="text-sm font-medium truncate">{user.full_name}</p>
                          <p className="text-xs text-muted-foreground truncate">{user.email}</p>
                        </div>
                        <div className="py-1">
                          {links&&<nav aria-label="Switch workspace" className="border-b border-border p-2"><strong className="block px-2 pb-1 text-xs text-muted-foreground">Workspaces</strong>{!!nav?.departments?.length&&<Link href="/departments" className="block rounded px-2 py-2 text-sm hover:bg-muted" aria-current={pathname==="/departments"?"page":undefined} onClick={()=>setUserMenuOpen(false)}>Department workspace</Link>}{Object.entries(links).map(([name,href])=><Link key={href} aria-current={pathname===href?"page":undefined} className="block rounded px-2 py-2 text-sm hover:bg-muted" href={href} onClick={()=>setUserMenuOpen(false)}>{name}</Link>)}</nav>}
                          {directory.isError&&<button type="button" onClick={()=>void directory.refetch()}>Reload workspaces</button>}
                        </div>
                        <div className="border-t border-border py-1">
                          <strong className="block px-4 py-1 text-xs text-muted-foreground">Account settings</strong>
                          <Link href="/settings/notifications" onClick={() => setUserMenuOpen(false)} className="flex items-center gap-2 px-4 py-2 text-sm text-foreground hover:bg-muted transition-colors">Notification settings</Link>
                          <Link href="/settings/privacy" onClick={() => setUserMenuOpen(false)} className="flex items-center gap-2 px-4 py-2 text-sm text-foreground hover:bg-muted transition-colors">Privacy settings</Link>
                          <button onClick={handleLogout} className="w-full flex items-center gap-2 px-4 py-2 text-sm text-destructive hover:bg-destructive/10 transition-colors">
                            Sign out
                          </button>
                        </div>
                      </div>
                    </>
                  )}
                </div>

                {!active&&<button onClick={() => setMobileOpen(!mobileOpen)} className="md:hidden p-2 rounded-lg hover:bg-muted transition-colors" aria-label="Menu">
                  <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    {mobileOpen ? <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" /> : <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />}
                  </svg>
                </button>}
              </>
            ) : (
              <>
                <Link href="/login" className="hidden sm:block px-3 py-2 text-sm font-medium text-muted-foreground hover:text-foreground transition-colors duration-150">
                  Sign in
                </Link>
                <Link href="/register" className="px-4 py-2 text-sm font-medium bg-primary text-primary-foreground rounded-lg hover:bg-primary-600 transition-colors duration-150">
                  Get started
                </Link>
                <button onClick={() => setMobileOpen(!mobileOpen)} className="sm:hidden p-2 rounded-lg hover:bg-muted transition-colors">
                  <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    {mobileOpen ? <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" /> : <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />}
                  </svg>
                </button>
              </>
            )}
          </div>
        </div>

        {!active&&<div className={marketplace?(showSiteSearch?"pb-3":"hidden"):"md:hidden pb-3"}>
          <form onSubmit={handleSearch}>
            <div className="relative">
              <label className="absolute left-3 top-1/2 -translate-y-1/2 text-xs font-medium" htmlFor="mobile-search">Search</label>
              <input id="mobile-search" type="text" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search courses, tracks..." className="w-full h-9 pl-16 pr-3 text-sm rounded-lg border border-input bg-muted/50 text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:bg-background transition-all" />
            </div>
          </form>
        </div>}

        {!active&&mobileOpen && (
          <div className="md:hidden border-t border-border py-3 space-y-1 animate-slide-down">
            {isAuthenticated && <p className="px-3 text-xs text-muted-foreground">Browse</p>}
            {NAV_LINKS.map((link) => (
              <Link key={link.href} href={link.href} onClick={() => setMobileOpen(false)} className="block px-3 py-2.5 rounded-lg text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">
                {link.label}
              </Link>
            ))}
            {!isAuthenticated && (
              <Link href="/login" onClick={() => setMobileOpen(false)} className="block px-3 py-2.5 rounded-lg text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">
                Sign in
              </Link>
            )}
          </div>
        )}
      </div>
    </nav>
  );
}
