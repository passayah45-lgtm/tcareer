"use client";

import {useQuery} from "@tanstack/react-query";
import {useAuthStore} from "@/stores/auth.store";
import {friendlyError} from "@/lib/api/friendly-error";
import {ListChecks,Clock,CheckCheck,Percent,MessageSquareText,CircleX} from "lucide-react";
import Link from "next/link";
import { Navbar } from "@/components/layout/Navbar";
import { getReviewerDashboard } from "@/lib/api/courses.api";

export default function ReviewerDashboardPage() {
  const user=useAuthStore(s=>s.user);
  const query=useQuery({queryKey:["reviewer-dashboard",user?.id],queryFn:getReviewerDashboard,retry:false,gcTime:0});
  const dashboard=query.data,loading=query.isLoading,error=query.isError?friendlyError(query.error):null;

  return (
    <>
      <Navbar />
      <main className="max-w-6xl mx-auto px-4 py-8 space-y-6">
        <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-sm font-semibold text-primary">Academic review</p>
            <h1 className="text-2xl md:text-3xl font-bold">Reviewer dashboard</h1>
            <p className="text-sm text-muted-foreground mt-1">Review assignments and recent decisions.</p>
          </div>
          <Link className="btn-base btn-primary" href="/reviewer/queue"><ListChecks size={18} aria-hidden/>Open queue</Link>
          {dashboard?.can_assign_platform_content && <Link className="btn-base btn-secondary" href="/reviewer/queue?filter=all">Assign a lesson</Link>}
        </div>

        {loading ? (
          <div className="h-40 rounded-xl bg-muted animate-pulse" />
        ) : error ? (
          <div role="alert"><p>{error.message}</p>{error.retryable && <button type="button" className="btn-base btn-secondary" onClick={()=>void query.refetch()}>Try again</button>}</div>
        ) : dashboard ? (
          <div className="grid gap-4 md:grid-cols-3">
            {([
              ["Total assignments", dashboard.metrics.total, "all", ListChecks],
              ["Overdue", dashboard.metrics.overdue, "overdue", Clock],
              ["Completed", dashboard.metrics.completed, "completed", CheckCheck],
              ["Approval rate", `${dashboard.metrics.approval_rate}%`, "all&status=approved", Percent],
              ["Changes requested", dashboard.metrics.changes_requested, "all&status=changes_requested", MessageSquareText],
              ["Rejected", dashboard.metrics.rejected, "all&status=rejected", CircleX],
            ] as const).map(([label, value, filter, Icon]) => (
              <Link key={label} href={`/reviewer/queue?filter=${filter}`} className="rounded-lg border bg-card p-4 hover:border-primary focus-visible:outline-primary">
                <span className="flex items-center gap-2 font-medium"><Icon size={18} aria-hidden/>{label}</span>
                <strong className="block mt-2 text-2xl">{value}</strong>
                {label==="Approval rate" && <small className="text-muted-foreground">Approved assignments out of all assignments</small>}
              </Link>
            ))}
          </div>
        ) : null}
      </main>
    </>
  );
}
