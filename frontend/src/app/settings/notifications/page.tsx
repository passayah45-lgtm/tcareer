"use client";

import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { ArrowLeft, Mail, SlidersHorizontal } from "lucide-react";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import { Navbar } from "@/components/layout/Navbar";
import {
  getEmailDeliveryHistory,
  getNotificationPreferences,
  resubscribeCategory,
  unsubscribeCategory,
  updateNotificationPreferences,
  type NotificationPreference,
} from "@/lib/api/notifications.api";
import { useAuthStore } from "@/stores/auth.store";

export default function NotificationSettingsPage() {
  const user = useAuthStore(s=>s.user);
  return <AccountNotifications key={user?.id}/>;
}

function AccountNotifications() {
  const nav=useWorkspaceDirectory().data?.navigation;
  const { isAuthenticated, user } = useAuthStore();
  const [preferences, setPreferences] = useState<NotificationPreference[]>([]);
  const [suppressed, setSuppressed] = useState<string[]>([]);
  const historyQuery = useQuery({
    queryKey: ["delivery-history", user?.id],
    queryFn: () => getEmailDeliveryHistory(),
    enabled: !!user && isAuthenticated, retry: false, gcTime: 0,
    refetchInterval: 60000, refetchOnWindowFocus: "always",
  });
  const history = historyQuery.isError ? [] : historyQuery.data?.deliveries ?? [];
  const [reading, setReading] = useState("");
  const [messageError, setMessageError] = useState(false);
  const request = useRef(0);
  async function viewMessage(id:string) {
    const current = ++request.current;
    setReading("");
    setMessageError(false);
    if (reading === id) return;
    const latest = await historyQuery.refetch();
    if (current !== request.current) return;
    if (latest.isError || !latest.data?.deliveries.some(item=>item.id===id && item.message)) {
      setMessageError(true);
    } else setReading(id);
  }
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const historyHeading = useRef<HTMLHeadingElement>(null);
  const focusedHistory = useRef(false);

  useEffect(() => {
    if (loading || !isAuthenticated || error || focusedHistory.current ||
        window.location.hash !== "#email-delivery-history" || !historyHeading.current) return;
    historyHeading.current.focus({preventScroll: true});
    historyHeading.current.scrollIntoView({block: "start", behavior: "instant"});
    focusedHistory.current = true;
  }, [loading, isAuthenticated, error]);

  async function load() {
    setLoading(true);
    try {
      const prefData = await getNotificationPreferences();
      setPreferences(prefData.preferences);
      setSuppressed(prefData.suppressed_categories);
      setError("");
    } catch {
      setError("Unable to load notification settings.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (isAuthenticated) void load();
      else setLoading(false);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [isAuthenticated]);

  async function toggleEmail(pref: NotificationPreference) {
    if (pref.category === "security") return;
    const next = !pref.email_enabled;
    setPreferences((items) => items.map((item) => item.category === pref.category ? { ...item, email_enabled: next } : item));
    try {
      await updateNotificationPreferences([{ category: pref.category, email_enabled: next }]);
      if (next) await resubscribeCategory(pref.category);
      else await unsubscribeCategory(pref.category);
      await load();
    } catch {
      setError("Unable to update notification preference.");
      await load();
    }
  }

  async function toggleInApp(pref: NotificationPreference) {
    if (pref.category === "security") return;
    const next = !pref.in_app_enabled;
    setPreferences((items) => items.map((item) => item.category === pref.category ? { ...item, in_app_enabled: next } : item));
    try {
      await updateNotificationPreferences([{ category: pref.category, in_app_enabled: next }]);
      await load();
    } catch {
      setError("Unable to update notification preference.");
      await load();
    }
  }

  return (
    <>
      <Navbar />
      <main className="max-w-5xl mx-auto px-4 py-8 space-y-6">
        <div>
          {user && nav && nav.home!=="/settings/notifications" && <Link className="btn-base btn-outline mb-3" href={nav.home}><ArrowLeft aria-hidden size={16}/>Back to my workspace</Link>}
          <h1 className="text-2xl font-bold">Notification settings</h1>
          <p className="text-sm text-muted-foreground mt-1">Manage email preferences, unsubscribe state, and delivery history.</p>
        </div>

        {!isAuthenticated && <div className="alert-error">Sign in to manage notification settings.</div>}
        {error && <div className="alert-error">{error}</div>}
        {isAuthenticated && (loading ? (
          <div className="h-64 bg-muted rounded-xl animate-pulse" />
        ) : (
          <>
            <section className="border-t border-border pt-4">
              <h2 className="font-semibold mb-4 flex items-center gap-2"><SlidersHorizontal aria-hidden size={18}/>Preferences</h2>
              <div className="divide-y divide-border">
                {preferences.map((pref) => (
                  <div key={pref.category} className="py-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
                    <div>
                      <p className="font-medium text-sm">{pref.category_display}</p>
                      <p className="text-xs text-muted-foreground">
                        {pref.category === "security" ? "Always enabled for account protection." : suppressed.includes(pref.category) ? "Email is currently suppressed." : "Choose how T-Career contacts you."}
                      </p>
                    </div>
                    <div className="flex gap-4">
                      <label className="flex items-center gap-2 text-sm">
                        <input type="checkbox" checked={pref.in_app_enabled} disabled={pref.category === "security"} onChange={() => void toggleInApp(pref)} />
                        In-app
                      </label>
                      <label className="flex items-center gap-2 text-sm">
                        <input type="checkbox" checked={pref.email_enabled} disabled={pref.category === "security"} onChange={() => void toggleEmail(pref)} />
                        Email
                      </label>
                    </div>
                  </div>
                ))}
              </div>
            </section>

            <section className="border-t border-border pt-4">
              <h2 ref={historyHeading} id="email-delivery-history" tabIndex={-1} style={{scrollMarginTop:"6rem"}} className="font-semibold mb-4"><Mail className="inline mr-2" aria-hidden size={18}/>Email delivery history</h2>
              {messageError && <p role="alert">This message is no longer available.</p>}
              {historyQuery.isError ? (
                <button className="btn-base btn-outline" onClick={()=>void historyQuery.refetch()}>Retry email history</button>
              ) : historyQuery.isPending ? <p role="status">Loading email history...</p> : history.length === 0 ? (
                <p className="text-sm text-muted-foreground">No email delivery records yet.</p>
              ) : (
                <div className="space-y-3">
                  {history.map((delivery) => (
                    <div key={delivery.id} className="rounded-lg border border-border p-4">
                      <div className="flex flex-col gap-2 md:flex-row md:items-start md:justify-between">
                        <div>
                          <p className="text-sm font-medium">{delivery.subject}</p>
                          <p className="text-xs text-muted-foreground">{delivery.category_display} · {new Date(delivery.created_at).toLocaleString()}</p>
                        </div>
                        <span className="badge capitalize">{delivery.status}</span>
                      </div>
                      <p className="mt-2 text-xs text-muted-foreground">
                        {delivery.sent_at ? "Sent: " + new Date(delivery.sent_at).toLocaleString() : delivery.status === "failed" ? "We could not send this email." : "Not sent"}
                      </p>
                      {delivery.message && (
                        <details open={reading===delivery.id} className="mt-3 border-t border-border pt-1">
                          <summary onClick={e=>{e.preventDefault();void viewMessage(delivery.id);}}
                            className="w-fit cursor-pointer rounded py-3 text-sm font-medium text-primary focus-visible:outline focus-visible:outline-2">
                            Read message<span className="sr-only">: {delivery.subject}</span>
                          </summary>
                          {reading===delivery.id && !historyQuery.isFetching && <>
                          <p className="max-w-prose whitespace-pre-wrap break-words text-sm leading-relaxed">{delivery.message.body}</p>
                          {["/instructor/language-teaching", "/language-learning/lessons", "/instructor/language-teaching/lessons"].includes(delivery.message.action_url) && (
                            <Link href={delivery.message.action_url} className="mt-2 inline-block rounded py-2 text-sm font-medium text-primary underline focus-visible:outline focus-visible:outline-2">
                              {delivery.message.action_url === "/instructor/language-teaching" ? "Open Teacher Workspace" : "Open My Lessons"}
                            </Link>
                          )}
                          </>}
                        </details>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        ))}
      </main>
    </>
  );
}
