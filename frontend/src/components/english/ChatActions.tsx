"use client";
import Link from "next/link";
import {useRouter} from "next/navigation";
import {useQuery,useMutation} from "@tanstack/react-query";
import {MessageSquare} from "lucide-react";
import {useAuthStore} from "@/stores/auth.store";
import {chatEnabled,openThread,threadPath,inboxPath} from "@/lib/api/english-chat";
import {Failure} from "./Shell";
import s from "./TeacherDetail.module.css";

function usePilot(){return useQuery({queryKey:["english-chat-enabled"],queryFn:chatEnabled,staleTime:60000,retry:false});}
export function InboxLink(){
  const pilot=usePilot();
  return pilot.data?<Link className="inline-flex items-center gap-2 text-primary underline" href={inboxPath}><MessageSquare size={17} aria-hidden/>Messages</Link>:null;
}
export function StartChat({offer}:{offer:string}){
  const pilot=usePilot(), router=useRouter();
  const {user,isLoading}=useAuthStore();
  const open=useMutation({mutationFn:()=>openThread(offer),onSuccess:id=>router.push(threadPath(id))});
  if(!pilot.data)return null;
  if(!user&&!isLoading)return <Link className={s.chat} href={"/login?next="+encodeURIComponent("/language-learning/teachers/"+offer+"#chat")}><MessageSquare aria-hidden size={17}/>Start chat</Link>;
  return <><button id="chat" className={s.chat} disabled={isLoading||user?.role!=="student"||open.isPending}
    onClick={()=>open.mutate()}><MessageSquare aria-hidden size={17}/>{open.isPending?"Opening chat...":"Start chat"}</button>
    {user&&user.role!=="student"&&<small>New conversations are started by learners.</small>}
    {open.isError&&<Failure error={open.error}/>}</>;
}
