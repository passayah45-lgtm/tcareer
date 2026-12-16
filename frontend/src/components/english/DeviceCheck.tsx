"use client";
import {useEffect,useRef,useState} from "react";
import {Camera,CameraOff,Mic,Volume2} from "lucide-react";
import s from "./Preparation.module.css";

type Kind="video"|"audio";
export type DeviceChoice={video:string;audio:string};
export default function DeviceCheck({onEnter,busy=false}:{onEnter?:(ids:DeviceChoice)=>void;busy?:boolean}){
  const [choices,setChoices]=useState<MediaDeviceInfo[]>([]),[ids,setIds]=useState<DeviceChoice>({video:"",audio:""});
  const [active,setActive]=useState({video:false,audio:false}),[pending,setPending]=useState({video:false,audio:false});
  const [error,setError]=useState(""),[tone,setTone]=useState(false);
  const video=useRef<HTMLVideoElement>(null),meter=useRef<HTMLMeterElement>(null);
  const streams=useRef<Partial<Record<Kind,MediaStream>>>({}),seq=useRef({video:0,audio:0}),mounted=useRef(false);
  const micCtx=useRef<AudioContext|null>(null),speaker=useRef<AudioContext|null>(null),frame=useRef(0);
  function stop(kind:Kind){
    seq.current[kind]++;
    streams.current[kind]?.getTracks().forEach(t=>t.stop());delete streams.current[kind];
    if(kind==="video"&&video.current)video.current.srcObject=null;
    if(kind==="audio"){cancelAnimationFrame(frame.current);if(meter.current)meter.current.value=0;
      if(micCtx.current)void micCtx.current.close().catch(()=>{});micCtx.current=null;}
  }
  function devices(){
    navigator.mediaDevices?.enumerateDevices().then(list=>{if(mounted.current)setChoices(list);})
      .catch(()=>{/* Device tests report access failures on demand. */});
  }
  function stopAll(){
    stop("audio");stop("video");
    if(speaker.current)void speaker.current.close().catch(()=>{});
    speaker.current=null;setTone(false);setActive({audio:false,video:false});setPending({audio:false,video:false});
  }
  useEffect(()=>{
    mounted.current=true;void devices();navigator.mediaDevices?.addEventListener("devicechange",devices);
    return ()=>{mounted.current=false;stop("audio");stop("video");if(speaker.current)void speaker.current.close().catch(()=>{});
      navigator.mediaDevices?.removeEventListener("devicechange",devices);};
  },[]);
  async function test(kind:Kind,enable:boolean,id:string){
    stop(kind);const ticket=seq.current[kind];setError("");setActive(v=>({...v,[kind]:false}));setPending(v=>({...v,[kind]:enable}));
    if(!enable)return;
    try{
      const stream=await navigator.mediaDevices.getUserMedia({[kind]:id?{deviceId:{exact:id}}:true});
      if(seq.current[kind]!==ticket||!mounted.current){stream.getTracks().forEach(t=>t.stop());return;}
      streams.current[kind]=stream;
      if(kind==="video"&&video.current){video.current.srcObject=stream;await video.current.play();}
      if(kind==="audio"){const ctx=new AudioContext();micCtx.current=ctx;const analyser=ctx.createAnalyser();
        analyser.fftSize=256;ctx.createMediaStreamSource(stream).connect(analyser);await ctx.resume();
        const data=new Uint8Array(analyser.fftSize);
        const draw=()=>{if(seq.current.audio!==ticket)return;analyser.getByteTimeDomainData(data);
          if(meter.current)meter.current.value=Math.min(100,Math.sqrt(data.reduce((n,v)=>n+(v-128)**2,0)/data.length)*3);
          frame.current=requestAnimationFrame(draw);};draw();}
      if(seq.current[kind]!==ticket)return;
      stream.getTracks()[0].onended=()=>{if(seq.current[kind]!==ticket)return;stop(kind);setActive(v=>({...v,[kind]:false}));setError("Device disconnected. Choose another device to continue.");};
      setActive(v=>({...v,[kind]:true}));void devices();
    }catch{if(seq.current[kind]===ticket){setPending(v=>({...v,[kind]:false}));stop(kind);setError("Device unavailable. Check browser permissions or select another device.");}}
    finally{if(mounted.current&&seq.current[kind]===ticket)setPending(v=>({...v,[kind]:false}));}
  }
  async function playTone(){
    if(speaker.current)return;
    try{setError("");const ctx=new AudioContext();speaker.current=ctx;setTone(true);await ctx.resume();
      if(!mounted.current||ctx.state==="closed")return;
      const o=ctx.createOscillator(),g=ctx.createGain();g.gain.value=.10;o.connect(g);g.connect(ctx.destination);
      o.onended=()=>{if(speaker.current===ctx){speaker.current=null;void ctx.close().catch(()=>{});if(mounted.current)setTone(false);}};
      o.start();g.gain.exponentialRampToValueAtTime(.001,ctx.currentTime+.6);o.stop(ctx.currentTime+.65);
    }catch{if(speaker.current)void speaker.current.close().catch(()=>{});speaker.current=null;if(mounted.current){setTone(false);setError("Could not play the test tone. Check your speaker output.");}}
  }
  return <section aria-label="Local device check" className={s.check}><div className={s.preview}>
    <video ref={video} autoPlay muted playsInline aria-label="Local camera preview"/>
    {!active.video&&<div><CameraOff aria-hidden="true"/><strong>Camera off</strong></div>}
    <small>Private preview</small></div><div className={s.settings}>
    <h3>Device check</h3>
    {(["video","audio"] as const).map(kind=><div key={kind}><label>{kind==="video"?"Camera input":"Microphone input"}
      <select disabled={busy||pending[kind]} value={ids[kind]} onChange={e=>{const id=e.target.value;setIds(v=>({...v,[kind]:id}));if(active[kind])void test(kind,true,id);}}>
        <option value="">System default</option>{choices.filter(d=>d.deviceId&&d.kind===(kind==="video"?"videoinput":"audioinput")).map((d,i)=><option key={d.deviceId} value={d.deviceId}>{d.label||"Device "+(i+1)}</option>)}</select></label>
      <button type="button" disabled={busy||pending[kind]} aria-pressed={active[kind]} onClick={()=>void test(kind,!active[kind],ids[kind])}>
        {kind==="video"?<Camera size={16}/>:<Mic size={16}/>} {active[kind]?"Stop":"Test"} {kind==="video"?"camera":"microphone"}</button></div>)}
    <label>Microphone level<meter ref={meter} min={0} max={100} value={0}/></label>
    <button type="button" disabled={tone||busy} onClick={()=>void playTone()}><Volume2 size={16}/>{tone?"Playing tone":"Test speakers"}</button>
    {(active.audio||active.video||pending.audio||pending.video||tone)&&<button type="button" onClick={stopAll}>Stop device testing</button>}
    {error&&<p role="alert">{error}</p>}
    {onEnter&&<><p>Your camera and microphone start off in the live classroom.</p>
      <button className={s.primary} disabled={busy} onClick={()=>{stopAll();onEnter(ids);}}>Enter Classroom</button></>}
    </div></section>;
}
