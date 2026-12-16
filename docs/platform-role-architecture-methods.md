# Historical protected-method gaps: 11 December 2026

**L10 checkout lifecycle delta:** owner-only `POST /api/v1/local-packages/subscriptions/{id}/abandon/` can record abandonment only before a confirmation decision. No credit mutation or production route. The operator overlap review is local CLI only. See `package_demo/test_checkout_lifecycle.py` and the default API isolation contract.

**Local L10 Phase C delta, outside production counts:** `GET` and `POST /api/v1/local-packages/subscriptions/`; `POST /api/v1/local-packages/subscriptions/{id}/preference/`. See the [per-operation authorization and test ledger](language-post-trial-phase-c-acceptance.md#permission-and-traceability-ledger). Ordinary URL configuration must not resolve any of them. The trusted cycle decision has no network route.

[Batch 12 certification delta](language-batch12-certification-acceptance.md#authorization-ledger):
8 protected method/template pairs in the certificates namespace. Earlier numeric cohorts remain unchanged.

The [Batch 10 inventory delta](language-batch10-multilingual-acceptance.md#authorization-trace)
covers the new learning namespace separately. Do not renumber historical observations.

Companion to [the consolidation](platform-role-architecture-final-stabilization.md) and [S1-S8](platform-role-integrity-matrix.md). Scope: exactly the 145 gated method/template pairs without a test-client observation in 04d99d41b16d4baea04c08a0cbc15303. Includes two unsupported verb/path combinations, not two new features. Relative handlers under backend/apps unless otherwise noted. Gate descriptions summarize controller and service checks, not new grants. Every row also requires authenticated admission; the neutral internal classification only gets listed personal exceptions or expressly supported reviewer actions with a current grant. Global exceptions and linked organization audiences are existing behavior, not policy approval.

**Risk tiers:** C = critical control plane or enforcement, H = high privacy, mutation or ownership impact, M = medium personal/limited scope. 22 C, 104 H, 19 M. Severity describes consequences, not a reported compromise. No previously unobserved payments method; financial exceptions still open.

**Evidence:** [opt-in contracts](audit/role_method_check.py), platform, common and role tests. The admission test resolved 145 real Django routes in the synthetic client. It checked anonymous denial on all 145, denial for an unappointed internal bearer on 142 and own-account 200 on privacy, notification read-all and resubscribe. No outside requests. Regex routes use representative targets/days, not every branch. The last response column **excludes** that test entirely. 53 with other observations, 47 with other success responses, 43 with both 2xx and 401/403/404, 92 admission only. Status sets include validation and errors: a 404 alone cannot establish matched denial, a 200 alone cannot establish confidentiality. Nested regex anchors are normalized only for unique existing resolver aliases. No direct browser or historical test credit mixed into these status sets.

| ID | Method and template | Risk | Principal and resource boundary | Other client statuses | Handler |
|---|---|---|---|---|---|
| 1 | GET `/api/v1/ai/` | H | Own usage, goals, history, feedback, jobs or learning records; no other principal | Admission only | `ai_platform/views.py:217` |
| 2 | POST `/api/v1/ai/career-advice/` | H | Actor-bound feature, supplied organization visible, provider gates and budgets | Admission only | `ai_platform/views.py:327` |
| 3 | GET `/api/v1/ai/career/goals/` | H | Own usage, goals, history, feedback, jobs or learning records; no other principal | Admission only | `ai_platform/views.py:334` |
| 4 | GET `/api/v1/ai/career/recruiter-summary/<uuid:candidate_id>/` | H | Candidate visibility decision or platform override; career summary | Admission only | `ai_platform/views.py:429` |
| 5 | GET `/api/v1/ai/conversations/` | H | Own usage, goals, history, feedback, jobs or learning records; no other principal | Admission only | `ai_platform/views.py:846` |
| 6 | GET `/api/v1/ai/costs/` | C | Platform AI administration only; cost, evaluation, safety or release controls | 200, 403 | `ai_platform/views.py:1360` |
| 7 | POST `/api/v1/ai/costs/` | C | Platform AI administration only; cost, evaluation, safety or release controls | Admission only | `ai_platform/views.py:1360` |
| 8 | GET `/api/v1/ai/evaluations/` | C | Platform AI administration only; cost, evaluation, safety or release controls | 200, 403 | `ai_platform/views.py:1140` |
| 9 | POST `/api/v1/ai/evaluations/` | C | Platform AI administration only; cost, evaluation, safety or release controls | Admission only | `ai_platform/views.py:1140` |
| 10 | POST `/api/v1/ai/evaluations/run/` | C | Platform AI administration only; cost, evaluation, safety or release controls | Admission only | `ai_platform/views.py:1342` |
| 11 | GET `/api/v1/ai/feature-flags/` | C | Platform AI administration only; cost, evaluation, safety or release controls | 200, 403 | `ai_platform/views.py:1128` |
| 12 | POST `/api/v1/ai/feature-flags/` | C | Platform AI administration only; cost, evaluation, safety or release controls | Admission only | `ai_platform/views.py:1128` |
| 13 | GET `/api/v1/ai/feedback/` | H | Own usage, goals, history, feedback, jobs or learning records; no other principal | Admission only | `ai_platform/views.py:1405` |
| 14 | GET `/api/v1/ai/history/` | H | Own usage, goals, history, feedback, jobs or learning records; no other principal | Admission only | `ai_platform/views.py:839` |
| 15 | GET `/api/v1/ai/history/<uuid:lesson_id>/` | H | Conversation belongs to caller and lesson; history is not a lesson entitlement | Admission only | `ai_tutor/views.py:150` |
| 16 | DELETE `/api/v1/ai/history/<uuid:lesson_id>/clear/` | H | Conversation belongs to caller and lesson; history is not a lesson entitlement | Admission only | `ai_tutor/views.py:173` |
| 17 | POST `/api/v1/ai/interview/sessions/<uuid:session_id>/cancel/` | H | Session owner, platform or linked organization viewer; write audience pending policy | Admission only | `ai_platform/views.py:798` |
| 18 | POST `/api/v1/ai/interview/sessions/<uuid:session_id>/evaluate-answer/` | H | Session owner, platform or linked organization viewer; write audience pending policy | 400, 403 | `ai_platform/views.py:768` |
| 19 | POST `/api/v1/ai/interview/sessions/<uuid:session_id>/pause/` | H | Session owner, platform or linked organization viewer; write audience pending policy | Admission only | `ai_platform/views.py:784` |
| 20 | POST `/api/v1/ai/interview/sessions/<uuid:session_id>/resume/` | H | Session owner, platform or linked organization viewer; write audience pending policy | Admission only | `ai_platform/views.py:791` |
| 21 | POST `/api/v1/ai/job-matching/` | H | Actor-bound feature, supplied organization visible, provider gates and budgets | Admission only | `ai_platform/views.py:721` |
| 22 | GET `/api/v1/ai/jobs/` | H | Own usage, goals, history, feedback, jobs or learning records; no other principal | Admission only | `ai_platform/views.py:853` |
| 23 | POST `/api/v1/ai/jobs/` | H | Queue for caller; validate supplied organization; deferred authority needs review | Admission only | `ai_platform/views.py:853` |
| 24 | GET `/api/v1/ai/knowledge/retrieval-evaluations/` | C | Platform AI administration only; cost, evaluation, safety or release controls | 200, 403 | `ai_platform/views.py:1104` |
| 25 | POST `/api/v1/ai/knowledge/retrieval-evaluations/` | C | Platform AI administration only; cost, evaluation, safety or release controls | Admission only | `ai_platform/views.py:1104` |
| 26 | POST `/api/v1/ai/knowledge/retrieval-evaluations/run/` | C | Platform AI administration only; cost, evaluation, safety or release controls | Admission only | `ai_platform/views.py:1117` |
| 27 | POST `/api/v1/ai/knowledge/retrieval/` | H | Visible organization plus current document retrieval scope | Admission only | `ai_platform/views.py:998` |
| 28 | GET `/api/v1/ai/knowledge/vector-health/` | C | Platform AI administration only; cost, evaluation, safety or release controls | Admission only | `ai_platform/views.py:1096` |
| 29 | POST `/api/v1/ai/learning-recommendations/` | H | Actor-bound feature, supplied organization visible, provider gates and budgets | Admission only | `ai_platform/views.py:552` |
| 30 | GET `/api/v1/ai/learning/records/` | H | Own usage, goals, history, feedback, jobs or learning records; no other principal | Admission only | `ai_platform/views.py:699` |
| 31 | POST `/api/v1/ai/portfolio-review/` | H | Actor-bound feature, supplied organization visible, provider gates and budgets | Admission only | `ai_platform/views.py:320` |
| 32 | POST `/api/v1/ai/red-team/suites/` | C | Platform AI administration only; cost, evaluation, safety or release controls | Admission only | `ai_platform/views.py:1239` |
| 33 | GET `/api/v1/ai/release-gates/` | C | Platform AI administration only; cost, evaluation, safety or release controls | 200, 403 | `ai_platform/views.py:1289` |
| 34 | GET `/api/v1/ai/release-gates/history/` | C | Platform AI administration only; cost, evaluation, safety or release controls | 200, 403 | `ai_platform/views.py:1327` |
| 35 | POST `/api/v1/ai/requests/<uuid:request_id>/cancel/` | H | Request owned by caller; absent and foreign indistinguishable | 200, 404 | `ai_platform/views.py:285` |
| 36 | POST `/api/v1/ai/resume-review/` | H | Actor-bound feature, supplied organization visible, provider gates and budgets | Admission only | `ai_platform/views.py:313` |
| 37 | GET `/api/v1/ai/settings/` | M | Filtered provider availability; privileged settings only for platform admin | Admission only | `ai_platform/views.py:871` |
| 38 | DELETE `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/` | H | Exact course instructor; existing question must belong to that course | Admission only | `assessments/views.py:155` |
| 39 | PATCH `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/` | H | Exact course instructor; existing question must belong to that course | Admission only | `assessments/views.py:155` |
| 40 | POST `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/approve/` | H | Eligible independent reviewer for current target, assignment and scope; no implied grant | Admission only | `assessments/views.py:185` |
| 41 | POST `/api/v1/assessments/<uuid:course_id>/questions/create/` | H | Exact course instructor; existing question must belong to that course | Admission only | `assessments/views.py:130` |
| 42 | POST `/api/v1/assessments/<uuid:course_id>/rate/` | M | Own completed enrollment; one rating or review under respective rules | Admission only | `assessments/views.py:232` |
| 43 | GET `/api/v1/auth/privacy/` | M | Own privacy or own unverified email only | Admission only | `users/views.py:576` |
| 44 | POST `/api/v1/auth/resend-verification/` | M | Own privacy or own unverified email only | Admission only | `users/views.py:639` |
| 45 | GET `/api/v1/careers/portfolio/me/projects/` | H | Own portfolio or resume; nested project and media must share owner | Admission only | `careers/views.py:150` |
| 46 | GET `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/` | H | Own portfolio or resume; nested project and media must share owner | Admission only | `careers/views.py:172` |
| 47 | DELETE `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/<uuid:media_id>/` | H | Own portfolio or resume; nested project and media must share owner | Admission only | `careers/views.py:222` |
| 48 | PATCH `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/<uuid:media_id>/` | H | Own portfolio or resume; nested project and media must share owner | Admission only | `careers/views.py:222` |
| 49 | GET `/api/v1/careers/portfolio/me/skills/` | H | Own portfolio or resume; nested project and media must share owner | Admission only | `careers/views.py:97` |
| 50 | POST `/api/v1/careers/portfolio/me/skills/sync/` | H | Own portfolio or resume; nested project and media must share owner | Admission only | `careers/views.py:131` |
| 51 | POST `/api/v1/careers/resume/me/generate-pdf/` | H | Own portfolio or resume; nested project and media must share owner | Admission only | `careers/views.py:338` |
| 52 | GET `/api/v1/careers/resumes/<uuid:resume_id>/` | H | Resume ID scoped to caller, including state transitions and copies | 200, 404 | `careers/views.py:399` |
| 53 | POST `/api/v1/careers/resumes/<uuid:resume_id>/archive/` | H | Resume ID scoped to caller, including state transitions and copies | 404 | `careers/views.py:442` |
| 54 | POST `/api/v1/careers/resumes/<uuid:resume_id>/default/` | H | Resume ID scoped to caller, including state transitions and copies | 404 | `careers/views.py:432` |
| 55 | POST `/api/v1/careers/resumes/<uuid:resume_id>/duplicate/` | H | Resume ID scoped to caller, including state transitions and copies | 404 | `careers/views.py:413` |
| 56 | POST `/api/v1/community/courses/<uuid:course_id>/reviews/create/` | M | Own completed enrollment; one rating or review under respective rules | Admission only | `community/views.py:121` |
| 57 | POST `/api/v1/community/lessons/<uuid:lesson_id>/discussions/create/` | H | Accessible lesson and posting right via enrollment or teaching | Admission only | `community/views.py:201` |
| 58 | DELETE `/api/v1/community/threads/<uuid:thread_id>/delete/` | H | Thread author; retain history | Admission only | `community/views.py:283` |
| 59 | DELETE `/api/v1/courses/<uuid:course_id>/delete/` | H | Exact course instructor; publication readiness for publish | Admission only | `courses/views.py:204` |
| 60 | POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/confirm-upload/` | H | Course author or platform under publish permission; parent-bound lesson/version | Admission only | `courses/views.py:799` |
| 61 | POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/review/` | H | Eligible independent reviewer for current target, assignment and scope; no implied grant | Admission only | `courses/views.py:727` |
| 62 | PATCH `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/update/` | H | Course author or platform under publish permission; parent-bound lesson/version | 200, 403 | `courses/views.py:652` |
| 63 | POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/upload-url/` | H | Course author or platform under publish permission; parent-bound lesson/version | Admission only | `courses/views.py:782` |
| 64 | GET `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/` | H | Course author or platform under publish permission; parent-bound lesson/version | 200, 403 | `courses/views.py:665` |
| 65 | POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/` | H | Course author or platform under publish permission; parent-bound lesson/version | 201, 403 | `courses/views.py:665` |
| 66 | POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/<uuid:version_id>/rollback/` | H | Course author or platform under publish permission; parent-bound lesson/version | 200, 403, 404 | `courses/views.py:691` |
| 67 | POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/compare/` | H | Course author or platform under publish permission; parent-bound lesson/version | Admission only | `courses/views.py:705` |
| 68 | POST `/api/v1/courses/<uuid:course_id>/lessons/create/` | H | Course author or platform under publish permission; parent-bound lesson/version | Admission only | `courses/views.py:637` |
| 69 | GET `/api/v1/courses/<uuid:course_id>/progress/` | M | Current user's enrollment and progress only | Admission only | `courses/views.py:882` |
| 70 | POST `/api/v1/courses/<uuid:course_id>/project/` | H | Project authoring through CourseProjectService for target course | Admission only | `courses/views.py:456` |
| 71 | POST `/api/v1/courses/<uuid:course_id>/project/structured-review/` | H | Eligible independent reviewer for current target, assignment and scope; no implied grant | Admission only | `courses/views.py:496` |
| 72 | GET `/api/v1/courses/<uuid:course_id>/publish-blockers/` | H | Course publisher or authorized target reviewer | 200, 403 | `courses/views.py:390` |
| 73 | POST `/api/v1/courses/<uuid:course_id>/publish/` | H | Exact course instructor; publication readiness for publish | Admission only | `courses/views.py:196` |
| 74 | GET `/api/v1/courses/<uuid:course_id>/quality/` | H | Course author or platform under publish permission; parent-bound lesson/version | 200, 403 | `courses/views.py:379` |
| 75 | GET `/api/v1/courses/<uuid:course_id>/reviews/` | H | Course author or platform under publish permission; parent-bound lesson/version | 200, 403 | `courses/views.py:406` |
| 76 | POST `/api/v1/courses/<uuid:course_id>/reviews/decision/` | H | Eligible independent reviewer for current target, assignment and scope; no implied grant | Admission only | `courses/views.py:438` |
| 77 | POST `/api/v1/courses/<uuid:course_id>/reviews/submit/` | H | Course author submitting eligible own work | Admission only | `courses/views.py:422` |
| 78 | PATCH `/api/v1/courses/<uuid:course_id>/update/` | H | Course author or platform under publish permission; parent-bound lesson/version | Admission only | `courses/views.py:184` |
| 79 | GET `/api/v1/courses/academic-audit/` | C | Academic administrator; sensitive audit trail | Admission only | `courses/views.py:254` |
| 80 | GET `/api/v1/courses/author-analytics/` | H | Own instructor analytics or authorized platform view | Admission only | `courses/views.py:222` |
| 81 | GET `/api/v1/courses/resources/` | H | Personal resource library; enforce author and course scope on upload | Admission only | `courses/views.py:518` |
| 82 | POST `/api/v1/courses/resources/` | H | Personal resource library; enforce author and course scope on upload | Admission only | `courses/views.py:518` |
| 83 | POST `/api/v1/courses/resources/<uuid:resource_id>/review/` | H | Eligible independent reviewer for current target, assignment and scope; no implied grant | Admission only | `courses/views.py:563` |
| 84 | POST `/api/v1/courses/resources/<uuid:resource_id>/scan/` | H | Eligible independent reviewer for current target, assignment and scope; no implied grant | Admission only | `courses/views.py:580` |
| 85 | POST `/api/v1/courses/resources/upload-url/` | H | Personal resource library; enforce author and course scope on upload | Admission only | `courses/views.py:534` |
| 86 | POST `/api/v1/courses/reviewer/assignments/<uuid:assignment_id>/reassign/` | C | Authorized assigning lead, assignment scope and eligible replacement | Admission only | `courses/views.py:340` |
| 87 | POST `/api/v1/courses/reviewer/assignments/<uuid:assignment_id>/response/` | H | Course instructor for linked assignment response | Admission only | `courses/views.py:362` |
| 88 | POST `/api/v1/english/^study/development/(?P<action>targets\|replace\|personal\|import\|begin-recall\|follow)/$` | H | Student's own sequence and permitted transition; import stays learner scoped | 200, 400, 404, 409 | `profiles/advanced_study.py:221` |
| 89 | GET `/api/v1/english/^study/development/week/(?P<kind>days\|activities\|reviews)/$` | H | Personal week or owned attempt history | 200, 400, 401, 403, 404 | `profiles/study_week.py:48` |
| 90 | DELETE `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/uploads/<uuid:key>/` | H | Assigned learner; own unsubmitted file in this lesson and homework | Admission only | `profiles/homework_files.py:56` |
| 91 | GET `/api/v1/english/reviews/offers/` | H | English offer review permission | Admission only | `profiles/english_offers.py:439` |
| 92 | GET `/api/v1/english/study/academic/options/` | H | Academic staff with editorial pathway scope | Admission only | `profiles/academics.py:344` |
| 93 | GET `/api/v1/english/study/academic/taxonomy/` | M | Signed-in taxonomy lookup; not editorial authority | Admission only | `profiles/academics.py:379` |
| 94 | GET `/api/v1/english/study/attempts/` | H | Personal week or owned attempt history | Admission only | `profiles/english_study.py:100` |
| 95 | GET `/api/v1/english/study/practice/<uuid:resource>/start/` | M | Available practice resource and caller eligibility; read policy only | Admission only | `profiles/english_study.py:100` |
| 96 | GET `/api/v1/english/study/professions/manage/` | H | Profession management grant | 200, 403 | `profiles/professional.py:72` |
| 97 | POST `/api/v1/jobs/<uuid:job_id>/recommended-click/` | M | Active listing only; current actor telemetry | Admission only | `jobs/views.py:918` |
| 98 | POST `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/assign/` | H | Recruiting entitlement plus tenant application; check every target and new assignee | 200, 403 | `jobs/views.py:1315` |
| 99 | GET `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/notes/` | H | Recruiting entitlement plus tenant application; check every target and new assignee | 200, 403, 404 | `jobs/views.py:1342` |
| 100 | GET `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/timeline/` | H | Recruiting entitlement plus tenant application; check every target and new assignee | 200, 403, 404 | `jobs/views.py:1144` |
| 101 | POST `/api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-reject/` | H | Recruiting entitlement plus tenant application; check every target and new assignee | 200 | `jobs/views.py:1295` |
| 102 | POST `/api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-stage/` | H | Recruiting entitlement plus tenant application; check every target and new assignee | 200 | `jobs/views.py:1257` |
| 103 | GET `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/` | H | Recruiting entitlement; tenant interviews and current management rights on write | 200, 403 | `jobs/views.py:1572` |
| 104 | POST `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/feedback/` | H | Recruiting entitlement; tenant interviews and current management rights on write | 201, 403, 404 | `jobs/views.py:1645` |
| 105 | POST `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/scorecard/` | H | Recruiting entitlement; tenant interviews and current management rights on write | 201, 403, 404 | `jobs/views.py:1663` |
| 106 | GET `/api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/` | H | Recruiting entitlement and tenant saved candidates or talent pools | 200, 403 | `jobs/views.py:1524` |
| 107 | DELETE `/api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/<uuid:candidate_id>/` | H | Recruiting entitlement and tenant saved candidates or talent pools | Admission only | `jobs/views.py:1548` |
| 108 | GET `/api/v1/jobs/organizations/<uuid:organization_id>/talent-pools/` | H | Recruiting entitlement and tenant saved candidates or talent pools | 200, 403 | `jobs/views.py:1556` |
| 109 | POST `/api/v1/jobs/organizations/<uuid:organization_id>/talent-pools/` | H | Recruiting entitlement and tenant saved candidates or talent pools | Admission only | `jobs/views.py:1556` |
| 110 | GET `/api/v1/jobs/student/alerts/` | M | Own candidate alerts, collections or history | Admission only | `jobs/views.py:906` |
| 111 | POST `/api/v1/jobs/student/alerts/` | M | Own candidate alerts, collections or history | Admission only | `jobs/views.py:906` |
| 112 | GET `/api/v1/jobs/student/collections/` | M | Own candidate alerts, collections or history | Admission only | `jobs/views.py:852` |
| 113 | GET `/api/v1/jobs/student/recently-viewed/` | M | Own candidate alerts, collections or history | Admission only | `jobs/views.py:899` |
| 114 | POST `/api/v1/notifications/read-all/` | M | Current recipient only; preserve suppression rules | 200 | `notifications/views.py:428` |
| 115 | POST `/api/v1/notifications/resubscribe/` | M | Current recipient only; preserve suppression rules | Admission only | `notifications/views.py:349` |
| 116 | GET `/api/v1/organizations/<uuid:organization_id>/` | H | Organization visibility; general roster audience pending policy | 200, 403 | `organizations/views.py:161` |
| 117 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/analytics/` | H | Tenant reporting admission; settings and invitation audience pending policy | 200, 403 | `organizations/views.py:855` |
| 118 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/branding/` | H | Tenant reporting admission; settings and invitation audience pending policy | 200, 403 | `organizations/views.py:433` |
| 119 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/` | H | Tenant reporting admission; settings and invitation audience pending policy | 200, 403 | `organizations/views.py:632` |
| 120 | DELETE `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/` | H | Current manager of tenant unit; report-only access insufficient | Admission only | `organizations/views.py:645` |
| 121 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/` | H | Tenant reports or specific unit management; unit in requested tenant | Admission only | `organizations/views.py:645` |
| 122 | PATCH `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/` | H | Current manager of tenant unit; report-only access insufficient | Admission only | `organizations/views.py:645` |
| 123 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/` | H | Tenant reporting admission; settings and invitation audience pending policy | 200, 403 | `organizations/views.py:489` |
| 124 | DELETE `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/` | H | Current manager of tenant unit; report-only access insufficient | Admission only | `organizations/views.py:509` |
| 125 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/` | H | Tenant reports or specific unit management; unit in requested tenant | Admission only | `organizations/views.py:509` |
| 126 | DELETE `/api/v1/organizations/<uuid:organization_id>/enterprise/exports/<uuid:export_id>/` | C | Tenant enterprise management; export belongs to tenant or settings mutation | 204, 403 | `organizations/views.py:798` |
| 127 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/policies/` | H | Tenant reporting admission; settings and invitation audience pending policy | 200, 403 | `organizations/views.py:469` |
| 128 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/roles/` | H | Tenant reporting admission; settings and invitation audience pending policy | 200, 403 | `organizations/views.py:360` |
| 129 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/settings/` | H | Tenant reporting admission; settings and invitation audience pending policy | 200, 403 | `organizations/views.py:306` |
| 130 | PATCH `/api/v1/organizations/<uuid:organization_id>/enterprise/settings/` | C | Tenant enterprise management; export belongs to tenant or settings mutation | 200, 403 | `organizations/views.py:306` |
| 131 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/` | H | Tenant reporting admission; settings and invitation audience pending policy | 200, 403 | `organizations/views.py:564` |
| 132 | DELETE `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/` | H | Current manager of tenant unit; report-only access insufficient | Admission only | `organizations/views.py:580` |
| 133 | GET `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/` | H | Tenant reports or specific unit management; unit in requested tenant | Admission only | `organizations/views.py:580` |
| 134 | PATCH `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/` | H | Current manager of tenant unit; report-only access insufficient | Admission only | `organizations/views.py:580` |
| 135 | GET `/api/v1/organizations/<uuid:organization_id>/members/` | H | Organization visibility; general roster audience pending policy | 200, 403 | `organizations/views.py:170` |
| 136 | DELETE `/api/v1/organizations/<uuid:organization_id>/members/<uuid:membership_id>/` | C | Membership management for target tenant; prevent privileged self-removal | 204, 403, 404 | `organizations/views.py:268` |
| 137 | GET `/api/v1/staff/invitations/` | H | Recipient's pending unexpired appointments only | 200 | `users/staff_views.py:158` |
| 138 | POST `/api/v1/staff/invitations/` | M | Unsupported collection POST or action GET; reject without side effects | 405 | `users/staff_views.py:163` |
| 139 | GET `/api/v1/staff/invitations/<uuid:pk>/<str:action>/` | M | Unsupported collection POST or action GET; reject without side effects | 405 | `users/staff_views.py:158` |
| 140 | POST `/api/v1/tracks/<slug:slug>/progress/` | M | Own track enrollment and progress | Admission only | `tracks/views.py:99` |
| 141 | GET `/api/v1/tracks/mine/` | M | Own track enrollment and progress | Admission only | `tracks/views.py:84` |
| 142 | POST `/api/v1/verification/staff/queue/<uuid:request_id>/assign/` | C | Verification staff management permission for case assignment or subject state | 200, 403 | `verification/views.py:255` |
| 143 | POST `/api/v1/verification/staff/queue/<uuid:request_id>/more-info/` | H | Verification manager or specifically authorized assigned reviewer for open case | 200, 403, 404 | `verification/views.py:334` |
| 144 | POST `/api/v1/verification/staff/subjects/<str:subject_type>/<uuid:subject_id>/reinstate/` | C | Verification staff management permission for case assignment or subject state | 200, 403 | `verification/views.py:392` |
| 145 | POST `/api/v1/verification/staff/subjects/<str:subject_type>/<uuid:subject_id>/suspend/` | C | Verification staff management permission for case assignment or subject state | 200, 403 | `verification/views.py:363` |

Before sensitive use, prioritize actual target positives with one authorization difference, live removal and side-effect assertions. In particular: admin AI execution and cost mutations in a provider-disabled test double, academic target review and cross-assignment, storage tickets, hierarchy manager scope, resume derivative writes, notification suppression, delegated exceptions and background processing. Keep these gaps open even if a routing test stays green.
