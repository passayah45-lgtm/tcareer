// Source inventory only: runtime label visibility and conditional fields also need Chrome verification.
import ts from "typescript";
import fs from "node:fs";
import path from "node:path";
import {fileURLToPath} from "node:url";
const root=fileURLToPath(new URL("../src/",import.meta.url));
const findings=[], contextual=[];
let controls=0;
function walk(dir){
 for(const f of fs.readdirSync(dir,{withFileTypes:true})){
  const file=path.join(dir,f.name); if(f.isDirectory()){walk(file);continue}
  if(!file.endsWith(".tsx"))continue;
  const src=ts.createSourceFile(file,fs.readFileSync(file,"utf8"),ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
  const tags=[],labels=new Set();
  const attr=(n,k)=>n.attributes.properties.find(p=>p.name?.getText(src)===k)?.initializer?.getText(src);
  function visit(n){
   if(ts.isJsxOpeningElement(n)||ts.isJsxSelfClosingElement(n)){
    const tag=n.tagName.getText(src);
    if(tag==="label")labels.add(attr(n,"htmlFor"));
    if(["input","textarea","select"].includes(tag))tags.push(n);
   }
   ts.forEachChild(n,visit);
  }
  visit(src);
  for(const n of tags){
   if(attr(n,"type")==='"hidden"')continue;
   controls++;
   let p=n.parent,wrapped=false;
   while(p){if(ts.isJsxElement(p)&&["label","FormField","Field","FieldGroup"].includes(p.openingElement.tagName.getText(src))){wrapped=true;break}p=p.parent}
   if(wrapped||attr(n,"id")&&labels.has(attr(n,"id")))continue;
   let owner=n.parent,fn="",section;
   while(owner){
    if(ts.isFunctionDeclaration(owner))fn=owner.name?.text;
    if(ts.isJsxElement(owner)&&owner.openingElement.tagName.getText(src)==="SectionCard")section=owner.openingElement;
    owner=owner.parent;
   }
   // These controls receive their visible name from a component or a question, or are not visible.
   const rel=path.relative(root,file).split(path.sep).join("/");
   const reason=attr(n,"type")==='"file"'&&(/hidden/.test(attr(n,"className")||"")||n.attributes.properties.some(p=>p.name?.text==="hidden"))?"Hidden file picker with named trigger":
    /\/(resume|portfolio)\/edit\/page\.tsx$/.test(rel)&&["Input","Textarea"].includes(fn)?"Input implementation; inspect caller":
    section&&attr(section,"fieldId")&&attr(section,"fieldId")===attr(n,"id")?"Section heading is the field label":
    rel==="components/english/StudyPractice.tsx"&&attr(n,"aria-label")==="{q.prompt}"?"Visible question legend supplies the same prompt":null;
   if(reason){contextual.push({file:rel,reason});continue;}
   findings.push({file:path.relative(root,file).replaceAll("\\","/"),line:1+src.getLineAndCharacterOfPosition(n.getStart()).line,tag:n.tagName.getText(src),hint:["aria-label","placeholder","name","value","checked","onChange"].map(k=>attr(n,k)?.slice(0,85)).filter(Boolean).slice(0,3).join(" | ")});
  }
 }
}
walk(root);
if(process.argv.includes("--json"))console.log(JSON.stringify({controls,findings,contextual}));else{
 for(const f of findings)console.log(f.file+":"+f.line+" "+f.tag+" "+f.hint);
 console.log(controls+" native fields inspected; "+contextual.length+" contextual cases; "+findings.length+" unresolved associations.");
}

if(findings.length)process.exitCode=1;
