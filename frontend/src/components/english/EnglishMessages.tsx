"use client";
import {FieldMark, RequiredFieldsKey} from "@/components/shared/FieldMark";

import {useEffect,useRef,useState} from "react";
import Link from "next/link";
import {useQuery,useMutation} from "@tanstack/react-query";
import {ArrowLeft,MessageSquare,Send} from "lucide-react";
import {useAuthStore} from "@/stores/auth.store";
import {conversations,history,sendText,markRead,threadPath,inboxPath} from "@/lib/api/english-chat";
import {Shell,Failure,Pager,button,queryPolicy,textLink} from "./Shell";

const poll={...queryPolicy,refetchInterval:10000};
const stamp=(date:string)=>new Date(date).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});
export default function EnglishMessages({id}:{id?:string}){
  const user=useAuthStore(s=>s.user);
  return <Shell role="signed-in" title="Messages">{user&&(id?<Conversation key={user.id+id} id={id} account={user.id}/>:
    <Inbox key={user.id} account={user.id}/>)}</Shell>;
}
function Inbox({account}:{account:string}){
  const [page,set]=useState(1);
  const q=useQuery({queryKey:["english-inbox",account,page],queryFn:({signal})=>conversations(page,signal),...poll});
  if(q.isError)return <Failure error={q.error} retry={q.refetch}/>;
  if(q.isPending)return <p role="status">Loading conversations...</p>;
  return <>{q.data.rows.length?<ul className="divide-y border-y">{q.data.rows.map(c=><li key={c.id}>
    <Link className="flex min-h-16 flex-wrap items-center gap-3 py-3" href={threadPath(c.id)}><MessageSquare size={20} aria-hidden/>
    <strong>{c.name}</strong>{c.unread&&<span className="text-sm font-semibold text-primary">Unread</span>}
    <time className="ml-auto text-sm" dateTime={c.updated}>{stamp(c.updated)}</time></Link>
  </li>)}</ul>:<p>No conversations yet.</p>}<Pager count={q.data.count} page={page} set={set}/></>;
}
function Conversation({id,account}:{id:string;account:string}){
  const [cursors,setCursors]=useState<(number|null)[]>([null]);
  const before=cursors.at(-1)??null;
  const [body,setBody]=useState("");
  const key=useRef(""),ack=useRef(0);
  const q=useQuery({queryKey:["english-thread",account,id,before],queryFn:({signal})=>history(id,before,signal),...poll});
  const last=q.data?.messages.at(-1)?.sequence??0;
  const read=q.data?.read??0;
  useEffect(()=>{
    if(!q.isSuccess||before||last<=Math.max(read,ack.current)||document.visibilityState!=="visible")return;
    ack.current=last;
    void markRead(id,last).catch(()=>{ack.current=0;});
  },[id,last,read,before,q.isSuccess,q.dataUpdatedAt]);
  const send=useMutation({mutationFn:()=>sendText(id,key.current||=crypto.randomUUID(),body.trim()),
    onSuccess:()=>{key.current="";setBody("");setCursors([null]);void q.refetch();}});
  return <div className="max-w-3xl">
    <Link className={textLink+" inline-flex gap-2 items-center"} href={inboxPath}><ArrowLeft size={16} aria-hidden/>All conversations</Link>
    {q.isError?<Failure error={q.error} retry={q.refetch}/>:q.isPending?<p role="status">Loading messages...</p>:<>
      <h2 className="my-4 border-b pb-3 text-xl font-semibold">{q.data.name}</h2>
      {!q.data.messages.length?<p>No messages yet.</p>:<ol aria-label="Conversation history" className="grid gap-3">
        {q.data.messages.map(m=><li key={m.sequence} className={"w-fit max-w-[88%] rounded-md px-4 py-2 "+(m.mine?"ml-auto bg-blue-50":"bg-muted")}>
          <span className="text-sm font-semibold">{m.mine?"You":q.data.name}</span>
          <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">{m.body}</p><time className="text-xs" dateTime={m.at}>{stamp(m.at)}</time>
        </li>)}</ol>}
      <nav aria-label="Message history pages" className="my-3 flex gap-5">
        {q.data.before&&<button className={textLink} onClick={()=>setCursors([...cursors,q.data.before])}>Older messages</button>}
        {before&&<button className={textLink} onClick={()=>setCursors(cursors.slice(0,-1))}>Newer messages</button>}</nav>
      <form className="mt-5 border-t pt-4" onSubmit={e=>{e.preventDefault();if(body.trim()&&!send.isPending)send.mutate();}}><RequiredFieldsKey/>
        <label className="block font-semibold" htmlFor="message-body"><span>Your message<FieldMark required={true}/></span></label>
        <textarea className="input my-2 w-full" id="message-body" rows={3} maxLength={2000} required value={body} disabled={send.isPending}
          onChange={e=>{setBody(e.target.value);key.current="";send.reset();}}/>
        {send.isError&&<Failure error={send.error}/>}
        <button className={button+" gap-2"} disabled={!body.trim()||send.isPending}><Send size={16} aria-hidden/>{send.isPending?"Sending...":"Send message"}</button>
        <span role="status" className="ml-3">{send.isSuccess?"Message sent.":""}</span>
      </form></>}
  </div>;
}
