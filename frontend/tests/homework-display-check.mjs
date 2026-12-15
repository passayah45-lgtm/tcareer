import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import assert from "node:assert/strict";
const [phase,width="1280"]=process.argv.slice(2);
assert.ok(["before","after"].includes(phase));
const browser=await chromium.launch({channel:"chrome"}),origin="http://localhost:3457";
try{
 const p=await browser.newPage({viewport:{width:Number(width),height:850}});
 const c=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","instructor-qa-canvasowner.json")));
 const path="/instructor/language-teaching/lessons/7be97063-d762-4354-a474-4e4fca22201d/materials";
 await p.goto(origin+"/login?next="+encodeURIComponent(path));await p.locator("[name=email]").fill(c.email);await p.locator("[name=password]").fill(c.password);await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+path);
 await p.getByRole("link",{name:"Homework",exact:true}).click();
 const start=performance.now();await p.getByRole("button",{name:"New assignment"}).click();const title=p.locator("input[name=title]");await title.waitFor();
 const info=await title.evaluate(el=>({border:getComputedStyle(el).borderLeftWidth,display:getComputedStyle(el).display,width:el.getBoundingClientRect().width}));
 console.log(phase,width,info,"editor load ms",Math.round(performance.now()-start));if(phase==="after")assert.ok(parseFloat(info.border)>=1&&info.width>100&&info.display==="block");
}finally{await browser.close();}
