"use client";
import {useEffect,useRef,useState,type ReactNode} from "react";
import {Excalidraw,restoreElements,CaptureUpdateAction,MainMenu} from "@excalidraw/excalidraw";
import type {ExcalidrawImperativeAPI} from "@excalidraw/excalidraw/types";
import type {ExcalidrawElement} from "@excalidraw/excalidraw/element/types";
import "@excalidraw/excalidraw/index.css";
import type {Doc,Map as YMap} from "yjs";
import {MousePointer2,Pencil,Highlighter,Type,Eraser,Square,MoreHorizontal} from "lucide-react";
import {projectElement} from "../../../classroom/document-schema.mjs";
import s from "./TeachingPage.module.css";
import {boardColor,type BoardBackground} from "./boardBackground";

const tools=[["Select","selection",MousePointer2],["Draw","freedraw",Pencil],["Highlight","freedraw",Highlighter],["Text","text",Type],["Rectangle","rectangle",Square],["Erase","eraser",Eraser]] as const;
function scene(map:YMap<ExcalidrawElement>){
  const values=Array.from(map.values());
  return restoreElements(values.sort((a,b)=>String(a.index)<String(b.index)?-1:String(a.index)>String(b.index)?1:a.id.localeCompare(b.id)),null);
}
export default function TeachingBoard({doc,saveButton,readOnly,background,backgroundControl}:{doc:Doc;saveButton:ReactNode;readOnly:boolean;background:BoardBackground;backgroundControl:ReactNode}){
  const [api,setApi]=useState<ExcalidrawImperativeAPI|null>(null),[tool,choose]=useState("Select");
  const [more,setMore]=useState(false);
  const map=doc.getMap<ExcalidrawElement>("drawing"),seen=useRef(new Map<string,string>()),active=useRef(false);
  const [initialData]=useState(()=>({elements:scene(map),appState:{viewBackgroundColor:boardColor(background)}}));
  useEffect(()=>{api?.updateScene({appState:{viewBackgroundColor:boardColor(background)},captureUpdate:CaptureUpdateAction.NEVER});},[api,background]);
  useEffect(()=>{
    if(!api)return;
    const render=()=>{
      const elements=scene(map);
      seen.current=new Map(elements.map(el=>[el.id,JSON.stringify(projectElement(el))]));
      api.updateScene({elements,captureUpdate:CaptureUpdateAction.NEVER});
    };
    render();active.current=true;
    const observer=(_:unknown,tx:{origin:unknown})=>{if(tx.origin!=="board")render();};
    // Frame a restored page once. Remote edits must never pan the participant's working view.
    const frame=initialData.elements.length?requestAnimationFrame(()=>api.scrollToContent(initialData.elements,
      {fitToViewport:true,viewportZoomFactor:0.85,maxZoom:1,animate:false})):null;
    map.observe(observer);return ()=>{if(frame!==null)cancelAnimationFrame(frame);active.current=false;map.unobserve(observer);};
  },[api,map,initialData]);
  function changes(els:readonly ExcalidrawElement[]){
    if(!active.current||readOnly)return;
    doc.transact(()=>{for(const el of els){
      if(el.isDeleted){if(map.has(el.id))map.delete(el.id);seen.current.delete(el.id);continue;}
      const value=projectElement(el);if(!value)continue;
      const encoded=JSON.stringify(value);
      if(seen.current.get(el.id)!==encoded){seen.current.set(el.id,encoded);map.set(el.id,value as ExcalidrawElement);}
    }},"board");
  }
  return <section aria-label="Shared whiteboard"><div className={s.bar}><h4>Whiteboard</h4>{readOnly?<strong>Read-only whiteboard</strong>:<div role="group" aria-label="Drawing tools">{tools.map(([name,type,Icon])=>
    <button type="button" key={name} title={name} aria-label={name} aria-pressed={tool===name} onClick={()=>{if(!api)return;choose(name);
      api.updateScene({appState:{currentItemStrokeColor:name==="Highlight"?"#ffbf00":"#204976",currentItemOpacity:name==="Highlight"?45:100,currentItemStrokeWidth:name==="Highlight"?12:2}});
      api.setActiveTool({type});}}><Icon size={17}/></button>)}<button type="button" title="More drawing tools" aria-label="More drawing tools" aria-expanded={more} onClick={()=>setMore(!more)}><MoreHorizontal size={17}/></button></div>}{backgroundControl}{saveButton}</div>
    <div className={s.board} data-palette={!readOnly&&more} onDropCapture={e=>{e.preventDefault();e.stopPropagation();}}><Excalidraw excalidrawAPI={setApi} initialData={initialData} viewModeEnabled={readOnly}
      onChange={changes} zenModeEnabled handleKeyboardGlobally={false} detectScroll onPaste={()=>false}
      validateEmbeddable={()=>false} UIOptions={{tools:{image:false},canvasActions:{changeViewBackgroundColor:false,loadScene:false,saveToActiveFile:false,saveAsImage:false,export:false}}}><MainMenu/></Excalidraw></div></section>;
}
