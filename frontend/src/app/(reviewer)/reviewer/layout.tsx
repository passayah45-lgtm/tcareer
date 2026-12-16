"use client";
import Link from "next/link";
import {usePathname} from "next/navigation";
import {Navbar} from "@/components/layout/Navbar";
import {useWorkspaces} from "@/lib/auth/workspaces";
import {useAuthStore} from "@/stores/auth.store";
import {friendlyError} from "@/lib/api/friendly-error";

export default function ReviewerLayout({children}:{children:React.ReactNode}){
  const auth=useAuthStore();
  const access=useWorkspaces();
  const path=usePathname();
  if(auth.isLoading || (auth.user && access.isLoading))return <main role="status" className="p-8">Loading workspace...</main>;
  if(auth.user && !access.isError && access.data?.["LMS Review"])return children;
  const failure=access.isError?friendlyError(access.error):null;
  return <><Navbar/><main className="mx-auto max-w-3xl space-y-4 px-4 py-10">
    <h1 className="text-2xl font-bold">LMS Review</h1>
    {!auth.user?<Link className="btn-base btn-primary" href={"/login?next="+encodeURIComponent(path)}>Sign in to continue</Link>:
      <p role="alert">{failure?.message??"You do not have access to the reviewer workspace."}</p>}
    {failure?.retryable && <button type="button" className="btn-base btn-secondary" onClick={()=>void access.refetch()}>Try again</button>}
  </main></>;
}
