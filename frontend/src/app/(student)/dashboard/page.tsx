"use client";

import { Suspense, useEffect } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, BriefcaseBusiness, CalendarDays, GraduationCap, LayoutDashboard, RefreshCw } from "lucide-react";
import { Navbar } from "@/components/layout/Navbar";
import {AccountPhoto} from "@/components/shared/AccountPhoto";
import { useAuthStore } from "@/stores/auth.store";
import { getLearnerHome } from "@/lib/api/student-career.api";
import { getDashboardPathForUser } from "@/lib/auth/role-redirects";
import { Today, Learning, Career, date } from "./areas";
import styles from "./home.module.css";

const sections = [
  { label: "Today", icon: LayoutDashboard, key: "today", href: "/dashboard" },
  { label: "Learning", icon: GraduationCap, key: "learning", href: "/dashboard?view=learning" },
  { label: "Career", icon: BriefcaseBusiness, key: "career", href: "/dashboard?view=career" },
];

function Home() {
  const router = useRouter();
  const params = useSearchParams();
  const { user, isAuthenticated, isLoading } = useAuthStore();
  const section = sections.find(item => item.key === params.get("view")) ?? sections[0];
  const requested = Number(params.get("course_page"));
  const page = section.key === "learning" && Number.isSafeInteger(requested) && requested > 0 ? requested : 1;
  const allowed = !isLoading && isAuthenticated && user?.role === "student";

  useEffect(() => {
    if (isLoading) return;
    if (!isAuthenticated) router.replace("/login?next=" + encodeURIComponent(location.pathname + location.search));
    else if (!allowed) router.replace(getDashboardPathForUser(user));
  }, [allowed, isAuthenticated, isLoading, router, user]);

  const query = useQuery({
    queryKey: ["learner-home", user?.id, page],
    queryFn: ({signal}) => getLearnerHome(page, signal),
    enabled: allowed, gcTime: 0, retry: false, staleTime: 0,
    refetchOnWindowFocus: "always", refetchInterval: 60000,
  });
  const data = query.data;
  if (!allowed) return <p role="status">Checking access...</p>;
  return <>
    <Navbar inbox={section.key === "career" ? "career" : "learning"} />
    <div className={styles.home}>
      <div className={styles.wrap}>
        <header className={styles.header}>
          <Link href="/profile" aria-label="My profile" className="flex min-w-0 items-center gap-3">
            <AccountPhoto user={user} size={48}/>
            <div className="min-w-0 break-words">
            <h1>Career dashboard</h1>
            {user.full_name && <p>Welcome back, {user.full_name.split(" ")[0]}</p>}
            </div>
          </Link>
          {data && !query.isError && <span><CalendarDays size={17} />
            {date(data.schedule.now, data.schedule.zone, { weekday:"long", day:"numeric", month:"long" })}
          </span>}
        </header>
        <nav aria-label="Dashboard sections" className={styles.tabs}>
          {sections.map(({ label, icon:Icon, key, href }) =>
            <Link key={key} href={href} aria-current={key === section.key ? "page" : undefined}>
              <Icon size={18}/>{label}
            </Link>)}
        </nav>
        {query.isError ? <div role="alert" className={styles.issue}>
          <AlertCircle/> We couldn’t load your dashboard.
          <button className={styles.action} onClick={() => void query.refetch()} disabled={query.isFetching}>
            <RefreshCw size={16}/>Retry
          </button>
          <div className={styles.links}>
            <Link href="/language-learning/lessons">My lessons</Link>
            <Link href="/courses">Courses</Link>
            <Link href="/applications">Applications</Link>
          </div>
        </div> : !data ? <p role="status">Loading your dashboard...</p> :
          section.key === "learning" ? <Learning d={data}/> :
          section.key === "career" ? <Career d={data}/> : <Today d={data}/>}
      </div>
    </div>
  </>;
}

export default function StudentDashboard() {
  return <Suspense fallback={<p role="status">Loading dashboard...</p>}><Home/></Suspense>;
}
