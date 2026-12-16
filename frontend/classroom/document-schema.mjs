import {Schema} from "prosemirror-model";

export const teachingSchema=new Schema({
  nodes:{
    doc:{content:"block+"},
    paragraph:{group:"block",content:"text*",parseDOM:[{tag:"p"}],toDOM:()=>["p",0]},
    heading:{group:"block",content:"text*",parseDOM:[{tag:"h2"}],toDOM:()=>["h2",0]},
    bullet_list:{group:"block",content:"list_item+",parseDOM:[{tag:"ul"}],toDOM:()=>["ul",0]},
    list_item:{content:"paragraph block*",parseDOM:[{tag:"li"}],toDOM:()=>["li",0]},
    text:{group:"inline"}
  },
  marks:{strong:{parseDOM:[{tag:"strong"},{tag:"b"}],toDOM:()=>["strong",0]},
    em:{parseDOM:[{tag:"em"},{tag:"i"}],toDOM:()=>["em",0]}}
});

const types=["rectangle","ellipse","diamond","freedraw","line","arrow","text"];
const numeric=["x","y","width","height","angle","strokeWidth","roughness","opacity","fontFamily","fontSize","lineHeight","seed","version","versionNonce"];
const enums={strokeStyle:["solid","dotted","dashed"],fillStyle:["hachure","cross-hatch","solid","zigzag"],
  textAlign:["left","center","right"],verticalAlign:["top","middle","bottom"]};
const keys=["id","type",...numeric,...Object.keys(enums),"strokeColor","backgroundColor","text","originalText","points","pressures","simulatePressure","index"];
export function projectElement(el){
  if(!types.includes(el.type)||el.isDeleted)return null;
  return Object.fromEntries(keys.filter(k=>el[k]!=null).map(k=>[k,el[k]]));
}
export function validElement(id,e){
  const n=v=>typeof v==="number"&&Number.isFinite(v)&&Math.abs(v)<=1e7;
  return /^[\w-]{1,64}$/.test(id)&&e&&e.id===id&&types.includes(e.type)&&
    Object.keys(e).every(k=>keys.includes(k))&&["x","y","width","height"].every(k=>n(e[k]))&&
    numeric.every(k=>e[k]===undefined||(["versionNonce","seed"].includes(k)?Number.isSafeInteger(e[k]):n(e[k])))&&
    Object.entries(enums).every(([k,vs])=>e[k]===undefined||vs.includes(e[k]))&&
    ["strokeColor","backgroundColor"].every(k=>/^(transparent|#[0-9a-f]{3,8})$/i.test(e[k]))&&
    ["text","originalText"].every(k=>e[k]===undefined||(typeof e[k]==="string"&&e[k].length<=8000))&&
    (e.type!=="text"||typeof e.text==="string")&&
    (e.index===undefined||typeof e.index==="string"&&/^[a-zA-Z0-9]{1,64}$/.test(e.index))&&
    (e.points===undefined?!["freedraw","arrow","line"].includes(e.type):Array.isArray(e.points)&&e.points.length<=4096&&e.points.every(p=>Array.isArray(p)&&p.length===2&&p.every(n)))&&
    (e.pressures===undefined||Array.isArray(e.pressures)&&e.pressures.length<=4096&&e.pressures.every(n))&&
    (e.simulatePressure===undefined||typeof e.simulatePressure==="boolean");
}
