import assert from "node:assert/strict";
import {mkdir} from "node:fs/promises";
import {join} from "node:path";

export async function verifyAttendance(t,l,width,extended=false){
  const folder=join(process.env.TCAREER_EVIDENCE_DIR||"D:/T-Career-Development/evidence","classroom-7e2");
  await mkdir(folder,{recursive:true});
  async function open(p){
    await p.goto(p.url().replace(/\/(classroom|materials)$/,""));
    const receipt=p.waitForResponse(r=>r.ok()&&new URL(r.url()).pathname.endsWith("/attendance/"));
    await p.getByText("Attendance and participation",{exact:true}).click();
    await p.getByRole("heading",{name:"Lesson participation"}).waitFor();
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    return (await(await receipt).json()).data;
  }
  const teacher=await open(t),learner=await open(l);
  assert.equal(teacher.minutes,30);assert.equal(teacher.extra_minutes,extended?15:0);
  assert.ok(teacher.local_qa&&teacher.teacher.connected_seconds>0&&teacher.learner.connected_seconds>0);
  assert.ok(teacher.together_seconds>0&&teacher.together_seconds<=Math.min(teacher.teacher.connected_seconds,teacher.learner.connected_seconds));
  assert.equal(learner.learner.connected_seconds,teacher.learner.connected_seconds);
  assert.ok(!("teacher" in learner)&&!("explanation" in learner));
  assert.ok(teacher.learner.reconnections>0);
  assert.equal(learner.participation.completed,extended?1:5);assert.equal(learner.outcome,null);
  assert.equal(await l.getByRole("button",{name:"Review attendance"}).count(),0);
  await t.getByRole("button",{name:"Review attendance"}).click();await t.getByLabel("Attendance outcome").selectOption("attended");
  await t.getByLabel(/^Private explanation/).fill("Private fixture confirmation.");
  const consent=t.getByRole("checkbox",{name:/I confirm the change/});
  if(await consent.count())await consent.check();
  await t.getByRole("button",{name:"Confirm attendance"}).click();await t.getByText("Attendance confirmed.",{exact:true}).waitFor();
  await l.goto("about:blank");await l.goto(t.url().replace("/instructor/language-teaching/","/language-learning/"));
  await l.getByText("Attendance and participation",{exact:true}).click();
  await l.getByText(/^Attended ·/).waitFor();
  assert.equal(await l.getByText("Private fixture confirmation.",{exact:true}).count(),0);
  if(width===1280){
    await t.getByRole("heading",{name:"Lesson attendance"}).scrollIntoViewIfNeeded();await t.screenshot({path:join(folder,"teacher-attendance.png")});
    await l.getByRole("heading",{name:"Lesson participation"}).scrollIntoViewIfNeeded();await l.screenshot({path:join(folder,"learner-participation.png")});
  }
  console.log(width,"verified media intervals, shared duration, participant-only evidence, submitted practice and post-lesson confirmation");
}
