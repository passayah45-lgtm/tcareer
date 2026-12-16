import assert from "node:assert/strict";
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const phase=process.argv[2],before=phase==="before";
assert.ok(before||phase==="after");
const origin=previewOrigin(before?"http://localhost:3469":"http://localhost:3471");
const dir=join("D:/T-Career-Development/classroom-qa-temp/dashboard-composition",phase);
await mkdir(dir,{recursive:true});
const browser=await chromium.launch({channel:"chrome"}),results=[];
try {
 for(const teacher of [false,true]){
  const role=teacher?"instructor":"student",ctx=await browser.newContext();
  const p=await ctx.newPage(),errors=[];p.on("pageerror",e=>errors.push(e.name));
  const root=teacher?"/instructor/language-teaching":"/language-learning";
  const dest=root+"/dashboard",cred=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,
    "TCareer-Classroom-Private",role+"-qa-canvasowner.json"),"utf8"));
  await p.goto(origin+"/login?next="+encodeURIComponent(dest));
  await p.locator("[name=email]").fill(cred.email);await p.locator("[name=password]").fill(cred.password);
  await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+dest);
  await p.getByRole("navigation",{name:"Homework and feedback"}).waitFor();
  await p.waitForFunction(()=>!document.querySelector("main")?.textContent.includes("Loading lesson history"));
  await p.waitForLoadState("networkidle");
  const links=p.getByRole("navigation",{name:"Homework and feedback"}).getByRole("link");
  assert.equal(await links.count(),2);
  assert.equal(await p.locator('a[href*="/materials#homework"],a[href$="/materials#feedback"]').count(),0);
  for(const width of [1280,820,390]){
   await p.setViewportSize({width,height:850});
   for(const theme of ["light","dark"]){
    await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
    await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
    await p.evaluate(()=>document.fonts.ready);await p.locator("h1").waitFor();
    await p.evaluate(()=>Promise.all(document.getAnimations().filter(a=>a.effect?.getTiming().iterations!==Infinity).map(a=>a.finished.catch(()=>{}))));
    const size=await p.evaluate(()=>({height:document.documentElement.scrollHeight,overflow:document.documentElement.scrollWidth-innerWidth}));
    assert.ok(size.overflow<=1);
    const image=role+"-"+width+"-"+theme+".png";
    await p.screenshot({path:join(dir,image),fullPage:true,animations:"disabled"});
    results.push({role,width,theme,image,...size});
   }
  }
  assert.deepEqual(errors,[]);await ctx.close();
 }
}finally{await browser.close();await writeFile(join(dir,"index.json"),JSON.stringify(results,null,2));}
console.log(phase,results.length,"full-page screenshots");
if(!before){
 const pairs=results.map(({role,width,theme,image})=>`<section><h2>${role==="student"?"Learner":"Teacher"} · ${width}px · ${theme}</h2><div>${["before","after"].map(v=>`<figure><figcaption>${v==="before"?"Before":"After"}</figcaption><a href="${v}/${image}"><img loading="lazy" alt="${role} dashboard ${v}, ${width}px in ${theme} appearance" src="${v}/${image}"></a></figure>`).join("")}</div></section>`).join("");
 await writeFile(join(dir,"../comparison.html"),`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Dashboard layout comparison</title><style>body{font:16px system-ui;margin:1rem auto;padding:0 1rem;max-width:1060px;color:#182639}section{border-top:1px solid #abb6c8;margin:2rem 0}section>div{display:grid;grid-template-columns:1fr 1fr;gap:12px}figure{margin:0}figcaption{margin-bottom:8px}img{max-width:100%;height:auto;border:1px solid #b5bfcc;box-sizing:border-box}h2{font-size:1rem}</style><h1>English dashboard layout comparison</h1><p>Open an image for the original full-page capture.</p>${pairs}</html>`);
}
