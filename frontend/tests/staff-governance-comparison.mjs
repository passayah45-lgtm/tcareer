// Side-by-side evidence using the untouched previous academic build and the candidate.
import assert from "node:assert/strict";
import {readFile,mkdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
const browser=await chromium.launch({channel:"chrome"}),folder=join(process.env.TEMP,"governance-comparison");
await mkdir(folder,{recursive:true});
try{
 for(const [version,port] of [["before",3481],["after",3483]]){
  for(const [role,file,route,heading] of [
   ["academic","academic-author-qa.json","/language-learning/academic","Academic publishing"],
   ["learner","student-qa-suiteacademic.json","/language-learning/curriculum","English curriculum and resources"]]){
   const p=await browser.newPage(),origin="http://localhost:"+port;
   const user=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private",file),"utf8"));
   assert.ok(user.email.endsWith("@classroom.example.test"));
   await p.goto(origin+"/login?next="+encodeURIComponent(route));
   await p.getByLabel("Email address",{exact:true}).fill(user.email);await p.locator("[name=password]").fill(user.password);
   await p.getByRole("button",{name:"Sign in",exact:true}).click();await p.waitForURL(origin+route);
   await p.getByRole("heading",{name:heading,exact:true}).waitFor();
   if(role==="academic")await p.getByRole("button",{name:"New material"}).waitFor();
   else{
    await p.getByRole("combobox",{name:/CEFR level/}).selectOption("A1");
    await p.getByRole("button",{name:"Search",exact:true}).click();
    await p.getByRole("button",{name:/Curriculum.*Introducing yourself/i}).first().waitFor();
    if(version==="after")await p.getByRole("heading",{name:"Curricula",exact:true}).waitFor();
   }
   for(const width of [1280,820,390])for(const theme of ["light","dark"]){
    await p.setViewportSize({width,height:900});await p.emulateMedia({colorScheme:theme});
    await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await p.screenshot({path:join(folder,[version,role,width,theme].join("-")+".png"),fullPage:true});
   }
   await p.close();
  }
 }
 console.log("24 before/after academic and learner screenshots; existing records unchanged.");
}finally{await browser.close()}
