// Run the shipped route evaluator without a Next server or a second role engine.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {test} from "node:test";
import {runInNewContext} from "node:vm";
import ts from "typescript";

test("production browser keeps refresh and logout on the session host", async () => {
  const dockerfile=await readFile(new URL("../Dockerfile",import.meta.url),"utf8");
  assert.match(dockerfile.split("RUN npm run build")[0],/^ENV NEXT_PUBLIC_SAME_ORIGIN_API=1$/m);
  const source=await readFile(new URL("../src/lib/api/client.ts",import.meta.url),"utf8");
  const js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText;
  const env={NODE_ENV:"production",NEXT_PUBLIC_API_URL:"https://example.test/api/v1",NEXT_PUBLIC_SAME_ORIGIN_API:"1"};
  const calls=[];
  const axios={
    create:({baseURL})=>({baseURL,interceptors:{request:{use(){}},response:{use(){}}}}),
    post:async (url,body,config)=>{
      calls.push([url,config.headers["X-CSRFToken"],config.withCredentials]);
      return {data:{access:"synthetic"}};
    },
  };
  const storage={getItem:()=>null,setItem(){},removeItem(){}};
  function load(browser) {
    const exports={};
    runInNewContext(js,{exports,require:()=>({default:axios}),process:{env},navigator:{},
      crypto:{randomUUID:()=>"test"},localStorage:storage,document:{cookie:"tcareer_csrf=sample"},
      window:browser?{localStorage:storage}:undefined});
    return exports;
  }
  assert.equal(load(false).default.baseURL,env.NEXT_PUBLIC_API_URL);
  const client=load(true);
  assert.equal(client.default.baseURL,"/api/v1");
  await client.refreshAccessToken();
  await client.endSession();
  assert.deepEqual(calls,[["/api/v1/auth/token/refresh/","sample",true],["/api/v1/auth/logout/","sample",true]]);
});

async function compiled(file, imports={}){
  const source=await readFile(new URL("../src/lib/auth/"+file+".ts",import.meta.url),"utf8");
  let js=ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.ESNext,target:ts.ScriptTarget.ES2022}}).outputText;
  for(const [specifier,url] of Object.entries(imports))js=js.replace(specifier,url);
  return "data:text/javascript;base64,"+Buffer.from(js).toString("base64");
}
const {activeWorkspace,tenantScope,dashboardTarget,siteLinks}=await import(await compiled("workspace-contract",{
  "./catalogue-access":await compiled("catalogue-access")
}));
const none={links:{},home:"/settings/notifications",languages:{},manage_languages:false,
  personal:false,language_learner:false,tenants:{Organization:[],Recruiting:[],jobs:[],import:[]}};
const l="/language-learning";
test("global links keep public browsing separate from learner routes",()=>{
  const learner={...none,home:"/dashboard",links:{Learning:"/dashboard"},language_learner:true};
  const review={...none,home:"/reviewer/dashboard",links:{"LMS Review":"/reviewer/dashboard"}};
  for(const nav of [undefined,none,review,learner]){
    for(const [path,section] of [["/","Home"],["/tracks/test","Tracks"],["/jobs/123","Jobs"],
      ["/courses/abc","Courses"],[l+"/languages/fr","Language Learning"]]){
      const rows=siteLinks(path,nav);
      assert.deepEqual(rows.filter(r=>r.current).map(r=>r.label),[section]);
      assert.equal(rows.find(r=>r.label==="Language Learning").href,nav===learner?l:l+"/languages");
      assert.deepEqual(rows.map(r=>r.label),["Home","Courses","Language Learning","Tracks","Jobs"]);
      assert.equal(activeWorkspace("/profile",nav).allowed,nav===learner);
      assert.equal(dashboardTarget(nav),nav?.home);
      assert.equal(new Set(rows.map(r=>r.href)).size,rows.length);
    }
  }
});
test("return from public browsing uses current grants, not a stale multi-role destination",()=>{
  const home="/instructor/dashboard";
  const dual={...none,home,links:{"Course instructor":home,"LMS Review":"/reviewer/dashboard"}};
  assert.equal(dashboardTarget(dual,"LMS Review"),"/reviewer/dashboard");
  assert.equal(dashboardTarget({...dual,links:{"Course instructor":home}},"LMS Review"),home);
  assert.equal(dashboardTarget(none,"LMS Review"),none.home);
  assert.equal(dashboardTarget(undefined,"LMS Review"),undefined);
  assert.equal(dashboardTarget({...none,departments:[{}]},"Department workspace"),"/departments");
  assert.equal(dashboardTarget(none,"Department workspace"),none.home);
});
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
