"use client";
import {useCallback,useEffect,useRef,useState,type Dispatch,type SetStateAction} from "react";
import {createPortal} from "react-dom";
import {MonitorUp,MonitorOff,Maximize} from "lucide-react";
import {RoomEvent,Track,type Room,type Participant} from "livekit-client";
import axios from "axios";
import api from "@/lib/api/client";
import s from "./LiveLesson.module.css";
type Capture={stream?:MediaStream;granted:boolean;cancelled:boolean;publishing:boolean;releasing?:boolean};
const partnerSharing="Your lesson partner is currently sharing their screen.";

// The room-service acknowledgment and the client's permission update travel
// on different connections; a valid grant may reach the browser second.
function waitForScreenGrant(room:Room){
  const ready=()=>room.localParticipant.permissions?.canPublishSources.includes(Track.sourceToProto(Track.Source.ScreenShare));
  if(ready())return Promise.resolve();
  return new Promise<void>((resolve,reject)=>{
    const done=()=>{if(ready()){cleanup();resolve();}};
    const timer=setTimeout(()=>{cleanup();reject(Error("Screen permission unavailable"));},3500);
    const cleanup=()=>{clearTimeout(timer);room.off(RoomEvent.ParticipantPermissionsChanged,done);};
    room.on(RoomEvent.ParticipantPermissionsChanged,done);done();
  });
}

export default function ScreenPresentation({room,peer,endpoint,me,other,teacher,host,show,onView,onMaterials,onHint}:{
  room:Room;peer?:Participant;endpoint:string;me:string;other:string;teacher:boolean;host:HTMLElement|null;
  show:boolean;onMaterials:()=>void;onView:(value:boolean,automatic?:boolean)=>void;onHint:Dispatch<SetStateAction<string>>;
}){
  const [phase,setPhase]=useState<"idle"|"starting"|"sharing"|"stopping">("idle");
  const current=useRef<Capture|null>(null);
  const mounted=useRef(true),video=useRef<HTMLVideoElement>(null);
  const mine=room.localParticipant.getTrackPublication(Track.Source.ScreenShare)?.track;
  const theirs=peer?.getTrackPublication(Track.Source.ScreenShare)?.track;
  const published=mine||theirs;
  const track=published?.mediaStreamTrack.readyState==="live"?published:undefined;
  const capable=typeof navigator.mediaDevices?.getDisplayMedia==="function";
  const release=useCallback(async(work:Capture)=>{
    if(work.releasing)return;
    work.releasing=true;
    if(current.current===work&&mounted.current)setPhase("stopping");
    work.cancelled=true;
    for(const t of work.stream?.getTracks()||[]){t.onended=null;t.stop();
      await room.localParticipant.unpublishTrack(t).catch(()=>{});}
    if(work.granted)await api.post(endpoint+"presentation/",{action:"stop"}).catch(()=>{});
    if(current.current===work){current.current=null;if(mounted.current)setPhase("idle");}
  },[room,endpoint]);
  useEffect(()=>{mounted.current=true;
    const stop=()=>{const work=current.current;if(!work)return;work.cancelled=true;
      work.stream?.getTracks().forEach(t=>t.stop());
      if(!work.publishing)void release(work);};
    room.on(RoomEvent.Reconnecting,stop).on(RoomEvent.SignalReconnecting,stop).on(RoomEvent.Disconnected,stop);
    window.addEventListener("offline",stop);
    return ()=>{mounted.current=false;stop();window.removeEventListener("offline",stop);
      room.off(RoomEvent.Reconnecting,stop).off(RoomEvent.SignalReconnecting,stop).off(RoomEvent.Disconnected,stop);};
  },[room,release]);
  useEffect(()=>{onView(!!track,true);},[track,onView]);
  useEffect(()=>{if(!theirs)onHint(value=>value===partnerSharing?"":value);},[theirs,onHint]);
  useEffect(()=>{const el=video.current;if(!el||!track||!show)return;
    track.attach(el);return ()=>{track.detach(el);};},[track,show,host]);
  async function start(){
    if(current.current)return;
    if(theirs){onHint(partnerSharing);return;}
    if(!capable){onHint("This browser can view a shared screen. To present, use a desktop browser that supports screen sharing.");return;}
    const work:Capture={granted:false,cancelled:false,publishing:true};
    current.current=work;setPhase("starting");onHint("");
    try{
      work.stream=await navigator.mediaDevices.getDisplayMedia({video:{width:{ideal:1280},height:{ideal:720},frameRate:{ideal:10,max:15}},audio:false});
      const capture=work.stream.getVideoTracks()[0];
      if(!capture||work.cancelled||!mounted.current)throw Error();
      capture.contentHint="detail";const ended=()=>capture.readyState==="ended";
      await api.post(endpoint+"presentation/",{action:"start"});work.granted=true;
      await waitForScreenGrant(room);
      if(work.cancelled||ended())throw Error();
      await room.localParticipant.publishTrack(capture,{source:Track.Source.ScreenShare,simulcast:false,
        screenShareEncoding:{maxBitrate:1_500_000,maxFramerate:15}});
      if(work.cancelled||ended())throw Error();
      work.publishing=false;capture.onended=()=>void release(work);setPhase("sharing");
    }catch(error){if(mounted.current&&!work.cancelled)onHint(axios.isAxiosError(error)&&error.response?.status===409?
      partnerSharing:error instanceof DOMException&&error.name==="NotAllowedError"?
      "Screen sharing did not start. Choose Share screen to select a source.":"Screen sharing failed. Try again.");
      await release(work);}
  }
  const label=phase==="starting"?"Starting screen sharing":phase==="stopping"?"Stopping screen sharing":phase==="sharing"?"Stop sharing":capable?"Share screen":"Screen sharing unavailable";
  return <><button aria-label={label} title={label} disabled={phase==="starting"||phase==="stopping"} aria-pressed={phase==="sharing"} onClick={()=>{
    if(phase==="sharing"&&current.current){setPhase("stopping");void release(current.current);}else void start();
  }}>{phase==="sharing"?<MonitorOff size={18}/>:<MonitorUp size={18}/>}<span>{label}</span></button>
    {track&&!show&&<button title="View shared screen" aria-label="View shared screen" onClick={()=>onView(true)}><MonitorUp size={18}/><span>View shared screen</span></button>}
    {host&&show&&track&&createPortal(<section aria-label="Shared screen" className={s.presentation}>
      <header><strong>{mine?me:other} · {(mine?teacher:!teacher)?"Teacher":"Learner"} · Sharing screen</strong>
      <button className={s.icon} onClick={onMaterials}>Teaching materials</button>
      <button className={s.icon} aria-label="Expand shared screen" title="Expand shared screen" onClick={e=>void e.currentTarget.closest("section")?.requestFullscreen().catch(()=>onHint("Full screen is unavailable."))}><Maximize size={17}/></button></header>
      <video ref={video} aria-label="Live shared screen" muted playsInline autoPlay/></section>,host)}</>;
}
