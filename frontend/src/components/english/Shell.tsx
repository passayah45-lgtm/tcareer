"use client";
import Link from "next/link";
import {usePathname} from "next/navigation";
import type {ReactNode} from "react";
import {Navbar} from "@/components/layout/Navbar";
import {useAuthStore} from "@/stores/auth.store";
import {friendlyError,messages} from "@/lib/api/friendly-error";
import {EnglishNav} from "./EnglishNav";
import ui from "./WorkspaceUI.module.css";
import styles from "./Marketplace.module.css";

export const input = "input block w-full min-w-0 mt-1";
export const button = "btn-base btn-primary disabled:opacity-60";
export const textLink = "text-primary underline underline-offset-4";
export const titleCase = (s:string) => s.replaceAll("_"," ").replace(/^./,c=>c.toUpperCase());
export const money = (v:string,c:string) => Reflect.apply(new Intl.NumberFormat("en",{style:"currency",currency:c}).format,undefined,[v]) as string;
export const queryPolicy = {retry:false,gcTime:0,staleTime:0} as const;
export function Shell({title,children,role,header}:{title:string;children:ReactNode;role?:"instructor"|"student"|"signed-in";header?:ReactNode}) {
  const {user,isLoading} = useAuthStore();
  const path=usePathname();
  const directory=path==="/language-learning/teachers";
  const classroom=path.endsWith("/classroom")&&path.includes("/lessons/");
  const editorial=path==="/language-learning/academic"||path==="/language-learning/career-english/manage";
  return <>{!classroom&&<Navbar marketplace={directory}/>}<section data-study-workspace={editorial||undefined} data-classroom-route={classroom||undefined} className={directory?styles.shell:classroom?"mx-auto max-w-5xl px-4 py-7 sm:px-6":ui.workspace}>
    {!classroom&&<EnglishNav/>}{header??<h1 className="mt-7 mb-5 text-2xl font-semibold">{title}</h1>}
    {role && isLoading?<p role="status">Checking account...</p>:role && !user?<Link className={textLink} href={"/login?next="+encodeURIComponent(path)}>Sign in to continue</Link>:
      role && role!=="signed-in" && user?.role!==role?<p role="alert">{messages[403]}</p>:<div key={user?.id ?? "public"}>{children}</div>}
  </section></>;
}
export function Failure({error,retry}:{error:unknown;retry?:()=>void}) {
  const feedback=friendlyError(error);
  return <div role="alert" className="my-4 border-l-4 border-amber-500 bg-muted p-4"><p>{feedback.message}</p>
    {retry && feedback.retryable && <button type="button" className={textLink} onClick={retry}>Retry</button>}</div>;
}
export function Pager({page,count,set}:{page:number;count:number;set:(n:number)=>void}) {
  const last=Math.ceil(count/12);
  return last>1?<nav aria-label="Result pages" className="mt-5 flex items-center gap-4">
    <button disabled={page===1} onClick={()=>set(page-1)}>Previous</button><span>{page} of {last}</span>
    <button disabled={page>=last} onClick={()=>set(page+1)}>Next</button></nav>:null;
}
