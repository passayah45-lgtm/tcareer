// Read-only acceptance check for two labelled bookings owned by the same demo pair.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
const [fresh,expired,pair]=process.argv.slice(2);
for(const id of [fresh,expired])assert.match(id,/^[0-9a-f-]{36}$/);
assert.notEqual(fresh,expired);assert.match(pair,/^qa-[a-z0-9]+$/);
const origin="http://localhost:3457",browser=await chromium.launch({channel:"chrome"});
try{
  for(const [role,width] of [["instructor",1280],["student",390]]){
    const base=role==="student"?"/language-learning/lessons/":"/instructor/language-teaching/lessons/";
    const ctx=await browser.newContext({viewport:{width,height:850},hasTouch:width===390,isMobile:width===390});
    const page=await ctx.newPage(),posts=[];
    page.on("request",r=>{if(r.method()==="POST"&&r.url().includes("/classroom/"))posts.push(r.method());});
    const creds=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",role+"-"+pair+".json"),"utf8"));
    await page.goto(origin+"/login?next="+encodeURIComponent(base+expired));
    await page.locator("[name=email]").fill(creds.email);await page.locator("[name=password]").fill(creds.password);
    await page.getByRole("button",{name:"Sign in",exact:true}).click();await page.waitForURL(origin+base+expired);
    await page.getByText("This lesson has ended. New classroom entry is closed.").waitFor();
    assert.equal(await page.getByRole("link",{name:"Join Classroom"}).count(),0);
    const next=page.getByRole("link",{name:"View next confirmed lesson"});
    assert.equal(await next.getAttribute("href"),base+fresh);
    await next.click();await page.waitForURL(origin+base+fresh);
    await page.getByRole("link",{name:"Join Classroom"}).click();await page.waitForURL(origin+base+fresh+"/classroom");
    await page.getByRole("button",{name:"Enter Classroom"}).waitFor();
    assert.equal(await page.getByLabel("Local camera preview").evaluate(v=>v.srcObject),null);
    assert.equal(await page.getByRole("button",{name:"Test microphone"}).getAttribute("aria-pressed"),"false");
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await page.screenshot({path:join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","prejoin-"+width+".png"),fullPage:true});
    await page.getByRole("button",{name:"Back to My Lessons"}).click();
    await page.waitForURL(origin+base.slice(0,-1));assert.deepEqual(posts,[]);
    await ctx.close();console.log(role,width,"expired lesson, correct next lesson, devices off, back navigation, no admission: passed");
  }
}finally{await browser.close();}
