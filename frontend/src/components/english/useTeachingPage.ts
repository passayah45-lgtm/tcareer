"use client";
import {useCallback,useEffect,useLayoutEffect,useRef,useState} from "react";
import * as Y from "yjs";
import api from "@/lib/api/client";
import {isAxiosError} from "axios";
import type {EditPolicy,Workspace} from "./PageNavigator";

const unpack=(s:string)=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
function pack(bytes:Uint8Array){let s="";for(const b of bytes)s+=String.fromCharCode(b);return btoa(s);}
export type Material="board"|"notes"|"all";
export type Receipt="saved"|"clean"|"failed"|"board-safe"|"notes-safe";
export function useTeachingPage(endpoint:string,page:number,generation:number,workspaceVersion:number,onRecovery:(page:number,localCopy:string)=>void,update:(ws:Workspace)=>void){
  const [doc,setDoc]=useState<Y.Doc|null>(null),[message,setMessage]=useState("Opening teaching page...");
  const [savedAt,setSavedAt]=useState<string|null>(null);
  const committed=useRef("");
  const observedVersion=useRef(workspaceVersion);
  useLayoutEffect(()=>{observedVersion.current=workspaceVersion;},[workspaceVersion]);
  const [policy,setPolicy]=useState<EditPolicy>();
  const retryNow=useRef<(()=>void)|null>(null),saveNow=useRef<((kind:Material)=>Promise<Receipt>)|null>(null);
  useEffect(()=>{
    let local=new Y.Doc(),version=1,editVersion=1;
    let socket:WebSocket|null=null,closed=false,blocked=false,ready=false;
    type Batch={bytes:Uint8Array;target:{board:number;notes:number};revision:number};
    let pending:Batch[] = [],sent:Batch|null=null,sequence=0,challenge="",lastGrant=0;
    let retry:ReturnType<typeof setTimeout>|undefined,manual=false,checking=false;
    const edited={board:0,notes:0},durable={...edited};
    let sentAt=0,attempts=0,unacknowledgedSince=0,paused=false;
    type Waiter={kind:Material;target:typeof edited;dirty:boolean;seq:number;finish:(r:Receipt)=>void};
    const requests=new Set<Waiter>();
    function failRequests(){
      for(const r of requests){const kind=r.kind;
        const board=durable.board>=r.target.board,notes=durable.notes>=r.target.notes;
        r.finish(kind==="all"&&board!==notes?(board?"board-safe":"notes-safe"):"failed");
      }
    }
    function flush(){
      if(!ready||socket?.readyState!==1||sent||checking||paused)return;
      if((pending.length||manual)&&!unacknowledgedSince)unacknowledgedSince=Date.now();
      if(pending.length){
        // A stroke produces many successive Y.Map replacements. Do not merge an
        // entire delayed queue into one frame or acknowledge unsent positions.
        let n=1,size=pending[0].bytes.length;
        while(n<pending.length&&pending[n].revision===pending[0].revision&&size+pending[n].bytes.length<=60000)
          size+=pending[n++].bytes.length;
        let compact:Uint8Array|undefined;
        if((n<pending.length||size>60000)&&pending.every(p=>p.revision===pending[0].revision)){
          // Garbage-collected intermediate values need not cross the wire.
          // Keep causal IDs and deletes relative to the last durable snapshot.
          const vector=committed.current?Y.encodeStateVectorFromUpdate(unpack(committed.current)):undefined;
          const diff=Y.encodeStateAsUpdate(local,vector);
          if(diff.length<=65536){compact=diff;n=pending.length;}
        }
        const group=pending.splice(0,n);
        sent={...group[n-1],bytes:compact??(n===1?group[0].bytes:Y.mergeUpdates(group.map(x=>x.bytes)))};manual=false;
        if(sent.bytes.length>65536){
          pending.unshift(sent);sent=null;blocked=true;failRequests();socket.close(4422);return;
        }
        sentAt=Date.now();socket.send(JSON.stringify({seq:++sequence,version:sent.revision,update:pack(sent.bytes)}));
      }else if(manual){
        checking=true;manual=false;sentAt=Date.now();socket.send(JSON.stringify({seq:++sequence,check:true}));
      }
    }
    saveNow.current=kind=>new Promise(resolve=>{
      if(blocked||closed){resolve("failed");return;}
      if(paused){paused=false;unacknowledgedSince=0;}
      const target={...edited},dirty=(kind!=="notes"&&target.board>durable.board)||(kind!=="board"&&target.notes>durable.notes);
      const finish=(r:Receipt)=>{clearTimeout(timeout);requests.delete(waiter);resolve(r);};
      const timeout=setTimeout(()=>finish("failed"),12000);
      const waiter={kind,target,dirty,seq:sent||checking?sequence:sequence+1,finish};requests.add(waiter);
      manual=true;setMessage(ready?"Saving changes...":"Unable to save.");
      if(ready)flush();else retryNow.current?.();
    });
    function changed(u:Uint8Array,origin:unknown){
      if(origin==="server"||closed)return;
      if(!pending.length&&!sent)editVersion=Math.max(version,observedVersion.current);
      edited[origin==="board"?"board":"notes"]++;
      pending.push({bytes:u,target:{...edited},revision:editVersion});setMessage(ready&&!paused?"Saving changes...":"Unable to save.");
    }
    local.on("update",changed);
    async function authorize(ws:WebSocket){
      lastGrant=Date.now();
      try{const {data}=await api.post(endpoint,{challenge,page,generation});
        if(ws===socket&&ws.readyState===1)ws.send(JSON.stringify({grant:data.data.grant}));
      }catch(e){if(ws===socket&&ws.readyState===1)ws.close(isAxiosError(e)&&[401,403,404].includes(e.response?.status??0)?4403:4001);}
    }
    function connect(){
      if(closed||blocked)return;
      retryNow.current=null;
      const ws=new WebSocket((location.protocol==="https:"?"wss://":"ws://")+location.host+"/teaching-sync");socket=ws;
      ws.onmessage=e=>{if(closed||ws!==socket)return;
        try{const m=JSON.parse(e.data);
          if(m.challenge){challenge=m.challenge;void authorize(ws);return;}
          if(Number.isSafeInteger(m.workspace_changed)){
            void api.get(endpoint.replace(/document\/$/,"pages/")).then(({data})=>{
              if(!closed&&ws===socket)update(data.data);
            }).catch(()=>{/* The authorized heartbeat also carries this state. */});return;
          }
          if(m.permissions){version=m.permissions.version;setPolicy(m.permissions);}
          if(m.restricted===sequence&&sent){
            // Keep a private exportable draft. Never replay its unsaved structs
            // into the authorized document, even if editing is later enabled.
            onRecovery(page,pack(Y.encodeStateAsUpdate(local)));
            failRequests();sent=null;pending=[];manual=false;checking=false;paused=false;unacknowledgedSince=0;
            Object.assign(edited,durable);local.off("update",changed);
            local.destroy();local=new Y.Doc();local.on("update",changed);
          }
          if(m.retry===sequence){if(sent){pending.unshift(sent);sent=null;}if(checking){checking=false;manual=true;}return;}
          if(typeof m.snapshot==="string"){
            if(m.snapshot)Y.applyUpdate(local,unpack(m.snapshot),"server");
            committed.current=m.snapshot;
            if(m.ack===sequence&&(sent||checking)){
              if(sent)Object.assign(durable,sent.target);
              sent=null;checking=false;unacknowledgedSince=0;paused=false;
              for(const r of requests){const kind=r.kind;
                if(m.ack>=r.seq&&(kind==="notes"||durable.board>=r.target.board)&&(kind==="board"||durable.notes>=r.target.notes))
                  r.finish(r.dirty?"saved":"clean");
              }
              manual=requests.size>0;
            }
            if(typeof m.saved_at==="string"&&Number.isFinite(Date.parse(m.saved_at)))setSavedAt(m.saved_at);
            attempts=0;ready=true;setDoc(local);setMessage(paused?"Unable to save.":sent||pending.length||checking||manual?"Saving changes...":"All changes saved.");
          }
        }catch{ws.close(4422);}
      };
      ws.onclose=e=>{if(closed||ws!==socket)return;ready=false;challenge="";
        failRequests();
        if(checking){checking=false;manual=true;}
        if(sent){pending.unshift(sent);sent=null;}
        if(e.code===4403||e.code===4422){blocked=true;
          if(e.code===4422&&pending.length)onRecovery(page,pack(Y.encodeStateAsUpdate(local)));
          setDoc(null);
          setMessage(e.code===4403?"Access to this teaching page has ended.":"This change could not be saved. Reopen the lesson to recover the last saved page.");return;}
        setMessage(pending.length||manual||attempts>=5?"Unable to save.":"Teaching page disconnected. Reconnecting...");
        retryNow.current=()=>{clearTimeout(retry);attempts=0;connect();};
        if(attempts<5)retry=setTimeout(connect,Math.min(8000,1000*2**attempts++));
      };
    }
    connect();const timer=setInterval(()=>{
      if(!paused&&unacknowledgedSince&&Date.now()-unacknowledgedSince>30000){
        paused=true;failRequests();setMessage("Unable to save.");
      }
      if(socket?.readyState===1&&(sent||checking)&&Date.now()-sentAt>9000){socket.close(4001);return;}
      if(socket?.readyState===1&&challenge&&Date.now()-lastGrant>30000)void authorize(socket);flush();
    },400);
    return ()=>{closed=true;failRequests();committed.current="";retryNow.current=null;saveNow.current=null;clearInterval(timer);clearTimeout(retry);socket?.close();local.destroy();};
  },[endpoint,page,generation,onRecovery,update]);
  const save=useCallback((kind:Material)=>saveNow.current?.(kind)??Promise.resolve<Receipt>("failed"),[]);
  return {doc,message,savedAt,save,policy,getSavedSnapshot:()=>committed.current};
}
