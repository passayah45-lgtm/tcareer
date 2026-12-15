import * as Y from "yjs";
import {parentPort} from "node:worker_threads";
import {yXmlFragmentToProsemirrorJSON} from "y-prosemirror";
import {teachingSchema,validElement} from "./document-schema.mjs";

export function mergePage(snapshot,update,touched=new Set(),content={}){
  const doc=new Y.Doc();
  try{
    const board=doc.getMap("drawing"),notes=doc.getXmlFragment("notes");
    if(snapshot.length)Y.applyUpdate(doc,snapshot);
    if(update.length>65536)throw Error();
    const decoded=Y.decodeUpdate(update);
    if(decoded.structs.length>15000||decoded.structs.some(s=>s.length>65536))throw Error();
    // Attribute integrated and deleted structs by their actual Yjs ancestry,
    // including formatting, nested content and changes not visible on screen.
    doc.on("afterTransaction",tx=>{
      function classify(struct){
        let parent=struct.parent;
        while(parent?._item)parent=parent._item.parent;
        if(parent===board)touched.add("board");
        else if(parent===notes)touched.add("notes");
        else {touched.add("board");touched.add("notes");}
      }
      for(const [client,end] of tx.afterState){
        const start=tx.beforeState.get(client)||0;
        if(start<end){const structs=doc.store.clients.get(client);
          for(let i=Y.findIndexSS(structs,start);i<structs.length;i++)classify(structs[i]);}
      }
      for(const [client,ranges] of tx.deleteSet.clients){
        const structs=doc.store.clients.get(client);
        for(const {clock,len} of ranges){
          for(let i=Y.findIndexSS(structs,clock);i<structs.length&&structs[i].id.clock<clock+len;i++)classify(structs[i]);
        }
      }
    });
    Y.applyUpdate(doc,update);
    if(doc.store.pendingDs||doc.store.pendingStructs||doc.share.size!==2||board.size>400)throw Error();
    board.forEach((element,key)=>{if(!validElement(key,element))throw Error();});
    let size=0;
    function inspect(parent,depth){
      if(depth>12)throw Error();
      for(const node of parent.toArray()){
        if(++size>24000)throw Error();
        if(node instanceof Y.XmlText){
          for(const part of node.toDelta()){
            if(typeof part.insert!=="string"||Object.entries(part.attributes||{}).some(([k,v])=>
              !["em","strong"].includes(k)||!v||typeof v!=="object"||Object.keys(v).length))throw Error();
            size+=part.insert.length;
          }
        }else if(node instanceof Y.XmlElement&&Object.hasOwn(teachingSchema.nodes,node.nodeName)&&
          !["doc","text"].includes(node.nodeName)&&!Object.keys(node.getAttributes()).length)inspect(node,depth+1);
        else throw Error();
      }
    }
    inspect(notes,0);
    if(size>24000)throw Error();
    content.board=board.size>0;
    content.notes=false;
    if(notes.length){
      const model=teachingSchema.nodeFromJSON(yXmlFragmentToProsemirrorJSON(notes));
      model.check();content.notes=Boolean(model.textContent.trim());
    }
    const result=Y.encodeStateAsUpdate(doc);
    if(result.length>262144)throw Error();
    return result;
  }finally{doc.destroy();}
}
parentPort?.on("message",({snapshot,update})=>{try{
  const touched=new Set(),content={},result=mergePage(snapshot,update,touched,content);
  parentPort.postMessage({snapshot:result,touched:[...touched],content});
}catch{parentPort.postMessage(null);}});
