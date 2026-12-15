// Run the shipped route evaluator without a Next server or a second role engine.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {test} from "node:test";
import ts from "typescript";

async function compiled(file, imports={}){
  const source=await readFile(new URL("../src/lib/auth/"+file+".ts",import.meta.url),"utf8");
  let js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText;
  for(const [specifier,url] of Object.entries(imports))js=js.replace(specifier,url);
  return "data:text/javascript;base64,"+Buffer.from(js).toString("base64");
}
const {activeWorkspace,tenantScope}=await import(await compiled("workspace-contract",{
  "./catalogue-access":await compiled("catalogue-access")
}));
const none={links:{},home:"/settings/notifications",languages:{},manage_languages:false,
  personal:false,language_learner:false,tenants:{Organization:[],Recruiting:[],jobs:[],import:[]}};
const l="/language-learning";
test("department discovery never implies a separate platform or publishing role",()=>{
  const page="/departments";
  for(const name of ["Academic publishing","Platform administration","Staff and access"]){
    assert.equal(activeWorkspace(page,{...none,links:{[name]:"/"}}).allowed,false);
  }
  const nav={...none,departments:[{mode:"staff",key:"a"},{mode:"director",key:"b"}]};
  assert.equal(activeWorkspace(page,nav).allowed,true);
  for(const other of ["/platform/dashboard","/platform/staff","/platform/operations",l+"/academic"]){
    assert.equal(activeWorkspace(other,nav).allowed,false);
  }
  assert.equal(activeWorkspace(page,{...nav,departments:[]}).allowed,false);
});
test("Control Center requires both platform access and the specific workbench grant",()=>{
  const platform={...none,links:{"Platform administration":"/platform/dashboard"}};
  const director={...none,links:{"Staff and access":"/platform/staff"}};
  assert.equal(activeWorkspace("/platform/staff",director).allowed,true);
  assert.equal(activeWorkspace("/platform/audit",director).allowed,false);
  for(const [page,ability] of [["/platform/verification","verification"],["/platform/academic-audit","academic"]]){
    const administration={[ability]:true};
    assert.equal(activeWorkspace(page,platform).allowed,false);
    assert.equal(activeWorkspace(page,{...director,administration}).allowed,false);
    assert.equal(activeWorkspace(page,{...platform,administration}).allowed,true);
  }
});
test("certification needs the academic workspace and its explicit capability",()=>{
  const path=l+"/academic/certification";
  const academic={...none,links:{"Academic publishing":l+"/academic"}};
  assert.equal(activeWorkspace(path,{...none,certification:true,language_learner:true}).allowed,false);
  assert.equal(activeWorkspace(path,academic).allowed,false);
  assert.equal(activeWorkspace(path,{...none,certification_desk:true}).allowed,false);
  assert.equal(activeWorkspace(path,{...academic,certification_desk:true}).allowed,true);
});
const grants={
  "Language teaching":["/instructor/language-teaching/dashboard","/instructor/language-teaching/reviews","/instructor/language-teaching/packages",l+"/languages/fr/offer"],
  "Course instructor":["/instructor/dashboard","/instructor/courses/new"],
  "LMS Review":["/reviewer/dashboard","/reviewer/queue"],
  "AI evaluation":["/ai/reviewer"],
  "Academic publishing":[l+"/academic"],
  "Professional categories":[l+"/career-english/manage"],
  "Academic review":["/platform/english-reviews"],
  "Review moderation":["/review/english-teacher-ratings"],
  "Staff and access":["/platform/staff"],
  "Staff invitations":["/staff/invitations"],
  "Platform administration":["/platform/dashboard","/platform/operations","/ai/admin","/ai/quality"]
};

test("every page has an explicit public, account, resource or workspace boundary",async()=>{
  const pages=await readdir(new URL("../src/app/",import.meta.url),{recursive:true});
  for(const file of pages.filter(f=>f.endsWith("page.tsx"))){
    const path="/"+file.split(/[\\/]/).slice(0,-1).filter(part=>!part.startsWith("(")).join("/");
    if(/\((public|auth)\)/.test(file)||path.includes("[[...path]]")||
       /^\/language-learning\/(teachers|career-english)(\/|$)/.test(path)&&!path.endsWith("/manage")){
      if(!path.includes("[[...path]]"))assert.equal(activeWorkspace(path,none),null,path);
      continue;
    }
    const route=activeWorkspace(path,none);
    assert.ok(route,path);
    assert.equal(route.allowed,/^\/(settings|learn|quiz)\//.test(path),path);
  }
});
test("independent and paired workspace projections never enable a third workspace",()=>{
  const names=Object.keys(grants);
  for(const first of names)for(const second of names){
    const links=Object.fromEntries([first,second].map(k=>[k,grants[k][0]]));
    const nav={...none,links};
    for(const [name,paths] of Object.entries(grants))for(const path of paths){
      const route=activeWorkspace(path,nav);
      assert.equal(route.name,name,path);
      assert.equal(route.allowed,name===first||name===second,path);
    }
    assert.equal(activeWorkspace(l,nav).allowed,false);
    assert.equal(activeWorkspace(l+"/languages/manage",nav).allowed,false);
  }
});
test("learner, editorial mandate, offer review and tenant scopes are independent",()=>{
  const nav={...none,links:{Learning:"/courses"},languages:{fr:{review:false}},tenants:{
    Organization:["a","b"],import:["b"],Recruiting:["c"],jobs:["d"]}};
  assert.equal(activeWorkspace(l,nav).allowed,false);
  assert.equal(activeWorkspace(l,{...nav,language_learner:true}).allowed,true);
  assert.equal(activeWorkspace(l+"/packages",{...nav,language_learner:true}).allowed,true);
  assert.equal(activeWorkspace(l+"/subscriptions",{...nav,language_learner:true}).allowed,true);
  assert.equal(activeWorkspace(l+"/subscriptions",{...none,links:{"Language teaching":"/instructor/language-teaching/dashboard"}}).allowed,false);
  assert.equal(activeWorkspace(l+"/packages",{...none,links:{"Language teaching":"/instructor/language-teaching/dashboard"}}).allowed,false);
  assert.equal(activeWorkspace(l+"/languages/fr/academic",nav).allowed,true);
  assert.equal(activeWorkspace(l+"/languages/fr/review",nav).allowed,false);
  assert.equal(activeWorkspace(l+"/languages/de/academic",nav).allowed,false);
  assert.equal(activeWorkspace(l+"/languages/fr/academic",none).allowed,false);
  assert.deepEqual(tenantScope("/organization/dashboard",nav),["a","b"]);
  assert.deepEqual(tenantScope("/organization/import",nav),["b"]);
  assert.deepEqual(tenantScope("/recruiter/pipeline",nav),["c"]);
  assert.deepEqual(tenantScope("/recruiter/jobs/new",nav),["d"]);
});
