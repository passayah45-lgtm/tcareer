import assert from "node:assert/strict";
import {join} from "node:path";

// Next and the disposable Django service are served through the same loopback origin.
export async function englishPilot(browser,origin,mode="english-pilot") {
  const started=Date.now();
  assert.ok(["localhost","127.0.0.1"].includes(new URL(origin).hostname));
  async function open(width) {
    const page=await browser.newPage({viewport:{width,height:850}});
    page.setDefaultTimeout(8000);
    page.setDefaultNavigationTimeout(12000);
    page.on("response",r=>{const path=new URL(r.url()).pathname;
      if(path.startsWith("/api/v1/")) console.info("English browser",Date.now()-started+"ms",width,r.request().method(),path,r.status());});
    await page.route(url=>url.origin!==origin,route=>route.abort());
    return page;
  }
  async function close(page) {
    await page.unrouteAll({behavior:"wait"});
    await page.close();
  }
  async function login(page,destination,email,password) {
    await page.goto(origin+"/login?next="+encodeURIComponent(destination));
    await page.locator('input[name="email"]').fill(email);
    await page.locator('input[name="password"]').fill(password);
    await page.getByRole("button",{name:"Sign in",exact:true}).click();
    await page.waitForURL(url=>url.pathname===destination);
  }
  if(mode==="teacher-corrections"){
    for(const [suffix,width] of [["approve",1280],["reject",390]]){
      const reviewer=await open(width),teacher=await open(width);
      try{
        await login(reviewer,"/platform/english-reviews",process.env.TCAREER_TEST_REVIEWER,process.env.TCAREER_TEST_PASSWORD);
        const offer=reviewer.getByRole("listitem").filter({has:reviewer.getByRole("heading",{name:"Fixture "+suffix,exact:true})});
        await offer.getByText("Request changes",{exact:true}).click();
        await offer.getByLabel("Qualifications",{exact:true}).check();
        await offer.getByLabel("Instructions for qualifications").fill("Specify your teaching diploma.");
        await offer.getByLabel("Confidential reviewer note (not shared)").fill("Review-only fixture note.");
        await offer.getByRole("button",{name:"Send request for changes"}).click();
        await offer.getByText("Waiting for the teacher to resubmit.").waitFor();
        await login(teacher,"/settings/notifications",process.env["TCAREER_TEST_"+suffix.toUpperCase()],process.env.TCAREER_TEST_PASSWORD);
        await teacher.locator("summary").filter({hasText:"Updates needed for your T-Career teaching application"}).press("Enter");
        const msg=teacher.locator("details[open]");
        assert.doesNotMatch(await msg.innerText(),/review-only|Specify your teaching diploma|https?:\/\//i);
        await msg.getByRole("link",{name:"Open Teacher Workspace"}).click();
        const status=teacher.getByRole("region",{name:"Your application"});
        await status.getByText("Your application needs a few updates before our team can complete the review.").waitFor();
        await status.getByText("Specify your teaching diploma.",{exact:false}).waitFor();
        assert.doesNotMatch(await teacher.locator("main").first().innerText(),/Review-only fixture note|Revision \d/);
        assert.ok(await teacher.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
        await status.getByRole("link",{name:"Edit application"}).click();
        await teacher.getByLabel("Qualifications",{exact:true}).fill("English teaching diploma");
        await teacher.getByRole("button",{name:"Resubmit application"}).click();
        await status.getByText("Your application has been received. Our team will review it.").waitFor();
        assert.equal(await teacher.getByRole("button",{name:"Publish approved offer"}).count(),0);
        await reviewer.reload();
        await offer.getByRole("button",{name:"Approve English capability and offer"}).click();
        await offer.getByRole("button",{name:"Suspend offer"}).waitFor();
      }finally{await close(teacher);await close(reviewer);}
    }
    return;
  }
  if(mode==="teacher-decisions"){
    const history="/settings/notifications",review="/platform/english-reviews";
    for(const [decision,width] of [["approve",1280],["reject",390]]){
      const page=await open(width);
      try {
        await login(page,review,process.env.TCAREER_TEST_REVIEWER,process.env.TCAREER_TEST_PASSWORD);
        const offer=page.getByRole("listitem").filter({has:page.getByRole("heading",{name:"Fixture "+decision,exact:true})});
        if(decision==="reject"){
          assert.ok(await offer.getByRole("button",{name:"Reject offer"}).isDisabled());
          await offer.getByLabel("Reason shared with the teacher if rejected").selectOption("biography");
        }
        const result=page.waitForResponse(r=>r.request().method()==="POST"&&r.url().includes("/reviews/offers/"));
        await offer.getByRole("button",{name:decision==="reject"?"Reject offer":"Approve English capability and offer"}).click();
        assert.equal((await result).status(),200);
      } finally {await close(page);}
      for(const size of [1280,390]){
        const teacher=await open(size);
        try {
          await login(teacher,history,process.env["TCAREER_TEST_"+decision.toUpperCase()],process.env.TCAREER_TEST_PASSWORD);
          const toggle=teacher.locator("summary").filter({hasText:"Read message"});await toggle.waitFor();
          await toggle.focus();await toggle.press("Enter");
          const message=teacher.locator("details[open]");
          const text=await message.innerText();
          assert.match(text,decision==="approve"?/ready to publish, but it is not public yet/:/biography does not yet describe/);
          assert.doesNotMatch(text,/https?:\/\/|reviewer|revision|request_id/i);
          assert.equal(await message.getByRole("link").count(),1);
          assert.ok(await teacher.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
          await message.getByRole("link",{name:"Open Teacher Workspace"}).click();
          await teacher.getByRole("region",{name:"Your application"}).waitFor();
          assert.equal(await teacher.getByRole("button",{name:"Publish approved offer"}).count(),decision==="approve"?1:0);
          const historyLink=teacher.getByRole("region",{name:"Your application"}).getByRole("link",{name:"Email delivery history"});
          await historyLink.focus();await historyLink.press("Enter");
          await teacher.waitForFunction(()=>document.activeElement?.id==="email-delivery-history");
          await toggle.click();
          assert.match(await teacher.locator("details[open]").innerText(),decision==="approve"?/not public yet/:/Your biography/);
        } finally {await close(teacher);}
      }
    }
    return;
  }
  if(mode==="sorted-pages"){
    for(const width of [1280,390]){
      const page=await open(width);
      try{
        await page.goto(origin+"/language-learning/teachers");
        await page.getByText("13 verified English teachers").waitFor();
        await page.locator("select[name=level]").selectOption("B1");
        await page.getByRole("button",{name:"Search teachers"}).click();
        await page.getByText("Applied filters: B1").waitFor();
        await page.getByRole("button",{name:"Next",exact:true}).click();
        await page.getByText("2 of 2",{exact:true}).waitFor();
        assert.deepEqual(await page.locator("article h2 a").allTextContents(),["Zulu"]);
        const result=page.waitForResponse(r=>r.url().includes("/english/teachers/?")&&new URL(r.url()).searchParams.get("sort")==="newest");
        await page.getByRole("combobox",{name:"Sort by"}).selectOption("newest");
        const params=new URL((await result).url()).searchParams;
        assert.equal(params.get("page"),"1");assert.equal(params.get("level"),"B1");
        await page.getByText("1 of 2",{exact:true}).waitFor();
        const names=await page.locator("article h2 a").allTextContents();
        assert.equal(names.length,12);assert.equal(names[0],"Zulu");
      }finally{await close(page);}
    }
    return;
  }
  if(mode==="specialties"){
    for(const width of [1280,390]){
      const page=await open(width);
      try{
        await login(page,"/language-learning/teachers",process.env.TCAREER_TEST_EMAIL,process.env.TCAREER_TEST_PASSWORD);
        const directory=page.locator("section").filter({has:page.getByRole("heading",{name:"English teachers",exact:true})});
        const links=directory.locator("article h2 a"),input=page.getByLabel("Teacher search");
        await page.getByText("9 verified English teachers").waitFor();
        const sort=directory.getByRole("combobox",{name:"Sort by"});
        assert.deepEqual(await sort.locator("option").allTextContents(),["Best Match","Newest Teachers","Name A to Z"]);
        await page.waitForFunction(()=>document.querySelector("article h2 a")?.textContent==="Fixture business");
        let documents=0;
        page.on("request",r=>{if(r.resourceType()==="document")documents++;});
        for(const [mode,first] of [["newest","toefl"],["name","academic"],["best_match","business"]]){
          await sort.selectOption(mode);
          await page.waitForFunction(expected=>document.querySelector("article h2 a")?.textContent===expected,"Fixture "+first);
        }
        assert.equal(documents,0);
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
        const labels=["General English","Conversational English","Business English","Academic English","Interview Preparation","Exam Preparation"];
        assert.deepEqual(await page.locator("select[name=specialization] option").allTextContents(),["Any",...labels]);
        for(const [term,codes] of [["general English",["general"]],["conversation",["conversation"]],["business English",["business"]],
          ["academic English",["academic"]],["job interview",["interviews"]],["IELTS",["ielts"]],["TOEFL",["toefl"]],
          ["General Exam Preparation",["general_exam"]],["exam preparation",["exam_preparation","general_exam","ielts","toefl"]]]){
          await input.fill(term);await input.press("Enter");
          await page.getByText("Applied filters: "+term,{exact:true}).waitFor();
          assert.deepEqual((await links.allTextContents()).sort(),codes.map(c=>"Fixture "+c).sort());
        }
        await sort.selectOption("name");
        await page.waitForFunction(()=>document.querySelector("article h2 a")?.textContent==="Fixture exam_preparation");
        assert.equal(await input.inputValue(),"exam preparation");
        assert.deepEqual(await links.allTextContents(),["Fixture exam_preparation","Fixture general_exam","Fixture ielts","Fixture toefl"]);
        await page.getByRole("link",{name:"Fixture ielts",exact:true}).click();
        await page.locator("#specializations").getByText("Exam Preparation (IELTS)",{exact:true}).waitFor();
        await page.getByRole("link",{name:"Back to teachers"}).click();
        await page.locator("select[name=specialization]").selectOption({label:"General English"});
        await page.getByRole("button",{name:"Search teachers"}).click();
        await page.getByText("Applied filters: General English").waitFor();
        await page.getByRole("button",{name:"Clear filters",exact:true}).click();
        await page.getByText("9 verified English teachers").waitFor();
        await page.getByRole("link",{name:"Fixture toefl",exact:true}).click();
        await page.getByText("This teacher has not added a public biography.").waitFor();
        assert.equal(await page.getByRole("heading",{name:/^(Qualifications|Experience)$/}).count(),0);
        assert.equal(await page.getByRole("link",{name:"Background",exact:true}).count(),0);
        await page.goto(origin+"/language-learning/teachers/00000000-0000-4000-8000-000000000000");
        await page.getByRole("heading",{name:"Teacher profile unavailable"}).waitFor();
        assert.equal(await page.getByRole("article").count(),0);
        await page.getByRole("link",{name:"Browse English teachers"}).click();
        await page.getByText("9 verified English teachers").waitFor();
      }finally{await close(page);}
    }
    return;
  }
  if(mode==="empty-directory"){
    for(const width of [1280,390]){
      const page=await open(width);
      try {
        await page.goto(origin+"/language-learning/teachers");
        const unavailable=page.getByRole("status").filter({hasText:"No English teachers are available yet."});
        await unavailable.waitFor();
        await page.getByLabel("Teacher search").fill("example");
        const completed=page.waitForResponse(r=>r.url().includes("teachers/?page=1")&&r.status()===200);
        await page.getByRole("button",{name:"Search teachers",exact:true}).click();
        await completed;
        await unavailable.waitFor();
        assert.equal(await page.getByRole("region",{name:"No matching teachers"}).count(),0);
        assert.equal(await page.locator("section").filter({has:unavailable}).getByRole("alert").count(),0);
      }finally{await close(page);}
    }
    return;
  }
  for(const width of [1280,390]){
    const page=await open(width);
    try {
      await page.goto(origin+"/language-learning/teachers");
      await page.getByRole("link",{name:"Pilot Teacher",exact:true}).waitFor();
      const card=page.getByRole("article",{name:"Pilot Teacher",exact:true});
      const currency=page.getByRole("combobox",{name:"Currency (Optional)",exact:true});
      assert.deepEqual(await currency.locator("option").allTextContents(),["Any","GNF","USD"]);
      await currency.selectOption("GNF");
      await page.getByRole("button",{name:"Search teachers"}).click();
      await page.getByText("No published teachers match this search.").waitFor();
      await page.getByRole("button",{name:"Clear filters"}).first().click();
      await card.waitFor();
      for (const value of ["Verified English teacher","Business English","B1","UTC","Fixture","25 minutes","USD"]) {
        await card.getByText(value,{exact:true}).waitFor();
      }
      const profile=card.getByRole("link",{name:"View profile for Pilot Teacher"});
      assert.equal(await profile.getAttribute("href"),await card.getByRole("link",{name:"Pilot Teacher",exact:true}).getAttribute("href"));
      assert.ok(await card.evaluate(el=>el.scrollWidth<=el.clientWidth+1));
      const terms=await card.getByText("Trial lesson",{exact:true}).boundingBox();
      const bio=await card.getByText("Fixture",{exact:true}).boundingBox();
      assert.ok(width<640?terms.y>=bio.y+bio.height:terms.x>=bio.x+bio.width);
      if(process.env.TCAREER_TEST_SCREENSHOTS) await page.screenshot({path:join(process.env.TCAREER_TEST_SCREENSHOTS,"english-directory-"+width+".png")});
      await page.getByLabel("Teacher search").fill("No matching name");
      await page.getByRole("button",{name:"Search teachers"}).focus();
      await page.keyboard.press("Enter");
      await page.getByText("No published teachers match this search.").waitFor();
      await page.getByRole("region",{name:"No matching teachers"}).getByRole("button",{name:"Clear filters"}).click();
      await profile.focus();
      await page.keyboard.press("Enter");
      await page.getByRole("heading",{name:"Qualifications",exact:true}).waitFor();
      const detail=page.getByRole("article",{name:"Pilot Teacher",exact:true});
      await detail.getByText("PT",{exact:true}).waitFor();
      await detail.getByText("Teaching diploma",{exact:true}).waitFor();
      await detail.getByText("4 years of teaching experience",{exact:true}).waitFor();
      const trial=detail.getByRole("complementary",{name:"Trial lesson"});
      await trial.getByText("$10.00 USD",{exact:true}).waitFor();
      await trial.getByText("25 minutes",{exact:true}).waitFor();
      assert.equal(await detail.locator("video,iframe,img").count(),0);
      const paid=trial.getByRole("button",{name:"Book trial lesson",exact:true});
      await paid.waitFor();
      assert.ok(await paid.isDisabled());
      await trial.getByText("Paid trial booking is not available yet.",{exact:true}).waitFor();
      const bookingRequests=[];
      const trackBooking=r=>{if(r.method()==="POST"&&new URL(r.url()).pathname.includes("/trial-bookings/"))bookingRequests.push(r.method());};
      page.on("request",trackBooking);
      try {
        await paid.evaluate(el=>el.click());
        await trial.getByRole("link",{name:"Check availability"}).click();
        await page.waitForURL(url=>url.hash==="#schedule");
        assert.deepEqual(bookingRequests,[]);
      } finally {page.off("request",trackBooking);}
      await detail.getByRole("link",{name:"Teaching focus",exact:true}).focus();
      await page.keyboard.press("Enter");
      await page.waitForURL(url=>url.hash==="#specializations");
      await page.getByRole("link",{name:"Back to teachers"}).focus();
      await page.keyboard.press("Enter");
      await page.getByRole("link",{name:"Pilot Teacher",exact:true}).waitFor();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      await login(page,"/language-learning/placement",process.env.TCAREER_TEST_EMAIL,process.env.TCAREER_TEST_PASSWORD);
      await page.getByRole("button",{name:"Start assessment"}).click();
      for(const skill of ["grammar","vocabulary","reading"]) await page.locator('input[name="'+skill+'"]').first().check();
      await page.getByRole("button",{name:"Submit answers"}).click();
      await page.getByRole("heading",{name:"Provisional level: A2"}).waitFor();
      assert.equal(await page.getByText("Not assessed",{exact:true}).count(),4);
      await page.getByRole("link",{name:"View my history"}).click();
      await page.getByRole("link",{name:"Provisional level: A2"}).first().click();
      await page.getByRole("heading",{name:"Provisional level: A2"}).waitFor();
      await page.reload();
      await page.getByRole("heading",{name:"Provisional level: A2"}).waitFor();
      if(process.env.TCAREER_TEST_SCREENSHOTS) await page.screenshot({path:join(process.env.TCAREER_TEST_SCREENSHOTS,"english-result-"+width+".png")});
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    } finally {await close(page);}
    const editor=await open(width);
    try {
      const destination="/instructor/language-teaching",loginUrl=origin+"/login?next="+encodeURIComponent(destination)+"&utm_source=chatgpt.com";
      const refreshPath="/api/v1/auth/token/refresh/";
      const boot=editor.waitForResponse(r=>new URL(r.url()).pathname===refreshPath);
      await editor.goto(loginUrl);
      await boot;
      let refreshes=0,documents=0;
      editor.on("request",r=>{
        if(new URL(r.url()).pathname===refreshPath)refreshes++;
        if(r.resourceType()==="document")documents++;
      });
      const address=editor.getByLabel("Email address",{exact:true}),passwordBox=editor.getByLabel("Password",{exact:true});
      const signIn=editor.getByRole("button",{name:"Sign in",exact:true});
      await address.fill(process.env.TCAREER_TEST_INSTRUCTOR);
      await passwordBox.fill("invalid-workspace-test");
      const rejected=editor.waitForResponse(r=>new URL(r.url()).pathname==="/api/v1/auth/login/");
      await signIn.click();
      assert.equal((await rejected).status(),401);
      const alert=editor.getByRole("alert").filter({hasText:"Check your email and password"});
      await alert.waitFor();
      // The reported defect discarded the form immediately after the 401.
      await editor.waitForTimeout(1500);
      assert.ok(await alert.isVisible());
      assert.equal(editor.url(),loginUrl);
      assert.equal(await address.inputValue(),process.env.TCAREER_TEST_INSTRUCTOR);
      assert.deepEqual([refreshes,documents],[0,0]);
      await passwordBox.fill(process.env.TCAREER_TEST_PASSWORD);
      assert.equal(await alert.count(),0);
      await signIn.click();
      await editor.waitForURL(url=>url.pathname===destination);
      await editor.getByLabel("Public teaching name").fill("Draft teacher");
      const currency=editor.getByLabel("Currency",{exact:true}),price=editor.getByLabel("Trial price",{exact:true});
      const code=width===1280?"GNF":"USD",amount=width===1280?"150000":"12.34";
      if(width===1280){
        await editor.getByText("Saved trial price: 19.750 EUR.",{exact:false}).waitFor();
        assert.equal(await currency.inputValue(),"");
        assert.ok(await price.isDisabled());
      }
      await currency.selectOption(code);
      assert.deepEqual(await currency.locator("option").allTextContents(),["GNF","USD"]);
      assert.equal(await price.inputValue(),"");
      await price.fill(width===1280?"0.5":"0.001");
      assert.ok(await price.evaluate(el=>el.validity.stepMismatch));
      await price.fill(amount);
      await editor.getByLabel("Biography",{exact:true}).fill("English conversation lessons.");
      await editor.getByLabel("Qualifications",{exact:true}).fill("Teaching diploma");
      await editor.getByLabel("B1",{exact:true}).check();
      await editor.getByLabel("Business English",{exact:true}).check();
      const prep=editor.getByRole("checkbox",{name:"Exam Preparation",exact:true});
      const exams=editor.getByRole("group",{name:"Which English exams do you prepare students for? (Optional)",exact:true});
      const ielts=exams.getByLabel("IELTS",{exact:true}),toefl=exams.getByLabel("TOEFL",{exact:true});
      const general=exams.getByRole("checkbox",{name:"General Exam Preparation",exact:true});
      const hint=exams.getByText("Choose the preparation you teach.",{exact:false});
      assert.equal(await exams.isVisible(),false);
      await prep.focus();
      await prep.evaluate(el=>el.closest("label").scrollIntoView({block:"end",behavior:"instant"}));
      await prep.press("Space");
      await exams.waitFor();
      await editor.waitForFunction(()=>["General Exam Preparation","IELTS","TOEFL"].every(name=>{
        const label=[...document.querySelectorAll("label")].find(el=>el.textContent.trim()===name);
        const box=label?.getBoundingClientRect();
        return box&&box.top>=0&&box.bottom<=innerHeight;
      }));
      assert.ok(await prep.evaluate(el=>el===document.activeElement));
      assert.deepEqual([await general.isChecked(),await ielts.isChecked(),await toefl.isChecked()],[false,false,false]);
      assert.ok(await hint.isVisible());
      await general.focus();
      await general.press("Space");
      assert.equal(await hint.isVisible(),false);
      assert.ok(await general.evaluate(el=>el===document.activeElement));
      await general.press("Space");
      await hint.waitFor();
      async function saveAndReload(feedback){
        await editor.getByRole("button",{name:"Save offer"}).click();
        await editor.getByRole("status").filter({hasText:feedback}).waitFor();
        await editor.reload();
        await prep.waitFor();
        assert.equal(await currency.inputValue(),code);
        assert.equal(Number(await price.inputValue()),Number(amount));
        assert.equal(await editor.getByLabel("Public teaching name").inputValue(),"Draft teacher");
        assert.ok(await editor.getByLabel("Business English",{exact:true}).isChecked());
      }
      for(const [g,i,t,label] of [[true,false,false,"General Exam Preparation"],[false,true,false,"IELTS"],
        [false,false,true,"TOEFL"],[false,true,true,"IELTS, TOEFL"],[true,true,true,"General Exam Preparation, IELTS, TOEFL"]]){
        await general.setChecked(g);
        await ielts.setChecked(i);
        await toefl.setChecked(t);
        await saveAndReload("Saved privately. Exam selections: "+label+".");
        assert.deepEqual([await general.isChecked(),await ielts.isChecked(),await toefl.isChecked()],[g,i,t]);
        assert.equal(await hint.isVisible(),false);
      }
      await prep.uncheck();
      assert.equal(await exams.isVisible(),false);
      await saveAndReload("Exam selections removed.");
      assert.equal(await prep.isChecked(),false);
      assert.equal(await exams.isVisible(),false);
      await prep.check();
      assert.deepEqual([await general.isChecked(),await ielts.isChecked(),await toefl.isChecked()],[false,false,false]);
      assert.ok(await hint.isVisible());
      assert.equal(await editor.getByRole("button",{name:"Publish approved offer"}).count(),0);
    } finally {await close(editor);}
  }
  for(const width of [1280,390]){
    const page=await open(width);
    try{
      await login(page,"/instructor/language-teaching",process.env.TCAREER_TEST_PUBLISHED_TEACHER,process.env.TCAREER_TEST_PASSWORD);
      const status=page.getByRole("region",{name:"Your application"});
      await status.getByText("Your teaching profile is visible to learners.",{exact:true}).waitFor();
      await status.getByText("Saving changes will hide your teaching profile from learners until our team approves the changes.",{exact:true}).waitFor();
      assert.equal(await status.getByText("Published",{exact:true}).count(),0);
      const submit=page.getByRole("button",{name:"Submit application",exact:true});
      assert.ok(await submit.isDisabled());
      let writes=0;page.on("request",r=>{if(r.method()==="PUT"&&r.url().includes("/teaching-offer/"))writes++;});
      await page.getByLabel("Biography",{exact:true}).fill("Revised English introduction.");
      await submit.click();
      const modal=page.getByRole("dialog");
      assert.ok(await modal.getByRole("button",{name:"Keep editing"}).evaluate(el=>el===document.activeElement));
      await modal.getByRole("button",{name:"Keep editing"}).press("Enter");
      assert.equal(await modal.count(),0);
      assert.equal(writes,0);
      await status.getByText("Your teaching profile is visible to learners.",{exact:true}).waitFor();
      if(width===390){
        await submit.click();
        await modal.getByRole("button",{name:"Hide and submit for review"}).click();
        await status.getByText("Your application has been received. Our team will review it.",{exact:true}).waitFor();
        assert.equal(writes,1);
        await page.getByRole("button",{name:"Reload review status"}).click();
        await page.getByText("Latest review status loaded.").waitFor();
        await status.getByText("Your application has been received. Our team will review it.",{exact:true}).waitFor();
        assert.doesNotMatch(await status.innerText(),/revision|version|reviewer id/i);
      }
    }finally{await close(page);}
  }
  for(const width of [1280,390]){
    const page=await open(width);
    try {
      await login(page,"/settings/notifications",process.env.TCAREER_TEST_PUBLISHED_TEACHER,process.env.TCAREER_TEST_PASSWORD);
      const receipt=page.getByText("T-Career received your English teaching application",{exact:true});
      await receipt.waitFor();
      assert.equal(await receipt.count(),1);
      await page.getByText("sent",{exact:true}).first().waitFor();
      const toggle=page.locator("summary").filter({hasText:"Read message"});
      const body=page.getByText(/We have received your English teaching application\./);
      assert.equal(await body.isVisible(),false);
      await toggle.focus();
      await toggle.press("Enter");
      await body.waitFor();
      assert.match(await body.innerText(),/Thank you,\s+The T-Career Team/);
      const expanded=page.locator("details[open]");
      assert.doesNotMatch(await expanded.innerText(),/https?:\/\//i);
      assert.equal(await expanded.getByRole("link").count(),1);
      assert.equal(await expanded.getByRole("link",{name:"Open Teacher Workspace"}).getAttribute("href"),"/instructor/language-teaching");
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      await toggle.press("Space");
      assert.equal(await body.isVisible(),false);
      await toggle.click();
      await page.getByRole("link",{name:"Open Teacher Workspace"}).click();
      await page.getByRole("region",{name:"Your application"}).waitFor();
      assert.doesNotMatch(await page.locator("main").first().innerText(),/Retries:|SMTPException/);
    } finally {await close(page);}
  }
  const reviewRoute="/platform/english-reviews";
  const author=await open(1280);
  try {
    await login(author,reviewRoute,process.env.TCAREER_TEST_AUTHOR,process.env.TCAREER_TEST_PASSWORD);
    await author.getByRole("button",{name:"Assessments",exact:true}).click();
    await author.getByRole("button",{name:"New assessment draft"}).click();
    await author.getByLabel("Version identifier").fill("ui-test-only");
    for(let n=0;n<3;n++){
      await author.getByLabel("Prompt and reading material").nth(n).fill("Development fixture "+n);
      await author.getByLabel("Choice 1",{exact:true}).nth(n).fill("Option A");
      await author.getByLabel("Choice 2",{exact:true}).nth(n).fill("Option B");
    }
    await author.getByRole("button",{name:"Save unpublished draft"}).click();
    await author.getByRole("button",{name:"ui-test-only"}).waitFor();
  } finally {await close(author);}
  const reviewer=await open(390);
  try {
    await login(reviewer,reviewRoute,process.env.TCAREER_TEST_REVIEWER,process.env.TCAREER_TEST_PASSWORD);
    await reviewer.getByRole("button",{name:"Assessments",exact:true}).click();
    await reviewer.getByRole("button",{name:"ui-test-only"}).click();
    await reviewer.getByLabel(/I independently reviewed/).check();
    await reviewer.getByRole("button",{name:"Approve and activate"}).click();
    await reviewer.getByRole("listitem").filter({has:reviewer.getByRole("button",{name:"ui-test-only"})}).filter({hasText:"Active"}).waitFor();
  } finally {await close(reviewer);}
}
