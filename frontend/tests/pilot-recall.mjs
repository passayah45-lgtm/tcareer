import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {previewOrigin} from "./local-origin.mjs";

const origin=previewOrigin("http://localhost:3491");
const b=await chromium.launch({channel:"chrome"});
try {
 const p=await b.newPage({viewport:{width:390,height:844}});
 const pair=process.env.BATCH6_CLOCK_PAIR||"qa-suitepilotproof";
 assert.match(pair,/^qa-suite(?:pilotproof|[0-9a-f]{8}clock)$/);
 const account=JSON.parse(await readFile(join(process.env.LOCALAPPDATA,"TCareer-Classroom-Private","student-"+pair+".json"),"utf8"));
 assert.equal(account.email,"student-"+pair+"@classroom.example.test");
 await p.goto(origin+"/login?next=/language-learning/plan");
 await p.getByLabel("Email address",{exact:true}).fill(account.email);
 await p.locator("[name=password]").fill(account.password);
 const btn=name=>p.getByRole("button",{name,exact:true});
 await btn("Sign in").click();
 const nav=p.getByRole("navigation",{name:"Weekly learning records"});
 const summary=nav.getByRole("link",{name:/Vocabulary reviews/});
 const count=async()=>Number((await summary.locator("strong").innerText()).split("/")[0].trim());
 const before=await count(), term="pilot recall "+Date.now();
 await p.getByText("Add a personal word",{exact:true}).click();
 await p.getByLabel("Word or expression",{exact:true}).fill(term);
 await p.getByLabel("Meaning",{exact:true}).fill("Check that a detail is correct.");
 await btn("Add word").click();await p.getByText("Word added.",{exact:true}).waitFor();
 await btn("Reveal meaning").click();assert.equal(await count(),before);
 await btn("Good").click();await p.getByText("Recall recorded.",{exact:true}).waitFor();
 await p.reload();assert.equal(await count(),before+1);
 await summary.focus();await p.keyboard.press("Enter");
 await p.getByRole("heading",{name:term,exact:true}).waitFor();
 await p.getByText(/Self-reported recall: Good.*Next review/).first().waitFor();
 await p.getByRole("link",{name:"Study days"}).click();
 await p.getByRole("link",{name:"Vocabulary reviews",exact:true}).last().click();
 await p.getByRole("heading",{name:term,exact:true}).waitFor();
 console.log("Passed: revealing did not count, rating added exactly one, persistent weekly and day-filtered records matched.");
} finally {await b.close()}
