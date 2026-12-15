// Compare immutable source cohorts, not row counts in a particular learner's account.
import fs from "node:fs";
import path from "node:path";
import ts from "typescript";
const root=path.resolve(process.argv[2]||"frontend/src"), rows=[], forms=[], files=[];
function scan(dir){for(const ent of fs.readdirSync(dir,{withFileTypes:true})){
 const p=path.join(dir,ent.name);if(ent.isDirectory()){scan(p);continue}if(!p.endsWith(".tsx"))continue;
 const file=path.relative(root,p).split(path.sep).join("/"),sf=ts.createSourceFile(p,fs.readFileSync(p,"utf8"),ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX);
 const controls=[],labels=[];const tag=n=>n.tagName.getText(sf),attr=(n,k)=>n.attributes.properties.find(a=>a.name?.getText(sf)===k);
 const val=(n,k)=>{const a=attr(n,k);return !a?null:!a.initializer?"true":ts.isJsxExpression(a.initializer)?a.initializer.expression?.getText(sf):a.initializer.text};
 const line=n=>sf.getLineAndCharacterOfPosition(n.getStart(sf)).line+1;
 function visit(n){if(ts.isJsxOpeningElement(n)||ts.isJsxSelfClosingElement(n)){const t=tag(n);
 if(t==="form")forms.push({file,line:line(n)});if(t==="label")labels.push(n.parent);
 if(["input","textarea","select"].includes(t)&&val(n,"type")!=="hidden")controls.push(n)}ts.forEachChild(n,visit)}visit(sf);
 if(controls.length)files.push(file);
 controls.forEach((n,i)=>{let a=[];for(let q=n.parent;q;q=q.parent)if(ts.isJsxElement(q))a.push(q);
 const ancestor=t=>a.find(q=>tag(q.openingElement)===t),id=val(n,"id");
 const label=ancestor("label")||labels.find(l=>id&&val(l.openingElement,"htmlFor")===id);
 const wrapper=ancestor("FormField")||ancestor("Field")||ancestor("FieldGroup"),group=ancestor("fieldset");
 const caption=label?label.children.filter(c=>c!==n&&(ts.isJsxText(c)||ts.isJsxExpression(c)||ts.isJsxSelfClosingElement(c)&&tag(c)==="FieldMark"||ts.isJsxElement(c)&&tag(c.openingElement)==="span")).map(c=>c.getText(sf)).join(" "):wrapper?val(wrapper.openingElement,"label")||"":"";
 const legend=group?.children.find(c=>ts.isJsxElement(c)&&tag(c.openingElement)==="legend")?.getText(sf)||"";
 const rule=val(n,"required")??val(n,"aria-required")??(wrapper?val(wrapper.openingElement,"required"):null);
 const delegated=sf.text.includes("<FieldMark required={required}")&&(wrapper&&["Field","FieldGroup"].includes(tag(wrapper.openingElement))||rule==="compulsory"&&sf.text.includes("<Input compulsory"));
 const mark=Boolean(delegated)||caption.includes("<FieldMark")||Boolean(wrapper&&tag(wrapper.openingElement)==="FormField"&&rule!==null&&fs.readFileSync(path.join(root,"components/shared/FormField.tsx"),"utf8").includes("<FieldMark"));
 rows.push({file,index:i,line:line(n),rule,mark,groupMark:legend.includes("<FieldMark"),written:/\((?:required|compulsory)\)/i.test(caption),star:/\s\*["<]/.test(caption),type:val(n,"type")||tag(n),caption:caption.slice(0,120)});
 });
}}
scan(root);
const count=f=>rows.filter(f).length;
const summary={sourceFiles:files.length,nativeForms:forms.length,visibleControlSites:rows.length,declaredAlways:count(r=>r.rule==="true"),declaredConditional:count(r=>r.rule!=null&&!["true","false"].includes(r.rule)),declaredOptional:count(r=>r.rule==="false"),withoutExplicitRule:count(r=>r.rule==null),oldWordSites:count(r=>r.written),declaredWithoutDetectedMark:count(r=>r.rule!=null&&r.rule!=="false"&&!r.mark&&!r.groupMark)};
console.log(JSON.stringify(summary));
const check = process.argv.includes("--check");
if (check && (!summary.visibleControlSites || summary.oldWordSites || summary.declaredWithoutDetectedMark)) {
  for (const row of rows) {
    if (row.written || (row.rule != null && row.rule !== "false" && !row.mark && !row.groupMark)) {
      console.error(`${row.file}:${row.line}: check required-field indicator`);
    }
  }
  process.exitCode = 1;
}
if (process.env.TCAREER_EVIDENCE_DIR) {
  const name = (!check && process.argv[3]) || "required-field-inventory.json";
  const out = path.join(process.env.TCAREER_EVIDENCE_DIR, name);
  fs.writeFileSync(out, JSON.stringify({summary,forms,rows},null,2));
  console.log(out);
}
