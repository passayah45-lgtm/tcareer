// Synthetic local acceptance content only. Use the same Yjs schema as live teaching pages.
import * as Y from "yjs";
import {mergePage} from "../classroom/validate-update.mjs";
const d=new Y.Doc(),p=new Y.XmlElement("paragraph"),t=new Y.XmlText();
d.getXmlFragment("notes").push([p]);p.push([t]);t.insert(0,"QA practice: use the present simple to describe a daily routine.");
d.getMap("drawing").set("qa-box",{id:"qa-box",type:"rectangle",x:32,y:24,width:170,height:85,strokeColor:"#245c85",backgroundColor:"#b8deee"});
process.stdout.write(Buffer.from(mergePage(new Uint8Array(),Y.encodeStateAsUpdate(d))).toString("base64"));
d.destroy();
