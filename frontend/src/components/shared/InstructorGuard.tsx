"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore } from "@/stores/auth.store";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
export function InstructorGuard({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading:checking } = useAuthStore();
  const access=useWorkspaceDirectory();
  const isLoading=checking || (isAuthenticated && access.isLoading);
  const nav=access.isError?undefined:access.data?.navigation;
  const router = useRouter();
  useEffect(() => {
    if (!isLoading && !isAuthenticated) router.push("/login");
    if (!isLoading && isAuthenticated && !nav?.links["Course instructor"]) {
      router.replace(nav?.home??"/settings/notifications");
    }
  }, [isLoading, isAuthenticated, nav, router]);
  if (isLoading) return <div className="min-h-screen flex items-center justify-center"><div className="w-7 h-7 border-2 border-primary border-t-transparent rounded-full animate-spin" /></div>;
  if (!isAuthenticated || !nav?.links["Course instructor"]) return null;
  return <>{children}</>;
}
