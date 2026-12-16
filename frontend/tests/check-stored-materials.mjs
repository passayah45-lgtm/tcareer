import * as Y from "yjs";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";
import {yXmlFragmentToProsemirrorJSON} from "y-prosemirror";
const id=process.argv[2];
assert.match(id,/^[0-9a-f-]{36}$/);
const code="from apps.profiles.classroom_models import TeachingPage; import base64,json; "+
  "p=TeachingPage.objects.select_related('room').get(room__booking_id='"+id+"'); "+
  "print(json.dumps([p.revision,p.room.closed,base64.b64encode(p.snapshot).decode()]))";
const [revision,closed,data]=JSON.parse(execFileSync("python",[fileURLToPath(new URL("../../tools/classroom/local.py",import.meta.url)),
  "django","shell","-c",code],{encoding:"utf8"}));
const doc=new Y.Doc();
if(data)Y.applyUpdate(doc,Buffer.from(data,"base64"));
else assert.equal(revision,0,"A committed revision must have a stored snapshot");
const notes=yXmlFragmentToProsemirrorJSON(doc.getXmlFragment("notes"));
const hasText=n=>typeof n.text==="string"&&n.text.length>0||Boolean(n.content?.some(hasText));
console.log({revision,closed,drawings:doc.getMap("drawing").size,hasNoteText:hasText(notes)});doc.destroy();
