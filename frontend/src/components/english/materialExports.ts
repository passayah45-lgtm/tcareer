import * as Y from "yjs";
import {boardColor,type BoardBackground} from "./boardBackground";
import {yXmlFragmentToProsemirrorJSON} from "y-prosemirror";
import type {ExcalidrawElement} from "@excalidraw/excalidraw/element/types";
import {teachingSchema,validElement} from "../../../classroom/document-schema.mjs";

export function readSnapshot(snapshot:string){
  const doc=new Y.Doc();
  try{Y.applyUpdate(doc,Uint8Array.from(atob(snapshot),c=>c.charCodeAt(0)));return doc;}
  catch(error){doc.destroy();throw error;}
}

export function savedNotes(doc:Y.Doc){
  const fragment=doc.getXmlFragment("notes");
  if(!fragment.length)return null;
  const model=teachingSchema.nodeFromJSON(yXmlFragmentToProsemirrorJSON(fragment));
  model.check();return model;
}

export function notesFile(model:ReturnType<typeof savedNotes>){
  const text=model?.textBetween(0,model.content.size,"\n");
  return text?new Blob([text],{type:"text/plain;charset=utf-8"}):null;
}

export async function boardFile(doc:Y.Doc|undefined,background:BoardBackground="white"){
  const values=doc?[...doc.getMap<ExcalidrawElement>("drawing").values()]:[];
  if(!values.length){
    if(background==="white")return null;
    const canvas=document.createElement("canvas");canvas.width=960;canvas.height=540;
    const ctx=canvas.getContext("2d");if(!ctx)throw Error("Canvas unavailable");
    ctx.fillStyle=boardColor(background);ctx.fillRect(0,0,canvas.width,canvas.height);
    return new Promise<Blob>((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(Error("PNG unavailable")),"image/png"));
  }
  if(!values.every(v=>validElement(v.id,v)))throw Error("Invalid shared drawing");
  values.sort((a,b)=>String(a.index)<String(b.index)?-1:String(a.index)>String(b.index)?1:a.id.localeCompare(b.id));
  Object.assign(window,{EXCALIDRAW_ASSET_PATH:"/classroom-assets/"});
  const {exportToBlob,restoreElements}=await import("@excalidraw/excalidraw");
  return exportToBlob({elements:restoreElements(values,null),appState:{exportBackground:true,viewBackgroundColor:boardColor(background)},
    files:null,mimeType:"image/png",maxWidthOrHeight:1600});
}
