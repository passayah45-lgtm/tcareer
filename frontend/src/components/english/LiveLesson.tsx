"use client";
import {useCallback,useEffect,useRef,useState} from "react";
import {Room,RoomEvent,Track,ConnectionQuality,LogLevel,setLogLevel,type Participant} from "livekit-client";
import axios from "axios";
import {ClassroomDisplay,useDisplayPreferences,type Layout} from "./ClassroomDisplay";
import ClassroomDock from "./ClassroomDock";
import {CameraOff,MicOff,Camera,Mic,PhoneOff,Maximize,Minimize,PanelRight,Settings2,PenLine,NotebookPen,Volume2,GraduationCap} from "lucide-react";
import DeviceCheck,{type DeviceChoice} from "./DeviceCheck";
import {LessonExtension,type Extra} from "./LessonExtension";
import {PageNavigator,type Workspace} from "./PageNavigator";
import {Layers,Clock,TriangleAlert} from "lucide-react";
import dynamic from "next/dynamic";
const TeachingPage=dynamic(()=>import("./TeachingPage"),{ssr:false});
const RecoveryDraft=dynamic(()=>import("./TeachingPage").then(m=>m.RecoveryDraft),{ssr:false});
import ScreenPresentation from "./ScreenPresentation";
import EditingPermissions from "./EditingPermissions";
import ClassroomChat from "./ClassroomChat";
import ClassroomInteractions,{type Signals} from "./ClassroomInteractions";
import ClassroomActivities from "./activities/ClassroomActivities";
import type {EditorDraft} from "./activities/types";
import {EntryNotice} from "./LessonIdentity";
import api,{refreshAccessToken} from "@/lib/api/client";
import {useAuthStore} from "@/stores/auth.store";
import {lesson,type Detail} from "@/lib/api/lessons";
import s from "./LiveLesson.module.css";

const presenceLabels={waiting:"Not yet here",connecting:"Connecting",reconnecting:"Reconnecting",connected:"Here",rejoined:"Here again",left:"Left the classroom",interrupted:"Connection interrupted"};
type PeerPresence={state:keyof typeof presenceLabels;media_tag:string|null};
type Timing={now:string;end:string;access_end:string;refresh_after:number;qa_phase?:"waiting"|"active";peer_presence?:PeerPresence;extension?:Extra;workspace:Workspace};
const duration=(n:number)=>Math.floor(n/60)+":"+String(n%60).padStart(2,"0");

function Tile({person,name,role,local,revision,presence,showDevices,handHost}:{person?:Participant;name:string;role:string;local:boolean;revision:number;presence:string;showDevices:boolean;handHost:(node:HTMLDivElement|null)=>void}){
  const target=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    const host=target.current;
    if(!host||!person)return;
    const attached: (()=>void)[]=[];
    for(const publication of person.trackPublications.values()){
      const t=publication.track;
      if(![Track.Source.Camera,Track.Source.Microphone].includes(publication.source)||!t||(local&&t.kind===Track.Kind.Audio))continue;
      const el=t.attach();el.autoplay=true;if(local)el.muted=true;
      if(el instanceof HTMLVideoElement)el.playsInline=true;
      host.appendChild(el);attached.push(()=>{t.detach(el);el.remove();});
    }
    return ()=>attached.forEach(fn=>fn());
  },[person,local,revision]);
  return <figure data-self={local}><div className={s.frame}><span>{name.slice(0,1)}</span><div ref={target}/></div><figcaption>
    <strong>{name}{local?" (you)":""}</strong>
    <small>{role}</small>
    <span className={s.presence} role="status" aria-atomic="true"><span className="sr-only">{name}: </span>{presence}</span>
    {person&&showDevices&&<small className={s.devices} aria-live="polite" aria-atomic="true"><span className="sr-only">{name}: </span>
      {person.isCameraEnabled?"Camera on":"Camera off"} · {person.isMicrophoneEnabled?"Microphone on":"Microphone muted"}</small>}
    <div ref={handHost}/>
  </figcaption></figure>;
}

export default function LiveLesson({booking,teacher}:{booking:Detail;teacher:boolean}){
  const user=useAuthStore(v=>v.user);
  const me=(teacher?booking.teacher_name:booking.learner_name)||(teacher?"Teacher":"Learner"),other=booking.participant;
  const root="/english/lessons/"+booking.id+"/classroom/";
  // Keep private edits across media lease replacement, not across users, lessons or browser sessions.
  const draftOwner=teacher&&user?user.id+":"+booking.id:"";
  const [practice,setPractice]=useState<{owner:string;draft:EditorDraft|null}>();
  const [room,setRoom]=useState<Room|null>(null),[status,setStatus]=useState(""),[busy,setBusy]=useState(false);
  const [hint,setHint]=useState(""),[devices,setDevices]=useState<MediaDeviceInfo[]>([]),[clock,setClock]=useState(0);
  const [mediaRevision,redraw]=useState(0);
  const live=useRef<Room|null>(null),lease=useRef(""),epoch=useRef(0),joining=useRef(false),clockBase=useRef(0);
  const refreshAt=useRef(0),accessEnd=useRef(0),disconnectMessage=useRef("");
  const [expired,setExpired]=useState(false);
  const [peer,setPeer]=useState<PeerPresence>(),[returning,setReturning]=useState(false);
  const [uncertain,setUncertain]=useState(false);
  const [phase,setPhase]=useState<Timing["qa_phase"]>();
  const [extra,setExtra]=useState<Extra>();
  const [ws,setWorkspace]=useState<Workspace>(),[pagesOpen,showPages]=useState(false),[dirty,setDirty]=useState(false);
  const updateWorkspace=useCallback((w:Workspace)=>setWorkspace(old=>old&&(old.version>w.version||
    (old.version===w.version&&old.drained&&!w.drained))?old:w),[]);
  const [drafts,setDrafts]=useState<{page:number;copy:string;id:string}[]>([]);
  const recover=useCallback((page:number,copy:string)=>setDrafts(old=>[...old,{page,copy,id:crypto.randomUUID()}]),[]);
  const latestDecision=useRef(0);
  function decision(state:Extra){
    if(!live.current)return;
    setExtra(state);
    if(state.server_now)latestDecision.current=Date.parse(state.server_now);
    if(state.status==="accepted"&&state.proposed_end&&state.server_now){
      const remaining=Date.parse(state.proposed_end)-Date.parse(state.server_now);
      clockBase.current=accessEnd.current=performance.now()+remaining;
      setClock(Math.max(0,Math.ceil(remaining/1000)));
    }
  }
  const teachingSeconds=booking.minutes*60+(extra?.status==="accepted"?(extra.minutes??0)*60:0);
  const [leaseEndpoint,setLeaseEndpoint]=useState(""),[chatVersion,setChatVersion]=useState(0);
  const [signals,setSignals]=useState<Signals>(),[ownHands,setOwnHands]=useState<HTMLDivElement|null>(null),[peerHands,setPeerHands]=useState<HTMLDivElement|null>(null);
  const [interactionHost,setInteractionHost]=useState<HTMLDivElement|null>(null);
  const [activityHost,setActivityHost]=useState<HTMLDivElement|null>(null),[activityVersion,setActivityVersion]=useState(0);
  const [statusHost,setStatusHost]=useState<HTMLDivElement|null>(null),[saveHost,setSaveHost]=useState<HTMLDivElement|null>(null);
  const [screenNotice,setScreenNotice]=useState("");
  const [shareHost,setShareHost]=useState<HTMLDivElement|null>(null),[screenFocus,viewScreen]=useState(false);
  const [chatHost,setChatHost]=useState<HTMLDivElement|null>(null);
  const display=useDisplayPreferences(user?.id);
  const layout=screenFocus?"presentation":display.layout,showScreen=layout==="presentation";
  function chooseLayout(value:Layout){viewScreen(false);display.save(value,display.theme);if(value==="conversation")collapse(false);}
  function teaching(){chooseLayout("teaching");}
  const preferredLayout=useRef(display.layout);
  useEffect(()=>{preferredLayout.current=display.layout;},[display.layout]);
  const viewShare=useCallback((value:boolean,automatic=false)=>{viewScreen(value&&(!automatic||preferredLayout.current!=="conversation"));},[]);
  const [extraHost,setExtraHost]=useState<HTMLDivElement|null>(null);
  const shell=useRef<HTMLElement>(null),workspace=useRef<HTMLDivElement>(null);
  const [collapsed,collapse]=useState(false),[settings,showSettings]=useState(false),[full,setFull]=useState(false);
  useEffect(()=>{const change=()=>setFull(document.fullscreenElement===shell.current&&!!document.fullscreenElement);
    document.addEventListener("fullscreenchange",change);return ()=>document.removeEventListener("fullscreenchange",change);},[]);
  async function fullscreen(){
    try{if(document.fullscreenElement)await document.exitFullscreen();else await shell.current?.requestFullscreen();}
    catch{setHint("Full screen is not available in this browser.");}
  }
  function focusMaterial(board:boolean){
    teaching();
    requestAnimationFrame(()=>{
    const panel=workspace.current?.querySelector<HTMLElement>(board?'section[aria-label="Shared whiteboard"]':'section[aria-label="Lesson notes"]');
    if(!panel)return;
    panel.tabIndex=-1;panel.focus({preventScroll:true});panel.scrollIntoView({block:"start"});});
  }
  const sync=useCallback((t:Timing&{chat_version?:number;activity_version?:number;interactions?:Signals},received:number)=>{
    if(Date.parse(t.now)<latestDecision.current)return;
    setPeer(t.peer_presence);setUncertain(false);
    setPhase(t.qa_phase);
    setExtra(t.extension);
    updateWorkspace(t.workspace);
    setChatVersion(t.chat_version??0);
    setActivityVersion(t.activity_version??0);
    if(t.interactions)setSignals(t.interactions);
    clockBase.current=received+Date.parse(t.end)-Date.parse(t.now);
    accessEnd.current=received+Date.parse(t.access_end)-Date.parse(t.now);
    refreshAt.current=received+t.refresh_after*1000;
    setClock(Math.max(0,Math.ceil((clockBase.current-performance.now())/1000)));
  },[updateWorkspace]);
  useEffect(()=>()=>{epoch.current++;joining.current=false;const r=live.current;live.current=null;
    if(r)void r.disconnect();const id=lease.current;lease.current="";
    if(id)void api.post(root+id+"/release/").catch(()=>{});},[root,user?.id]);
  useEffect(()=>{
    if(!room)return;
    let pending=false,disposed=false;
    const tick=()=>{if(live.current!==room)return;
      setClock(Math.max(0,Math.ceil((clockBase.current-performance.now())/1000)));
      if(performance.now()>=accessEnd.current){setExpired(true);disconnectMessage.current="Classroom access has ended for this lesson.";void room.disconnect();}};
    const renew=async()=>{const id=lease.current;if(pending||!id||live.current!==room)return;
      pending=true;
      try{
        if(performance.now()>=refreshAt.current)await refreshAccessToken();
        if(disposed||live.current!==room)return;
        const {data}=await api.post(root+id+"/renew/",{});
        if(disposed||live.current!==room)return;
        sync(data.data,performance.now());
        setHint(value=>value==="Rechecking classroom access."?"":value);
      }catch(err:unknown){
      if(disposed||live.current!==room)return;
      if(!axios.isCancel(err)&&axios.isAxiosError(err)&&(!err.response||err.response.status>=500||err.response.status===429)){
        setHint("Rechecking classroom access.");setUncertain(true);return;
      }
      disconnectMessage.current="Classroom access could not be renewed. Refresh your lesson details before rejoining.";
      void room.disconnect();}finally{pending=false;}};
    const resume=()=>{if(!document.hidden){tick();void renew();}};
    const offline=()=>setUncertain(true);
    const timer=setInterval(tick,1000),heartbeat=setInterval(()=>void renew(),4000);
    window.addEventListener("online",resume);window.addEventListener("offline",offline);document.addEventListener("visibilitychange",resume);
    return ()=>{disposed=true;clearInterval(timer);clearInterval(heartbeat);window.removeEventListener("online",resume);window.removeEventListener("offline",offline);document.removeEventListener("visibilitychange",resume);};
  },[room,root,sync]);
  async function join(ids:DeviceChoice){
    if(joining.current||live.current)return;
    const generation=++epoch.current;joining.current=true;setBusy(true);setHint("");setScreenNotice("");setStatus("Connecting");
    const r=new Room({singlePeerConnection:false,adaptiveStream:false,dynacast:false,
      audioCaptureDefaults:{deviceId:ids.audio||undefined},
      videoCaptureDefaults:{deviceId:ids.video||undefined,resolution:{width:640,height:360,frameRate:15}},
      publishDefaults:{videoCodec:"vp8",simulcast:false}});setLogLevel(LogLevel.error);
    try{
      await refreshAccessToken();
      if(epoch.current!==generation)return;
      const {data}=await api.post(root,{});
      const grant=data.data;
      if(epoch.current!==generation)return;
      sync(grant,performance.now());setReturning(grant.returning===true);disconnectMessage.current="";lease.current=grant.lease;live.current=r;
      const changed=()=>{if(live.current===r)redraw(i=>i+1);};
      r.on(RoomEvent.TrackSubscribed,changed).on(RoomEvent.TrackUnsubscribed,changed).on(RoomEvent.LocalTrackPublished,changed)
        .on(RoomEvent.LocalTrackUnpublished,changed).on(RoomEvent.TrackMuted,changed).on(RoomEvent.TrackUnmuted,changed)
        .on(RoomEvent.ParticipantConnected,changed).on(RoomEvent.ParticipantDisconnected,changed).on(RoomEvent.ConnectionQualityChanged,changed)
        .on(RoomEvent.SignalReconnecting,()=>{if(live.current===r)setStatus("Reconnecting");})
        .on(RoomEvent.Reconnecting,()=>{if(live.current===r)setStatus("Reconnecting");}).on(RoomEvent.Reconnected,()=>{
          if(live.current===r){setStatus("Connected");setReturning(true);}
        })
        .on(RoomEvent.Disconnected,()=>{if(live.current===r){live.current=null;setRoom(null);setStatus("Disconnected");
          const ended=performance.now()>=accessEnd.current;
          if(ended)setExpired(true);
          setHint(ended?"Classroom access has ended for this lesson.":disconnectMessage.current||"Your connection was interrupted. You can re-enter while the classroom is open.");
          if(!ended&&lease.current===grant.lease){
            void api.get(root+grant.lease+"/status/").then(({data})=>{
              if(epoch.current===generation&&lease.current===grant.lease&&!live.current&&data.data.replaced)
                setHint("This account entered the classroom in another tab or window. Continue there, or re-enter here to switch back.");
            }).catch(()=>{/* A missing status is not proof of replacement. Keep the interruption message. */});
          }} });
      await r.connect(grant.signal_url,grant.token,{rtcConfig:{iceServers:grant.ice_servers ?? []}});
      if(epoch.current!==generation){await r.disconnect();return;}
      setLeaseEndpoint(root+grant.lease+"/");
      setClock(Math.max(0,Math.ceil((clockBase.current-performance.now())/1000)));setRoom(r);setStatus("Connected");
      setDevices(await navigator.mediaDevices.enumerateDevices());
    }catch{await r.disconnect();if(epoch.current===generation){live.current=null;setRoom(null);setStatus("");
      const current=await lesson(booking.id).catch(()=>null);
      if(epoch.current!==generation)return;
      if(current?.entry_state==="ended"){setExpired(true);setHint("Classroom access has ended for this lesson.");}
      else setHint(current&&!current.classroom_open?"Classroom entry is unavailable for this lesson.":
        "We couldn't open the classroom. Check your connection and try again.");}}
    finally{if(epoch.current===generation){joining.current=false;setBusy(false);}}
  }
  async function toggle(camera:boolean){
    if(!room)return;
    try{const p=room.localParticipant;
      if(camera)await p.setCameraEnabled(!p.isCameraEnabled);else await p.setMicrophoneEnabled(!p.isMicrophoneEnabled);
      setDevices(await navigator.mediaDevices.enumerateDevices());setHint("");redraw(i=>i+1);
    }catch{setHint("That device isn't available. Check browser permissions or choose another device.");}
  }
  async function leave(){
    const id=lease.current;lease.current="";setBusy(true);await room?.disconnect();
    try{await api.post(root+id+"/depart/",{});setHint("");setStatus("You left the classroom.");}
    catch{setHint("Your devices are disconnected. We couldn't confirm your departure.");}
    finally{setBusy(false);}
  }
  const remote=peer?.media_tag&&room?Array.from(room.remoteParticipants.values()).find(p=>p.metadata===peer.media_tag):undefined;
  const localOk=status==="Connected"&&!uncertain;
  const present=peer?.state==="connected"||peer?.state==="rejoined";
  const peerLabel=!localOk||!peer?"Checking connection":present&&(!remote||remote.connectionQuality===ConnectionQuality.Lost)?
    "Checking connection":presenceLabels[peer.state];
  return <section ref={shell} data-layout={layout} data-theme={display.theme} className={room?s.studio:s.classroom} aria-label="Trial classroom"><header>{room?<><div className={s.brand}><GraduationCap size={22}/>T-Career</div><div className={s.heading}><h2>English trial lesson</h2><small>Audio and video: <span role="status">{status}</span></small></div>
    <div className={s.sync} ref={setStatusHost}/><ClassroomDisplay layout={layout} theme={display.theme} change={chooseLayout} paint={v=>display.save(display.layout,v)}/><button className={s.icon} title={full?"Exit full screen":"Full screen"} aria-label={full?"Exit full screen":"Full screen"} onClick={()=>void fullscreen()}>{full?<Minimize/>:<Maximize/>}</button></>:<><h3>Before you enter</h3><span role="status">{status}</span></>}</header>{room?<><div className={s.timeline}><p>{phase==="waiting"?"Waiting for both participants. The 30-minute QA timer has not started.":phase==="active"?
      "QA lesson: "+duration(Math.max(0,teachingSeconds-clock))+" elapsed · "+duration(clock)+" remaining":clock>teachingSeconds?
      "Lesson starts in "+Math.ceil((clock-booking.minutes*60)/60)+" min":
      duration(teachingSeconds-clock)+" elapsed · "+duration(clock)+" remaining"}</p>
<p role="status" className={s.urgent}>{phase!=="waiting"&&clock<=300&&<TriangleAlert size={16}/>}{extra?.status==="accepted"?(clock<=60?"Your extended lesson ends in one minute or less. Please save all lesson materials.":clock<=300?"Your extended lesson ends in 5 minutes. Please save all lesson materials.":""):phase==="waiting"?"":phase==="active"?(clock===0?"Your QA lesson has ended.":clock<=60?"Your QA lesson ends in one minute or less.":clock<=300?"Your QA lesson ends in five minutes or less.":""):clock===0?"Scheduled lesson time has ended. Classroom access will close shortly.":
      clock<=60?"One minute or less remains in your scheduled lesson.":clock<=300?"Your scheduled lesson ends in five minutes or less.":""}</p>
    {phase!=="waiting"&&clock>300&&clock<=600&&<p className={s.notice} role="status"><Clock size={16}/>Your lesson ends in 10 minutes or less. Please prepare to complete your activities.</p>}
    {extra?.status!=="accepted"&&phase!=="waiting"&&clock>0&&clock<=300&&<p>Please save your lesson materials.</p>}
    {extra?.status==="accepted"&&extra.minutes&&<small>{clock>extra.minutes*60?"Extra time starts after the scheduled lesson":"Extra time remaining: "+duration(clock)}</small>}
    {screenNotice&&<p role="status" className={s.notice}>{screenNotice}</p>}
    <div ref={setInteractionHost}/>
    {extra&&<LessonExtension key={leaseEndpoint} actionHost={extraHost} state={extra} endpoint={leaseEndpoint+"extensions/"} zone={booking.timezone} other={other} onChange={decision}/>}</div>
    {pagesOpen&&ws&&<PageNavigator ws={ws} teacher={teacher} endpoint={leaseEndpoint} update={updateWorkspace} dirty={dirty} close={()=>showPages(false)}/>}
    <div className={s.stage} data-collapsed={collapsed} data-layout={layout}><div className={s.contentStage}><div className={s.shareHost} ref={setShareHost}/>{showScreen&&<p className={s.noShare}>No screen is being shared.</p>}<div className={s.activitySlot} ref={setActivityHost}/><div ref={workspace} aria-hidden={layout!=="teaching"||undefined} className={s.workspace} aria-label="Teaching workspace" role="region">{drafts.map(d=><RecoveryDraft key={d.id} {...d} dismiss={()=>setDrafts(old=>old.filter(x=>x.id!==d.id))}/>)}{ws&&<TeachingPage key={leaseEndpoint+ws.generation} endpoint={leaseEndpoint} ws={ws} update={updateWorkspace} onDirty={setDirty} onRecovery={recover} hasDraft={drafts.length>0} teacher={teacher} timezone={booking.timezone} statusHost={statusHost} saveHost={saveHost}/>}</div></div><aside hidden={collapsed} className={s.tiles} aria-label="Participants"><h3>Participants</h3><Tile person={room.localParticipant} role={teacher?"Teacher":"Learner"} name={me} local revision={mediaRevision}
      presence={localOk?(returning?"Here again":"Here"):status==="Reconnecting"?"Reconnecting":"Checking connection"} showDevices={localOk} handHost={setOwnHands}/>
    <Tile person={present?remote:undefined} role={teacher?"Learner":"Teacher"} name={other} local={false} revision={mediaRevision} presence={peerLabel}
      showDevices={localOk&&present&&peerLabel!=="Checking connection"} handHost={setPeerHands}/></aside><div ref={setChatHost} className={s.chatHost}/></div>
    <ClassroomDock leave={<button title="Leave classroom" aria-label="Leave classroom" className={s.leave} onClick={()=>void leave()}><PhoneOff size={18}/><span>Leave classroom</span></button>} primary={<><button data-tip={room.localParticipant.isMicrophoneEnabled?"Turn microphone off":"Turn microphone on"} title="Microphone" aria-label="Microphone" aria-pressed={room.localParticipant.isMicrophoneEnabled} onClick={()=>void toggle(false)}>{room.localParticipant.isMicrophoneEnabled?<Mic size={18}/>:<MicOff size={18}/>}<span>Microphone</span></button>
    <button data-tip={room.localParticipant.isCameraEnabled?"Turn camera off":"Turn camera on"} title="Camera" aria-label="Camera" aria-pressed={room.localParticipant.isCameraEnabled} onClick={()=>void toggle(true)}>{room.localParticipant.isCameraEnabled?<Camera size={18}/>:<CameraOff size={18}/>}<span>Camera</span></button>
    <button title="Whiteboard" aria-label="Whiteboard" onClick={()=>focusMaterial(true)}><PenLine size={18}/><span>Whiteboard</span></button>
    <button title="Lesson notes" aria-label="Lesson notes" onClick={()=>focusMaterial(false)}><NotebookPen size={18}/><span>Notes</span></button>
    <ScreenPresentation room={room} peer={remote} endpoint={leaseEndpoint} me={me} other={other} teacher={teacher} host={shareHost} show={showScreen} onView={viewShare} onMaterials={teaching} onHint={setScreenNotice}/>
    <ClassroomChat host={chatHost} key={leaseEndpoint} endpoint={leaseEndpoint+"chat/"} version={chatVersion} device={room.getActiveDevice("audioinput")}/>
    {leaseEndpoint&&<ClassroomActivities key={leaseEndpoint+"practice"} teacher={teacher} onShow={teaching} host={activityHost}
      editor={draftOwner&&practice?.owner===draftOwner?practice.draft:null}
      setEditor={draft=>{if(draftOwner)setPractice({owner:draftOwner,draft});}}
      endpoint={leaseEndpoint+"activities/"} version={activityVersion} chatVersion={chatVersion}/>}
    {signals&&<ClassroomInteractions key={leaseEndpoint+"interactions"} endpoint={leaseEndpoint} snapshot={signals} teacher={teacher}
      hosts={[ownHands,peerHands]} names={[me,other]} connected={localOk&&!uncertain} noticeHost={interactionHost}/>}
    <div ref={setSaveHost}/><div ref={setExtraHost}/>
    <button title="Teaching pages" aria-label="Teaching pages" aria-expanded={pagesOpen} onClick={()=>{teaching();showPages(!pagesOpen);}}><Layers size={18}/><span>Pages</span></button>
    </>}>
    {ws&&teacher&&<EditingPermissions ws={ws} endpoint={leaseEndpoint} update={updateWorkspace}/>}
    <button data-tip={collapsed?"Show participants":"Hide participants"} title="Participants" aria-label="Participants" aria-expanded={!collapsed} onClick={()=>{if(layout==="conversation"&&!collapsed)teaching();collapse(!collapsed);}}><PanelRight size={18}/></button>
    <button title="Device settings" aria-label="Device settings" aria-expanded={settings} onClick={()=>showSettings(!settings)}><Settings2 size={18}/></button>
    </ClassroomDock>
    {settings&&<section className={s.settings} aria-label="Device settings"><h3>Device settings</h3><button onClick={()=>void room.startAudio().catch(()=>setHint("Check your speaker settings."))}><Volume2 size={16}/>Enable sound</button>{(["audioinput","videoinput"] as const).map(kind=><label key={kind}>{kind==="audioinput"?"Microphone":"Camera"}
      <select value={room.getActiveDevice(kind)||""} onChange={e=>void room.switchActiveDevice(kind,e.target.value).then(()=>redraw(i=>i+1)).catch(()=>setHint("Choose another device and try again."))}>
      <option value="">System default</option>{devices.filter(d=>d.kind===kind&&d.deviceId).map((d,i)=><option key={d.deviceId} value={d.deviceId}>{d.label||"Device "+(i+1)}</option>)}</select></label>)}<button onClick={()=>showSettings(false)}>Close settings</button></section>}
    </>:<>{(expired||!booking.classroom_open)&&<EntryNotice b={booking} teacher={teacher}/>}
      <p>Joining as <strong>{me}</strong> ({teacher?"teacher":"learner"}).</p>
      <DeviceCheck busy={busy} onEnter={!expired&&booking.classroom_open?ids=>void join(ids):undefined}/></>}{hint&&<p role="alert">{hint}</p>}</section>;
}
