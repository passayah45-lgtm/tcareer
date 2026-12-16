// Expectations apply to the disposable role_journey_check fixtures, not application users.
// Keep independent of the directory response so server and client cannot agree on a bad grant.
import assert from "node:assert/strict";

const oversight=["LMS Review","Organization","Academic review","Platform administration","AI evaluation"];
const teaching=["Course instructor","Language teaching","AI evaluation"];
const groups=[
  ["learner","/dashboard",["Learning"]],
  ["instructor","/instructor/dashboard",teaching],
  ["teacher","/instructor/language-teaching/dashboard",teaching],
  ["dual_learner","/instructor/dashboard",["Learning",...teaching]],
  ["dual_review","/instructor/dashboard",["LMS Review",...teaching]],
  ["lead reviewer lms_platform_academic_reviewer lms_organization_academic_reviewer lms_course_reviewer lms_subject_reviewer lms_lead_reviewer","/reviewer/dashboard",["LMS Review"]],
  ["author editor","/language-learning/academic",["Academic publishing"]],
  ["publisher","/language-learning/academic",["Academic publishing","Professional categories"]],
  ["staff_admin director","/platform/staff",["Staff and access"]],
  ["recruiter member_recruiter tenant_recruiter","/recruiter/dashboard",["Recruiting"]],
  ["organization member_admin university tenant_company_admin tenant_university_admin tenant_platform_admin tenant_super_admin","/organization/dashboard",["Recruiting","Organization"]],
  ["tenant_report_viewer tenant_export_manager","/organization/dashboard",["Organization"]],
  ["admin platform titled_super","/platform/dashboard",oversight],
  // This fixture has framework superuser status but no English review moderation grant.
  ["root","/platform/dashboard",[...oversight,"Academic publishing","Professional categories","Staff and access"]],
  ["mentor identity finance moderator support_control tenant_student tenant_instructor tenant_mentor tenant_content_moderator tenant_finance_admin tenant_department_manager tenant_cohort_manager tenant_team_manager","/settings/notifications",[]],
];
const expectations=new Map(groups.flatMap(([labels,path,menu])=>labels.split(" ").map(label=>[label,{path,menu}])));
export function verifyWorkspaceEvidence(observed,primary){
  const labels=[...expectations.keys()].filter(label=>/^(tenant_|lms_)/.test(label)!==primary);
  assert.deepEqual(Object.keys(observed).sort(),labels.sort());
  for(const label of labels){
    const {path,menu}=expectations.get(label);
    const row=observed[label];
    assert.equal(row.failedAt,undefined,label);
    assert.equal(row.landing,path,label);
    assert.deepEqual([...row.menu].sort(),[...menu].sort(),label);
    assert.equal(row.reviewDashboard,menu.includes("LMS Review")?200:403,label);
    assert.equal(row.instructorPath,menu.includes("Course instructor")?"/instructor/dashboard":path,label);
    assert.equal(row.refreshCookie,false,label);
    if(label==="publisher")assert.equal(row.unrelatedLinkRejected,true);
  }
}
