import assert from "node:assert/strict";
import test from "node:test";
import * as Y from "yjs";
import {mergePage} from "../classroom/validate-update.mjs";
const empty=new Uint8Array(), shape=id=>({id,type:"rectangle",x:2,y:3,width:40,height:20,strokeColor:"#123456",backgroundColor:"transparent"});
test("worker derives changed material from integrated inserts, formatting and deletes",()=>{
  const d=new Y.Doc(),board=d.getMap("drawing"),notes=d.getXmlFragment("notes");
  const p=new Y.XmlElement("paragraph"),text=new Y.XmlText();
  let snap=empty;
  function edit(f,expected){
    const vector=Y.encodeStateVector(d);f();
    const changed=new Set();
    snap=mergePage(snap,Y.encodeStateAsUpdate(d,vector),changed);
    assert.deepEqual([...changed].sort(),expected);
  }
  edit(()=>board.set("shape1",shape("shape1")),["board"]);
  edit(()=>{notes.push([p]);p.push([text]);text.insert(0,"Lesson");},["notes"]);
  edit(()=>text.format(0,2,{strong:{}}),["notes"]);
  edit(()=>{board.delete("shape1");text.delete(0,1);},["board","notes"]);
  edit(()=>notes.delete(0,1),["notes"]);
});
test("independent edits, marks and drawing survive concurrency, duplicate replay and restart",()=>{
  const a=new Y.Doc(),b=new Y.Doc(),notes=a.getXmlFragment("notes"),p=new Y.XmlElement("paragraph"),t=new Y.XmlText();
  notes.push([p]);p.push([t]);t.insert(0,"Vocabulary");t.format(0,10,{strong:{}});
  const first=mergePage(empty,Y.encodeStateAsUpdate(a));Y.applyUpdate(b,first);
  b.getMap("drawing").set("shape1",shape("shape1"));t.insert(10," example");
  const delta=Y.encodeStateAsUpdate(b,Y.encodeStateVector(a));
  const saved=mergePage(mergePage(first,Y.encodeStateAsUpdate(a)),delta);
  assert.deepEqual(mergePage(saved,delta),saved);
  const after=new Y.Doc();Y.applyUpdate(after,saved);assert.equal(after.getMap("drawing").size,1);
  assert.match(after.getXmlFragment("notes").toString(),/Vocabulary/);
  assert.match(after.getXmlFragment("notes").toString(),/example/);
});
test("rejects out-of-schema content, foreign roots and oversized updates",()=>{
  for(const add of [d=>d.getMap("drawing").set("x",{...shape("x"),link:"external"}),
    d=>d.getMap("private").set("unexpected",1),d=>d.getXmlFragment("notes").push([new Y.XmlElement("embed")])]){
    const d=new Y.Doc();add(d);assert.throws(()=>mergePage(empty,Y.encodeStateAsUpdate(d)));
  }
  assert.throws(()=>mergePage(empty,new Uint8Array(65537)));
});
