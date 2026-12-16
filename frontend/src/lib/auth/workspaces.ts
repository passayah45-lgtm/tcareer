"use client";
import {useQuery} from "@tanstack/react-query";
import api from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {activeWorkspace,type Navigation} from "./workspace-contract";
import {isSafeInternalPath} from "./role-redirects";
import type {User} from "@/types/user.types";

type Directory={navigation:Navigation;workspaces:Record<string,string>;dashboard_organizations:Record<"Organization"|"Recruiting",string[]|null>};
async function directory(signal?:AbortSignal):Promise<Directory>{
 const response=await api.get("/staff/workspaces/",{signal});
 return response.data.data;
}
export async function workspaceLinks(signal?:AbortSignal){return (await directory(signal)).navigation.links;}
export function useWorkspaceDirectory(){
 const user=useAuthStore(s=>s.user);
 return useQuery({queryKey:["staff-workspace-directory",user?.id],enabled:!!user,queryFn:({signal})=>directory(signal),
   staleTime:0,gcTime:0,retry:false,refetchInterval:60000,refetchOnWindowFocus:"always"});
}
export function useWorkspaces(){
 const query=useWorkspaceDirectory();
 return {...query,data:query.isError?undefined:query.data?.navigation.links};
}
export async function landing(_user:User,next:string|null){
 try{
   const {navigation}=await directory();
   if(isSafeInternalPath(next)){
     const route=activeWorkspace(new URL(next,"https://local.invalid").pathname,navigation);
     if(!route || route.allowed)return next;
   }
   return navigation.home;
 }catch{return "/settings/notifications"}
}
