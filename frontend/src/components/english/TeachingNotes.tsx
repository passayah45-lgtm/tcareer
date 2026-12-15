"use client";
import {useEffect,useRef,type ReactNode} from "react";
import type {Doc} from "yjs";
import {EditorState} from "prosemirror-state";
import {EditorView} from "prosemirror-view";
import {keymap} from "prosemirror-keymap";
import {baseKeymap,setBlockType,toggleMark} from "prosemirror-commands";
import {wrapInList,splitListItem} from "prosemirror-schema-list";
import {ySyncPlugin,yUndoPlugin,undo,redo} from "y-prosemirror";
import {Bold,Italic,Heading2,List} from "lucide-react";
import {teachingSchema as schema} from "../../../classroom/document-schema.mjs";
import "prosemirror-view/style/prosemirror.css";
import s from "./TeachingPage.module.css";

const actions=[
  {label:"Bold",icon:Bold,command:toggleMark(schema.marks.strong)},
  {label:"Italic",icon:Italic,command:toggleMark(schema.marks.em)},
  {label:"Heading",icon:Heading2,command:setBlockType(schema.nodes.heading)},
  {label:"Bullet list",icon:List,command:wrapInList(schema.nodes.bullet_list)}
];
export default function TeachingNotes({doc,saveButton,readOnly}:{doc:Doc;saveButton:ReactNode;readOnly:boolean}){
  const host=useRef<HTMLDivElement>(null),view=useRef<EditorView|null>(null);
  useEffect(()=>{
    const v=new EditorView(host.current,{state:EditorState.create({schema,plugins:[
      ySyncPlugin(doc.getXmlFragment("notes")),yUndoPlugin(),keymap({"Mod-b":actions[0].command,"Mod-i":actions[1].command,
        "Mod-z":undo,"Mod-Shift-z":redo,Enter:splitListItem(schema.nodes.list_item),"Mod-Alt-0":setBlockType(schema.nodes.paragraph)}),keymap(baseKeymap)]}),
      attributes:{role:"textbox","aria-label":"Shared lesson notes","aria-multiline":"true",class:s.editor}});
    view.current=v;return ()=>{view.current=null;v.destroy();};
  },[doc]);
  useEffect(()=>{view.current?.setProps({editable:()=>!readOnly,
    handleKeyDown:(_view,event)=>readOnly&&!(event.key==="Tab"||event.key.startsWith("Arrow")||((event.ctrlKey||event.metaKey)&&["a","c"].includes(event.key.toLowerCase()))),
    attributes:{role:"textbox","aria-label":"Shared lesson notes","aria-multiline":"true","aria-readonly":String(readOnly),tabindex:"0",class:s.editor}});},[doc,readOnly]);
  return <section aria-label="Lesson notes"><div className={s.bar}><h4>Lesson notes</h4>{readOnly?<strong>Read-only notes</strong>:<div role="group" aria-label="Text formatting">{actions.map(a=>
    <button key={a.label} type="button" aria-label={a.label} title={a.label} onMouseDown={e=>e.preventDefault()} onClick={()=>{const v=view.current;if(v){a.command(v.state,v.dispatch);v.focus();}}}><a.icon size={16}/></button>)}</div>}{saveButton}</div><div ref={host}/></section>;
}
