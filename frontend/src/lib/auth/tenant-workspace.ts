"use client";
import {useQuery} from "@tanstack/react-query";
import {usePathname} from "next/navigation";
import {useAuthStore} from "@/stores/auth.store";
import {tenantScope} from "./workspace-contract";
import {useWorkspaceDirectory} from "./workspaces";
import type {Organization} from "@/types/recruiter.types";

export function useTenantWorkspace(name:"Organization"|"Recruiting", key:string, list:()=>Promise<Organization[]>) {
  const {user,isAuthenticated,isLoading}=useAuthStore();
  const directory=useWorkspaceDirectory();
  const path=usePathname();
  const nav=directory.isError?undefined:directory.data?.navigation;
  const scope=tenantScope(path,nav);
  const allowed=isAuthenticated && (scope===null || !!scope?.length);
  const query=useQuery({queryKey:["workspace-tenants",name,user?.id],queryFn:list,enabled:allowed,retry:false,gcTime:0});
  const organizations=allowed?(query.data??[]).filter(o=>scope===null || scope?.includes(o.id)):[];
  const storageKey=key+":"+user?.id;
  const requested=typeof window==="undefined"?null:new URLSearchParams(window.location.search).get("org");
  const preferred=typeof window==="undefined"?null:window.localStorage.getItem(storageKey);
  const organization=requested?organizations.find(o=>o.id===requested):organizations.find(o=>o.id===preferred)??organizations[0];
  function visible(item:{href:string}){
    const ids=tenantScope(item.href,nav);
    return !!organization && (ids===null || !!ids?.includes(organization.id));
  }
  return {visible,user,isAuthenticated,allowed,organizations,organization:organization??null,storageKey,
    isLoading:isLoading || (isAuthenticated && directory.isLoading) || (allowed && query.isLoading),
    error:query.isError || directory.isError?"We couldn't load your workspaces. Please reload and try again.":""};
}
