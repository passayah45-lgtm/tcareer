import assert from "node:assert/strict";
import {localOrigin} from "./local-origin.mjs";
import {join} from "node:path";
import {chromium} from "playwright";
// Only the isolated pytest launcher supplies disposable logins and its own two servers.
if(process.stdin.isTTY||process.env.TEST_LOCAL_ORIGIN)throw new Error("Run verify_career_browser.py against the disposable test database.");
let payload="";for await(const part of process.stdin)payload+=part;
const {accounts,ui,backend}=JSON.parse(payload);
for(const address of [ui,backend])assert.ok(/^http:\/\/127\.0\.0\.1:\d+$/.test(address)&&![3516,3517,3518,3519,8182,8183].includes(Number(new URL(address).port)));
const proxy=await localOrigin(ui,backend);const origin=proxy.origin;
const dir=process.env.TCAREER_EVIDENCE_DIR;
assert.ok(dir?.startsWith("D:\\T-Career-Development\\evidence\\"));
const desk="/language-learning/academic",career="/language-learning/career-english",manage=career+"/manage";
const exact=(p,label)=>p.getByRole("button",{name:label,exact:true});
try{for(const [channel,example,subject] of [["chrome","Museum labels","Conservation"],["msedge","Delivery updates","Distribution"]]){
 const browser=await chromium.launch({channel});
 try{
  async function capture(p,screen){
   for(const width of [1280,820,390])for(const theme of ["light","dark"]){
    await p.setViewportSize({width,height:880});
    await p.emulateMedia({colorScheme:theme,reducedMotion:"reduce"});
    await p.evaluate(t=>document.documentElement.classList.toggle("dark",t==="dark"),theme);
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),screen+" overflow at "+width);
    await p.screenshot({path:join(dir,[channel,screen,width,theme].join("-")+".png"),fullPage:true});
   }
   await p.setViewportSize({width:1280,height:880});
  }
  async function login(fixture,path){
   const account=accounts[fixture];
   assert.equal(account.email,fixture+"@classroom.example.test");
   const p=await browser.newPage({viewport:{width:1280,height:900}});
   await p.route(u=>u.origin!==origin,r=>r.abort());
   await p.goto(origin+"/login?next="+encodeURIComponent(path));
   await p.locator("#login-email").fill(account.email);await p.locator("#login-password").fill(account.password);
   await exact(p,"Sign in").click();await p.waitForURL(origin+path);
   return p;
  }
  const pub=await login("academic-publish-qa",manage);
  const seed=channel==="chrome"?"Education and Research":"Logistics and Transportation";
  await pub.getByLabel("Search categories").fill(seed);await exact(pub,"Edit "+seed).click();
  // Add industry metadata to a blank local seed; never replace existing metadata.
  const industry=pub.getByLabel("Industry");
  if(!await industry.inputValue())await industry.fill(seed);
  await capture(pub,"editor");
  await exact(pub,"Save category").click();await pub.getByText("Category saved.").waitFor();
  const name="Demo "+subject+" "+Date.now(),title=name+" pathway";
  await exact(pub,"Add category").click();await pub.getByLabel("Category name").fill(name);
  await pub.getByLabel("Industry").fill(subject);await pub.getByLabel("Category icon").selectOption("education");await exact(pub,"Save category").click();
  await pub.getByLabel("Search categories").fill(name);await exact(pub,"Edit "+name).waitFor();
  await exact(pub,"Edit "+name).click();
  assert.equal(await pub.getByLabel("Category icon").inputValue(),"education");
  await pub.getByLabel("Description").fill("Use reviewed material for this local demonstration.");
  await exact(pub,"Save category").click();await pub.getByText("Category saved.").waitFor();
  const a=await login("academic-author-qa",desk);
  await exact(a,"New material").click();await a.getByLabel("Material type").selectOption("curriculum");
  await a.getByLabel("Title",{exact:true}).fill(title);
  await a.getByLabel("Recommended CEFR level").selectOption("A2");
  await a.getByRole("checkbox",{name:new RegExp("^"+name)}).check();
  const course="Demo: "+example+" English";
  await a.getByRole("checkbox",{name:new RegExp("^"+course)}).check();
  for(const [label,value] of [["Learning objective","Use workplace vocabulary."],["Content source","Local QA authored example."],["Licence or permission","Local demonstration only."]]){
    await a.getByLabel(label,{exact:true}).fill(value);
  }
  await exact(a,"Curriculum and modules").click();await a.getByLabel("Intended learners").fill("Adult English learners.");await a.getByLabel("Completion requirements").fill("Complete the example activity.");
  await exact(a,"Add module").click();await a.getByLabel("Module title").fill("Vocabulary");
  await a.getByLabel("Module objective").fill("Recognize the example term.");
  await a.getByRole("group",{name:"Courses and activities",exact:true}).getByRole("checkbox",{name:new RegExp("^Demo: "+example+" practice")}).check();
  await exact(a,"Save draft").click();await exact(a,"Submit for review").click();await a.getByText("Awaiting review",{exact:true}).waitFor();
  for(const [actor,action,result] of [["review","Approve content","Ready to publish"],["publish","Publish edition","Published"]]){
   const p=actor==="publish"?pub:await login("academic-review-qa",desk);
   if(actor==="publish")await p.goto(origin+desk);
   await p.getByRole("button",{name:new RegExp(title)}).click();await exact(p,action).click();
   await p.getByText(result,{exact:true}).waitFor();
  }
  const learner=await login("student-qa-moveeduauto",career);
  await learner.getByRole("link",{name:/Job Interview English/}).waitFor();
  await capture(learner,"catalogue");
  await learner.getByRole("link",{name:/Job Interview English/}).click();
  await learner.getByText("No published courses match this selection.",{exact:true}).waitFor();
  await learner.goto(origin+career);
  await learner.getByLabel("Industry").selectOption(subject);
  await learner.getByLabel("English level").selectOption("A2");
  await learner.getByLabel("Search courses or subjects").fill(name);
  await exact(learner,"Search").click();
  await learner.getByRole("link",{name:new RegExp("^"+name+" "+subject)}).click();
  await learner.getByRole("heading",{name,exact:true}).waitFor();
  const categoryUrl=learner.url();
  const courseLink=learner.getByRole("link",{name:new RegExp(course)});
  await courseLink.waitFor();
  await capture(learner,"subject");
  await courseLink.click();await learner.getByRole("heading",{name:course,exact:true}).waitFor();
  const enroll=learner.getByRole("button",{name:/Enroll for free/i});
  const learning=learner.getByRole("button",{name:/^(Start learning|Continue learning)$/i}).or(learner.getByRole("link",{name:"Review course",exact:true})).first();
  await enroll.or(learning).first().waitFor();
  if(await enroll.isVisible())await enroll.click();else await learning.click();
  await learner.waitForURL(u=>u.origin===origin&&u.pathname.startsWith("/learn/"));
  const complete=learner.getByRole("button",{name:"Mark lesson complete",exact:true});
  const done=learner.getByRole("button",{name:"Lesson completed",exact:true});
  await complete.or(done).first().waitFor();
  if(await complete.isVisible()){
   const target=new URL(learner.url()).pathname;
   await learner.goto(origin+"/language-learning/continue");
   await learner.locator('a[href="'+target+'"]').first().click();
   await complete.click();
  }
  await done.waitFor();await learner.goto(categoryUrl);
  await learner.getByText("1 of 1 lesson completed",{exact:true}).waitFor();
  await pub.goto(origin+manage);await pub.getByLabel("Search categories").fill(name);await exact(pub,"Archive "+name).click();
  await exact(pub,"Cancel").click();await exact(pub,"Edit "+name).waitFor();await exact(pub,"Archive "+name).click();
  await exact(pub,"Confirm archive").click();
  await pub.getByText("Category archived.").waitFor();await learner.goto(origin+career);
  await learner.getByRole("link",{name:/Job Interview English/}).waitFor();
  assert.equal(await learner.getByRole("link",{name:new RegExp(name)}).count(),0);
  await pub.getByRole("combobox",{name:/^Status\b/}).selectOption("archived");await exact(pub,"Restore "+name).click();
  await exact(pub,"Confirm restore").click();await pub.getByText("Category restored.").waitFor();
  await learner.goto(categoryUrl);await learner.getByText("1 of 1 lesson completed",{exact:true}).waitFor();
  console.log(channel+": creation, independent publication, learner progress and archive verified; 18 responsive captures");
 }finally{await browser.close();}
}}finally{await proxy.close();}
