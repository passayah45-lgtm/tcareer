# Authorization surface index

Phase 2 addendum: [corrections, verification and open policy decisions](platform-role-integrity-phase2-acceptance.md); [339-method triage](platform-role-integrity-phase2-triage.md). The original findings and evidence below are retained as historical records.

Subsequent focused instrumentation observed 124/468 methods, 68 for the first time. Across both campaigns 197/468 were observed and 271/468 remain unobserved. The original per-route rows below are frozen for reproducibility. A recorded status is not evidence of positive and negative object-level authorization; see the separate decision ledger in the acceptance report.

Offline Django test-settings resolver. One row per route and declared business HTTP method; native dispatch is a single unresolved entry, not an inferred verb. HEAD/OPTIONS omitted; repeated identical registrations counted once, first resolver match retained. Framework-generated variations can still alias the same business operation. Mixed/public entries may protect individual fields or actions. Source is the first handler, not necessarily the ultimate service. Every row defaults to **not individually verified** unless the reconciliation explicitly credits a test assertion. Named-test references are discovery evidence, not verified decisions or coverage; literal and helper-built URLs may have tests not matched here.

- DRF gated: 385 route templates; 468 entries.
- admin: 863 route templates; 1431 entries.
- mixed/public: 52 route templates; 52 entries.
- native/custom: 9 route templates; 9 entries.
- Total: 1309 unique route templates; 1960 entries; 2 duplicate method registrations.

- Fresh success test-client responses on DRF-gated entries: 122. Response shape is not proof of an authorization assertion; 404 may simply mean absent.
- Fresh denial-shaped test-client responses on DRF-gated entries: 67. Response shape is not proof of an authorization assertion; 404 may simply mean absent.

| Route | Method | Entry guard | Implementation | Named-test reference IDs | Observed statuses (instrumented test clients only) |
|---|---|---|---|---|---|
| `/admin/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.sites.AdminSite.index | - | - |
| `/admin/(?P<url>.*)$` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.sites.AdminSite.catch_all_view | - | - |
| `/admin/^(?P<app_label>auth\|token_blacklist\|social_django\|django_celery_beat\|users\|courses\|assessments\|certificates\|ai_platform\|jobs\|payments\|tracks\|notifications\|careers\|geo\|profiles\|organizations\|audit\|analytics)/$` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.sites.AdminSite.app_index | - | - |
| `/admin/ai_platform/aiauditexport/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiauditexport/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiauditexport/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiauditexport/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiauditexport/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiauditexport/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiauditexport/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiauditexport/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiauditexport/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiauditexport/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aibudgetpolicy/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aibudgetpolicy/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aibudgetpolicy/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aibudgetpolicy/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aibudgetpolicy/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aibudgetpolicy/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aibudgetpolicy/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aibudgetpolicy/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aibudgetpolicy/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aibudgetpolicy/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aicalibrationreport/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aicalibrationreport/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aicalibrationreport/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aicalibrationreport/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aicalibrationreport/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aicalibrationreport/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aicalibrationreport/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aicalibrationreport/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aicalibrationreport/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aicalibrationreport/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aicareerassessment/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aicareerassessment/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aicareerassessment/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aicareerassessment/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aicareerassessment/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aicareerassessment/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aicareerassessment/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aicareerassessment/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aicareerassessment/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aicareerassessment/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aicareercoachingsummary/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aicareercoachingsummary/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aicareercoachingsummary/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aicareercoachingsummary/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aicareercoachingsummary/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aicareercoachingsummary/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aicareercoachingsummary/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aicareercoachingsummary/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aicareercoachingsummary/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aicareercoachingsummary/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aicareergoal/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aicareergoal/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aicareergoal/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aicareergoal/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aicareergoal/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aicareergoal/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aicareergoal/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aicareergoal/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aicareergoal/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aicareergoal/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aicareerroadmap/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aicareerroadmap/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aicareerroadmap/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aicareerroadmap/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aicareerroadmap/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aicareerroadmap/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aicareerroadmap/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aicareerroadmap/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aicareerroadmap/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aicareerroadmap/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aicareerskillgap/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aicareerskillgap/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aicareerskillgap/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aicareerskillgap/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aicareerskillgap/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aicareerskillgap/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aicareerskillgap/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aicareerskillgap/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aicareerskillgap/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aicareerskillgap/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aichangehistory/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aichangehistory/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aichangehistory/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aichangehistory/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aichangehistory/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aichangehistory/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aichangehistory/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aichangehistory/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aichangehistory/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aichangehistory/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aicomparisonreport/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aicomparisonreport/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aicomparisonreport/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aicomparisonreport/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aicomparisonreport/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aicomparisonreport/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aicomparisonreport/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aicomparisonreport/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aicomparisonreport/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aicomparisonreport/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiconversation/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiconversation/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiconversation/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiconversation/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiconversation/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiconversation/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiconversation/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiconversation/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiconversation/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiconversation/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aievaluationdataset/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aievaluationdataset/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aievaluationdataset/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aievaluationdataset/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aievaluationdataset/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aievaluationdataset/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aievaluationdataset/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aievaluationdataset/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aievaluationdataset/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aievaluationdataset/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aievaluationresult/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aievaluationresult/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aievaluationresult/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aievaluationresult/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aievaluationresult/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aievaluationresult/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aievaluationresult/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aievaluationresult/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aievaluationresult/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aievaluationresult/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aievaluationreview/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aievaluationreview/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aievaluationreview/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aievaluationreview/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aievaluationreview/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aievaluationreview/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aievaluationreview/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aievaluationreview/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aievaluationreview/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aievaluationreview/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aievaluationrun/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aievaluationrun/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aievaluationrun/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aievaluationrun/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aievaluationrun/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aievaluationrun/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aievaluationrun/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aievaluationrun/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aievaluationrun/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aievaluationrun/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aifairnessreport/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aifairnessreport/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aifairnessreport/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aifairnessreport/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aifairnessreport/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aifairnessreport/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aifairnessreport/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aifairnessreport/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aifairnessreport/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aifairnessreport/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aifeatureflag/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aifeatureflag/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aifeatureflag/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aifeatureflag/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aifeatureflag/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aifeatureflag/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aifeatureflag/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aifeatureflag/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aifeatureflag/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aifeatureflag/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aifeedback/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aifeedback/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aifeedback/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aifeedback/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aifeedback/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aifeedback/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aifeedback/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aifeedback/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aifeedback/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aifeedback/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aigeneratedquiz/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aigeneratedquiz/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aigeneratedquiz/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aigeneratedquiz/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aigeneratedquiz/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aigeneratedquiz/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aigeneratedquiz/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aigeneratedquiz/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aigeneratedquiz/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aigeneratedquiz/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiinterviewanswerevaluation/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiinterviewquestion/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiinterviewquestion/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiinterviewquestion/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiinterviewquestion/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiinterviewquestion/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiinterviewquestion/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiinterviewquestion/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiinterviewquestion/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiinterviewquestion/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiinterviewquestion/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiinterviewsession/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiinterviewsession/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiinterviewsession/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiinterviewsession/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiinterviewsession/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiinterviewsession/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiinterviewsession/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiinterviewsession/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiinterviewsession/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiinterviewsession/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiinterviewtemplate/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiinterviewtemplate/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiinterviewtemplate/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiinterviewtemplate/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiinterviewtemplate/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiinterviewtemplate/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiinterviewtemplate/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiinterviewtemplate/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiinterviewtemplate/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiinterviewtemplate/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aijob/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aijob/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aijob/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aijob/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aijob/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aijob/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aijob/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aijob/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aijob/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aijob/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/ailearningtutorsession/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/ailearningtutorsession/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/ailearningtutorsession/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/ailearningtutorsession/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/ailearningtutorsession/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/ailearningtutorsession/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/ailearningtutorsession/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/ailearningtutorsession/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/ailearningtutorsession/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/ailearningtutorsession/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/ailessonintelligence/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/ailessonintelligence/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/ailessonintelligence/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/ailessonintelligence/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/ailessonintelligence/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/ailessonintelligence/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/ailessonintelligence/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/ailessonintelligence/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/ailessonintelligence/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/ailessonintelligence/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aimodelconfiguration/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aimodelconfiguration/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aimodelconfiguration/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aimodelconfiguration/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aimodelconfiguration/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aimodelconfiguration/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aimodelconfiguration/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aimodelconfiguration/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aimodelconfiguration/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aimodelconfiguration/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aimoderationresult/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aimoderationresult/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aimoderationresult/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aimoderationresult/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aimoderationresult/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aimoderationresult/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aimoderationresult/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aimoderationresult/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aimoderationresult/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aimoderationresult/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiprivacyreport/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiprivacyreport/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiprivacyreport/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiprivacyreport/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiprivacyreport/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiprivacyreport/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiprivacyreport/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiprivacyreport/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiprivacyreport/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiprivacyreport/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiprompttemplate/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiprompttemplate/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiprompttemplate/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiprompttemplate/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiprompttemplate/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiprompttemplate/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiprompttemplate/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiprompttemplate/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiprompttemplate/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiprompttemplate/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiprovider/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiprovider/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiprovider/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiprovider/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiprovider/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiprovider/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiprovider/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiprovider/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiprovider/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiprovider/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiquizfeedback/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiquizfeedback/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiquizfeedback/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiquizfeedback/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiquizfeedback/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiquizfeedback/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiquizfeedback/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiquizfeedback/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiquizfeedback/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiquizfeedback/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/airecruiterreport/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/airecruiterreport/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/airecruiterreport/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/airecruiterreport/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/airecruiterreport/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/airecruiterreport/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/airecruiterreport/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/airecruiterreport/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/airecruiterreport/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/airecruiterreport/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/airedteamresult/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/airedteamresult/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/airedteamresult/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/airedteamresult/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/airedteamresult/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/airedteamresult/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/airedteamresult/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/airedteamresult/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/airedteamresult/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/airedteamresult/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/airedteamsuite/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/airedteamsuite/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/airedteamsuite/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/airedteamsuite/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/airedteamsuite/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/airedteamsuite/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/airedteamsuite/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/airedteamsuite/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/airedteamsuite/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/airedteamsuite/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aireleasegate/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aireleasegate/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aireleasegate/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aireleasegate/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aireleasegate/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aireleasegate/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aireleasegate/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aireleasegate/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aireleasegate/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aireleasegate/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/airequest/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/airequest/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/airequest/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/airequest/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/airequest/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/airequest/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/airequest/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/airequest/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/airequest/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/airequest/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/airesponse/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/airesponse/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/airesponse/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/airesponse/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/airesponse/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/airesponse/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/airesponse/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/airesponse/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/airesponse/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/airesponse/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/airesponsecache/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/airesponsecache/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/airesponsecache/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/airesponsecache/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/airesponsecache/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/airesponsecache/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/airesponsecache/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/airesponsecache/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/airesponsecache/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/airesponsecache/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/airesult/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/airesult/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/airesult/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/airesult/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/airesult/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/airesult/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/airesult/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/airesult/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/airesult/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/airesult/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aistudyplan/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aistudyplan/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aistudyplan/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aistudyplan/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aistudyplan/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aistudyplan/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aistudyplan/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aistudyplan/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aistudyplan/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aistudyplan/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aitokenusage/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aitokenusage/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aitokenusage/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aitokenusage/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aitokenusage/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aitokenusage/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aitokenusage/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aitokenusage/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aitokenusage/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aitokenusage/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/aiusage/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/aiusage/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/aiusage/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/aiusage/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/aiusage/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/aiusage/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/aiusage/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/aiusage/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/aiusage/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/aiusage/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/knowledgechunk/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/knowledgechunk/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/knowledgechunk/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/knowledgechunk/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/knowledgechunk/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/knowledgechunk/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/knowledgechunk/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/knowledgechunk/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/knowledgechunk/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/knowledgechunk/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/knowledgecollection/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/knowledgecollection/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/knowledgecollection/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/knowledgecollection/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/knowledgecollection/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/knowledgecollection/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/knowledgecollection/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/knowledgecollection/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/knowledgecollection/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/knowledgecollection/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/knowledgedocument/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/knowledgedocument/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/knowledgedocument/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/knowledgedocument/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/knowledgedocument/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/knowledgedocument/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/knowledgedocument/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/knowledgedocument/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/knowledgedocument/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/knowledgedocument/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/retrievalevaluationdataset/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/retrievalevaluationresult/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/retrievalevaluationresult/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/retrievalevaluationresult/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/retrievalevaluationresult/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/retrievalevaluationresult/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/retrievalevaluationresult/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/retrievalevaluationresult/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/retrievalevaluationresult/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/retrievalevaluationresult/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/retrievalevaluationresult/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/retrievalevaluationrun/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/retrievalevaluationrun/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/retrievalevaluationrun/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/retrievalevaluationrun/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/retrievalevaluationrun/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/retrievalevaluationrun/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/retrievalevaluationrun/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/retrievalevaluationrun/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/retrievalevaluationrun/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/retrievalevaluationrun/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/retrievalevent/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/retrievalevent/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/retrievalevent/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/retrievalevent/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/retrievalevent/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/retrievalevent/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/retrievalevent/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/retrievalevent/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/retrievalevent/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/retrievalevent/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/vectorcollection/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/vectorcollection/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/vectorcollection/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/vectorcollection/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/vectorcollection/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/vectorcollection/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/vectorcollection/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/vectorcollection/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/vectorcollection/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/vectorcollection/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/ai_platform/vectordocument/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/ai_platform/vectordocument/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/ai_platform/vectordocument/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/ai_platform/vectordocument/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/ai_platform/vectordocument/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/ai_platform/vectordocument/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/ai_platform/vectordocument/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/ai_platform/vectordocument/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/ai_platform/vectordocument/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/ai_platform/vectordocument/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/analytics/analyticsevent/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/analytics/analyticsevent/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/analytics/analyticsevent/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/analytics/analyticsevent/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/analytics/analyticsevent/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/analytics/analyticsevent/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/analytics/analyticsevent/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/analytics/analyticsevent/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/analytics/analyticsevent/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/analytics/analyticsevent/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/assessments/courserating/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/assessments/courserating/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/assessments/courserating/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/assessments/courserating/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/assessments/courserating/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/assessments/courserating/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/assessments/courserating/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/assessments/courserating/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/assessments/courserating/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/assessments/courserating/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/assessments/questionreviewdecision/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/assessments/questionreviewdecision/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/assessments/questionreviewdecision/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/assessments/questionreviewdecision/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/assessments/questionreviewdecision/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/assessments/questionreviewdecision/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/assessments/questionreviewdecision/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/assessments/questionreviewdecision/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/assessments/questionreviewdecision/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/assessments/questionreviewdecision/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/assessments/quizattempt/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/assessments/quizattempt/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/assessments/quizattempt/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/assessments/quizattempt/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/assessments/quizattempt/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/assessments/quizattempt/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/assessments/quizattempt/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/assessments/quizattempt/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/assessments/quizattempt/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/assessments/quizattempt/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/assessments/quizquestion/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/assessments/quizquestion/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/assessments/quizquestion/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/assessments/quizquestion/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/assessments/quizquestion/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/assessments/quizquestion/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/assessments/quizquestion/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/assessments/quizquestion/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/assessments/quizquestion/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/assessments/quizquestion/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/audit/auditlog/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/audit/auditlog/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/audit/auditlog/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/audit/auditlog/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/audit/auditlog/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/audit/auditlog/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/audit/auditlog/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/audit/auditlog/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/audit/auditlog/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/audit/auditlog/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/auth/group/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/auth/group/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/auth/group/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/auth/group/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/auth/group/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/auth/group/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/auth/group/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/auth/group/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/auth/group/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/auth/group/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/autocomplete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.sites.AdminSite.autocomplete_view | - | - |
| `/admin/careers/careerresume/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/careers/careerresume/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/careers/careerresume/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/careers/careerresume/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/careers/careerresume/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/careers/careerresume/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/careers/careerresume/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/careers/careerresume/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/careers/careerresume/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/careers/careerresume/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/careers/portfolio/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/careers/portfolio/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/careers/portfolio/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/careers/portfolio/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/careers/portfolio/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/careers/portfolio/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/careers/portfolio/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/careers/portfolio/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/careers/portfolio/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/careers/portfolio/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/careers/portfolioaireview/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/careers/portfolioaireview/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/careers/portfolioaireview/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/careers/portfolioaireview/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/careers/portfolioaireview/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/careers/portfolioaireview/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/careers/portfolioaireview/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/careers/portfolioaireview/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/careers/portfolioaireview/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/careers/portfolioaireview/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/careers/portfolioproject/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/careers/portfolioproject/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/careers/portfolioproject/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/careers/portfolioproject/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/careers/portfolioproject/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/careers/portfolioproject/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/careers/portfolioproject/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/careers/portfolioproject/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/careers/portfolioproject/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/careers/portfolioproject/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/careers/resume/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/careers/resume/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/careers/resume/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/careers/resume/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/careers/resume/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/careers/resume/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/careers/resume/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/careers/resume/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/careers/resume/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/careers/resume/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/careers/resumeaireview/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/careers/resumeaireview/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/careers/resumeaireview/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/careers/resumeaireview/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/careers/resumeaireview/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/careers/resumeaireview/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/careers/resumeaireview/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/careers/resumeaireview/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/careers/resumeaireview/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/careers/resumeaireview/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/certificates/certificate/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/certificates/certificate/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/certificates/certificate/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/certificates/certificate/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/certificates/certificate/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/certificates/certificate/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/certificates/certificate/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/certificates/certificate/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/certificates/certificate/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/certificates/certificate/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/academicoverridelog/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/academicoverridelog/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/academicoverridelog/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/academicoverridelog/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/academicoverridelog/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/academicoverridelog/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/academicoverridelog/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/academicoverridelog/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/academicoverridelog/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/academicoverridelog/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/academicreviewerprofile/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/academicreviewerprofile/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/academicreviewerprofile/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/academicreviewerprofile/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/academicreviewerprofile/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/academicreviewerprofile/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/academicreviewerprofile/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/academicreviewerprofile/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/academicreviewerprofile/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/academicreviewerprofile/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/course/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/course/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/course/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/course/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/course/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/course/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/course/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/course/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/course/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/course/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/courseproject/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/courseproject/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/courseproject/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/courseproject/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/courseproject/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/courseproject/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/courseproject/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/courseproject/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/courseproject/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/courseproject/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/courseprojectreviewdecision/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/courseprojectreviewdecision/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/courseprojectreviewdecision/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/courseprojectreviewdecision/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/courseprojectreviewdecision/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/courseprojectreviewdecision/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/courseprojectreviewdecision/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/courseprojectreviewdecision/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/courseprojectreviewdecision/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/courseprojectreviewdecision/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/coursereview/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/coursereview/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/coursereview/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/coursereview/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/coursereview/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/coursereview/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/coursereview/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/coursereview/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/coursereview/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/coursereview/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/enrollment/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/enrollment/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/enrollment/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/enrollment/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/enrollment/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/enrollment/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/enrollment/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/enrollment/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/enrollment/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/enrollment/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/lesson/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/lesson/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/lesson/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/lesson/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/lesson/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/lesson/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/lesson/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/lesson/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/lesson/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/lesson/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/lessonprogress/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/lessonprogress/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/lessonprogress/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/lessonprogress/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/lessonprogress/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/lessonprogress/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/lessonprogress/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/lessonprogress/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/lessonprogress/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/lessonprogress/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/lessonstructuredreview/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/lessonstructuredreview/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/lessonstructuredreview/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/lessonstructuredreview/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/lessonstructuredreview/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/lessonstructuredreview/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/lessonstructuredreview/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/lessonstructuredreview/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/lessonstructuredreview/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/lessonstructuredreview/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/lessonversion/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/lessonversion/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/lessonversion/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/lessonversion/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/lessonversion/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/lessonversion/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/lessonversion/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/lessonversion/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/lessonversion/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/lessonversion/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/resourcelibraryitem/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/resourcelibraryitem/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/resourcelibraryitem/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/resourcelibraryitem/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/resourcelibraryitem/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/resourcelibraryitem/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/resourcelibraryitem/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/resourcelibraryitem/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/resourcelibraryitem/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/resourcelibraryitem/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/reviewassignment/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/reviewassignment/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/reviewassignment/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/reviewassignment/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/reviewassignment/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/reviewassignment/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/reviewassignment/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/reviewassignment/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/reviewassignment/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/reviewassignment/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/courses/videolesson/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/courses/videolesson/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/courses/videolesson/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/courses/videolesson/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/courses/videolesson/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/courses/videolesson/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/courses/videolesson/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/courses/videolesson/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/courses/videolesson/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/courses/videolesson/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/django_celery_beat/clockedschedule/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/django_celery_beat/clockedschedule/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/django_celery_beat/clockedschedule/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/django_celery_beat/clockedschedule/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/django_celery_beat/clockedschedule/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/django_celery_beat/clockedschedule/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/django_celery_beat/clockedschedule/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/django_celery_beat/clockedschedule/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/django_celery_beat/clockedschedule/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/django_celery_beat/clockedschedule/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/django_celery_beat/crontabschedule/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/django_celery_beat/crontabschedule/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/django_celery_beat/crontabschedule/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/django_celery_beat/crontabschedule/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/django_celery_beat/crontabschedule/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/django_celery_beat/crontabschedule/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/django_celery_beat/crontabschedule/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/django_celery_beat/crontabschedule/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/django_celery_beat/crontabschedule/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/django_celery_beat/crontabschedule/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/django_celery_beat/intervalschedule/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/django_celery_beat/intervalschedule/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/django_celery_beat/intervalschedule/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/django_celery_beat/intervalschedule/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/django_celery_beat/intervalschedule/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/django_celery_beat/intervalschedule/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/django_celery_beat/intervalschedule/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/django_celery_beat/intervalschedule/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/django_celery_beat/intervalschedule/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/django_celery_beat/intervalschedule/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/django_celery_beat/periodictask/` | DISPATCH | Django admin (endpoint/model-specific) | django_celery_beat.admin.PeriodicTaskAdmin.changelist_view | - | - |
| `/admin/django_celery_beat/periodictask/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/django_celery_beat/periodictask/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/django_celery_beat/periodictask/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/django_celery_beat/periodictask/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/django_celery_beat/periodictask/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/django_celery_beat/periodictask/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/django_celery_beat/periodictask/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/django_celery_beat/periodictask/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/django_celery_beat/periodictask/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/django_celery_beat/solarschedule/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/django_celery_beat/solarschedule/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/django_celery_beat/solarschedule/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/django_celery_beat/solarschedule/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/django_celery_beat/solarschedule/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/django_celery_beat/solarschedule/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/django_celery_beat/solarschedule/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/django_celery_beat/solarschedule/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/django_celery_beat/solarschedule/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/django_celery_beat/solarschedule/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/geo/country/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/geo/country/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/geo/country/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/geo/country/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/geo/country/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/geo/country/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/geo/country/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/geo/country/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/geo/country/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/geo/country/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/geo/countrysettings/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/geo/countrysettings/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/geo/countrysettings/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/geo/countrysettings/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/geo/countrysettings/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/geo/countrysettings/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/geo/countrysettings/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/geo/countrysettings/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/geo/countrysettings/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/geo/countrysettings/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/geo/currency/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/geo/currency/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/geo/currency/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/geo/currency/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/geo/currency/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/geo/currency/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/geo/currency/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/geo/currency/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/geo/currency/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/geo/currency/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/geo/exchangerate/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/geo/exchangerate/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/geo/exchangerate/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/geo/exchangerate/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/geo/exchangerate/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/geo/exchangerate/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/geo/exchangerate/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/geo/exchangerate/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/geo/exchangerate/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/geo/exchangerate/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/geo/language/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/geo/language/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/geo/language/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/geo/language/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/geo/language/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/geo/language/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/geo/language/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/geo/language/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/geo/language/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/geo/language/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/geo/market/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/geo/market/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/geo/market/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/geo/market/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/geo/market/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/geo/market/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/geo/market/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/geo/market/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/geo/market/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/geo/market/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/applicationactivity/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/applicationactivity/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/applicationactivity/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/applicationactivity/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/applicationactivity/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/applicationactivity/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/applicationactivity/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/applicationactivity/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/applicationactivity/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/applicationactivity/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/applicationattachment/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/applicationattachment/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/applicationattachment/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/applicationattachment/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/applicationattachment/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/applicationattachment/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/applicationattachment/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/applicationattachment/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/applicationattachment/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/applicationattachment/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/applicationnote/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/applicationnote/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/applicationnote/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/applicationnote/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/applicationnote/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/applicationnote/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/applicationnote/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/applicationnote/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/applicationnote/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/applicationnote/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/applicationtimeline/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/applicationtimeline/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/applicationtimeline/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/applicationtimeline/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/applicationtimeline/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/applicationtimeline/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/applicationtimeline/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/applicationtimeline/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/applicationtimeline/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/applicationtimeline/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/interview/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/interview/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/interview/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/interview/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/interview/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/interview/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/interview/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/interview/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/interview/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/interview/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/interviewfeedback/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/interviewfeedback/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/interviewfeedback/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/interviewfeedback/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/interviewfeedback/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/interviewfeedback/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/interviewfeedback/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/interviewfeedback/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/interviewfeedback/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/interviewfeedback/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/interviewparticipant/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/interviewparticipant/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/interviewparticipant/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/interviewparticipant/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/interviewparticipant/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/interviewparticipant/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/interviewparticipant/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/interviewparticipant/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/interviewparticipant/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/interviewparticipant/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/interviewscorecard/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/interviewscorecard/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/interviewscorecard/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/interviewscorecard/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/interviewscorecard/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/interviewscorecard/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/interviewscorecard/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/interviewscorecard/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/interviewscorecard/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/interviewscorecard/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/jobalert/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/jobalert/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/jobalert/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/jobalert/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/jobalert/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/jobalert/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/jobalert/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/jobalert/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/jobalert/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/jobalert/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/jobapplication/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/jobapplication/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/jobapplication/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/jobapplication/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/jobapplication/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/jobapplication/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/jobapplication/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/jobapplication/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/jobapplication/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/jobapplication/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/joblisting/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/joblisting/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/joblisting/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/joblisting/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/joblisting/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/joblisting/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/joblisting/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/joblisting/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/joblisting/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/joblisting/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/recentlyviewedjob/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/recentlyviewedjob/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/recentlyviewedjob/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/recentlyviewedjob/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/recentlyviewedjob/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/recentlyviewedjob/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/recentlyviewedjob/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/recentlyviewedjob/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/recentlyviewedjob/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/recentlyviewedjob/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/recruiterwaitlist/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/recruiterwaitlist/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/recruiterwaitlist/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/recruiterwaitlist/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/recruiterwaitlist/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/recruiterwaitlist/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/recruiterwaitlist/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/recruiterwaitlist/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/recruiterwaitlist/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/recruiterwaitlist/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/savedcandidate/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/savedcandidate/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/savedcandidate/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/savedcandidate/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/savedcandidate/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/savedcandidate/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/savedcandidate/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/savedcandidate/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/savedcandidate/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/savedcandidate/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/savedjob/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/savedjob/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/savedjob/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/savedjob/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/savedjob/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/savedjob/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/savedjob/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/savedjob/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/savedjob/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/savedjob/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/savedjobcollection/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/savedjobcollection/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/savedjobcollection/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/savedjobcollection/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/savedjobcollection/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/savedjobcollection/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/savedjobcollection/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/savedjobcollection/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/savedjobcollection/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/savedjobcollection/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jobs/talentpool/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/jobs/talentpool/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/jobs/talentpool/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/jobs/talentpool/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/jobs/talentpool/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/jobs/talentpool/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/jobs/talentpool/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/jobs/talentpool/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/jobs/talentpool/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/jobs/talentpool/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/jsi18n/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.sites.AdminSite.i18n_javascript | - | - |
| `/admin/login/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.sites.AdminSite.login | 151 | - |
| `/admin/logout/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.sites.AdminSite.logout | - | - |
| `/admin/notifications/emaildelivery/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/notifications/emaildelivery/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/notifications/emaildelivery/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/notifications/emaildelivery/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/notifications/emaildelivery/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/notifications/emaildelivery/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/notifications/emaildelivery/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/notifications/emaildelivery/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/notifications/emaildelivery/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/notifications/emaildelivery/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/notifications/emailsuppression/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/notifications/emailsuppression/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/notifications/emailsuppression/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/notifications/emailsuppression/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/notifications/emailsuppression/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/notifications/emailsuppression/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/notifications/emailsuppression/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/notifications/emailsuppression/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/notifications/emailsuppression/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/notifications/emailsuppression/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/notifications/notification/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/notifications/notification/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/notifications/notification/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/notifications/notification/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/notifications/notification/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/notifications/notification/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/notifications/notification/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/notifications/notification/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/notifications/notification/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/notifications/notification/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/notifications/notificationpreference/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/notifications/notificationpreference/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/notifications/notificationpreference/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/notifications/notificationpreference/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/notifications/notificationpreference/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/notifications/notificationpreference/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/notifications/notificationpreference/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/notifications/notificationpreference/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/notifications/notificationpreference/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/notifications/notificationpreference/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/notifications/notificationunsubscribetoken/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/notifications/notificationunsubscribetoken/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/notifications/notificationunsubscribetoken/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/notifications/notificationunsubscribetoken/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/notifications/notificationunsubscribetoken/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/notifications/notificationunsubscribetoken/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/notifications/notificationunsubscribetoken/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/notifications/notificationunsubscribetoken/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/notifications/notificationunsubscribetoken/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/notifications/notificationunsubscribetoken/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/bulkimportjob/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/bulkimportjob/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/bulkimportjob/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/bulkimportjob/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/bulkimportjob/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/bulkimportjob/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/bulkimportjob/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/bulkimportjob/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/bulkimportjob/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/bulkimportjob/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/candidateprofileunlock/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/candidateprofileunlock/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/candidateprofileunlock/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/candidateprofileunlock/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/candidateprofileunlock/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/candidateprofileunlock/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/candidateprofileunlock/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/candidateprofileunlock/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/candidateprofileunlock/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/candidateprofileunlock/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/cohort/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/cohort/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/cohort/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/cohort/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/cohort/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/cohort/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/cohort/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/cohort/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/cohort/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/cohort/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/cohortmember/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/cohortmember/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/cohortmember/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/cohortmember/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/cohortmember/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/cohortmember/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/cohortmember/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/cohortmember/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/cohortmember/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/cohortmember/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/dataexportjob/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/dataexportjob/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/dataexportjob/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/dataexportjob/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/dataexportjob/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/dataexportjob/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/dataexportjob/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/dataexportjob/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/dataexportjob/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/dataexportjob/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/department/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/department/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/department/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/department/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/department/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/department/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/department/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/department/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/department/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/department/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/departmentmember/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/departmentmember/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/departmentmember/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/departmentmember/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/departmentmember/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/departmentmember/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/departmentmember/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/departmentmember/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/departmentmember/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/departmentmember/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/enterprisereportjob/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/enterprisereportjob/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/enterprisereportjob/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/enterprisereportjob/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/enterprisereportjob/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/enterprisereportjob/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/enterprisereportjob/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/enterprisereportjob/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/enterprisereportjob/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/enterprisereportjob/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/enterpriseworkerstatus/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/enterpriseworkerstatus/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/enterpriseworkerstatus/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/enterpriseworkerstatus/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/enterpriseworkerstatus/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/enterpriseworkerstatus/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/enterpriseworkerstatus/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/enterpriseworkerstatus/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/enterpriseworkerstatus/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/enterpriseworkerstatus/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/organization/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/organization/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/organization/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/organization/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/organization/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/organization/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/organization/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/organization/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/organization/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/organization/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/organizationinvitation/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/organizationinvitation/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/organizationinvitation/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/organizationinvitation/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/organizationinvitation/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/organizationinvitation/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/organizationinvitation/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/organizationinvitation/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/organizationinvitation/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/organizationinvitation/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/organizationmembership/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/organizationmembership/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/organizationmembership/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/organizationmembership/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/organizationmembership/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/organizationmembership/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/organizationmembership/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/organizationmembership/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/organizationmembership/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/organizationmembership/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/organizationpolicy/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/organizationpolicy/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/organizationpolicy/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/organizationpolicy/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/organizationpolicy/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/organizationpolicy/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/organizationpolicy/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/organizationpolicy/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/organizationpolicy/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/organizationpolicy/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/organizationprofile/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/organizationprofile/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/organizationprofile/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/organizationprofile/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/organizationprofile/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/organizationprofile/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/organizationprofile/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/organizationprofile/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/organizationprofile/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/organizationprofile/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/organizationrecruiterentitlement/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/organizationrecruiterentitlement/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/organizationrecruiterentitlement/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/organizationrecruiterentitlement/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/organizationrecruiterentitlement/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/organizationrecruiterentitlement/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/organizationrecruiterentitlement/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/organizationrecruiterentitlement/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/organizationrecruiterentitlement/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/organizationrecruiterentitlement/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/organizationteam/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/organizationteam/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/organizationteam/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/organizationteam/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/organizationteam/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/organizationteam/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/organizationteam/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/organizationteam/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/organizationteam/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/organizationteam/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/organizations/teammember/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/organizations/teammember/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/organizations/teammember/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/organizations/teammember/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/organizations/teammember/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/organizations/teammember/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/organizations/teammember/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/organizations/teammember/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/organizations/teammember/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/organizations/teammember/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/password_change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.sites.AdminSite.password_change | - | - |
| `/admin/password_change/done/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.sites.AdminSite.password_change_done | - | - |
| `/admin/payments/subscription/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/payments/subscription/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/payments/subscription/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/payments/subscription/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/payments/subscription/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/payments/subscription/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/payments/subscription/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/payments/subscription/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/payments/subscription/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/payments/subscription/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/profiles/englishresource/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/profiles/englishresource/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/profiles/englishresource/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/profiles/englishresource/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/profiles/englishresource/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/profiles/englishresource/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/profiles/englishresource/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/profiles/englishresource/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/profiles/englishresource/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/profiles/englishresource/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/r/<int:content_type_id>/<path:object_id>/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.contenttypes.views.shortcut | - | - |
| `/admin/social_django/association/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/social_django/association/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/social_django/association/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/social_django/association/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/social_django/association/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/social_django/association/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/social_django/association/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/social_django/association/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/social_django/association/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/social_django/association/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/social_django/nonce/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/social_django/nonce/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/social_django/nonce/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/social_django/nonce/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/social_django/nonce/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/social_django/nonce/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/social_django/nonce/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/social_django/nonce/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/social_django/nonce/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/social_django/nonce/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/social_django/usersocialauth/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/social_django/usersocialauth/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/social_django/usersocialauth/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/social_django/usersocialauth/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/social_django/usersocialauth/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/social_django/usersocialauth/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/social_django/usersocialauth/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/social_django/usersocialauth/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/social_django/usersocialauth/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/social_django/usersocialauth/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/token_blacklist/blacklistedtoken/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/token_blacklist/blacklistedtoken/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/token_blacklist/blacklistedtoken/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/token_blacklist/blacklistedtoken/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/token_blacklist/blacklistedtoken/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/token_blacklist/blacklistedtoken/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/token_blacklist/blacklistedtoken/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/token_blacklist/blacklistedtoken/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/token_blacklist/blacklistedtoken/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/token_blacklist/blacklistedtoken/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/token_blacklist/outstandingtoken/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/token_blacklist/outstandingtoken/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/token_blacklist/outstandingtoken/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/token_blacklist/outstandingtoken/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/token_blacklist/outstandingtoken/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/token_blacklist/outstandingtoken/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/token_blacklist/outstandingtoken/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/token_blacklist/outstandingtoken/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/token_blacklist/outstandingtoken/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/token_blacklist/outstandingtoken/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/tracks/careertrack/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/tracks/careertrack/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/tracks/careertrack/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/tracks/careertrack/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/tracks/careertrack/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/tracks/careertrack/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/tracks/careertrack/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/tracks/careertrack/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/tracks/careertrack/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/tracks/careertrack/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/tracks/trackcourse/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/tracks/trackcourse/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/tracks/trackcourse/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/tracks/trackcourse/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/tracks/trackcourse/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/tracks/trackcourse/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/tracks/trackcourse/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/tracks/trackcourse/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/tracks/trackcourse/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/tracks/trackcourse/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/tracks/usertrackenrollment/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/tracks/usertrackenrollment/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/tracks/usertrackenrollment/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/tracks/usertrackenrollment/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/tracks/usertrackenrollment/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/tracks/usertrackenrollment/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/tracks/usertrackenrollment/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/tracks/usertrackenrollment/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/tracks/usertrackenrollment/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/tracks/usertrackenrollment/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/users/oauthaccount/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/users/oauthaccount/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/users/oauthaccount/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/users/oauthaccount/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/users/oauthaccount/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/users/oauthaccount/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/users/oauthaccount/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/users/oauthaccount/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/users/oauthaccount/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/users/oauthaccount/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.add_view | - | - |
| `/admin/users/user/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.changelist_view | - | - |
| `/admin/users/user/<id>/password/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.auth.admin.UserAdmin.user_change_password | - | - |
| `/admin/users/user/<path:object_id>/` | DELETE | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.delete | - | - |
| `/admin/users/user/<path:object_id>/` | GET | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.get | - | - |
| `/admin/users/user/<path:object_id>/` | PATCH | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.patch | - | - |
| `/admin/users/user/<path:object_id>/` | POST | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.post | - | - |
| `/admin/users/user/<path:object_id>/` | PUT | Django admin (endpoint/model-specific) | django.views.generic.base.RedirectView.put | - | - |
| `/admin/users/user/<path:object_id>/change/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.change_view | - | - |
| `/admin/users/user/<path:object_id>/delete/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.delete_view | - | - |
| `/admin/users/user/<path:object_id>/history/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.admin.options.ModelAdmin.history_view | - | - |
| `/admin/users/user/add/` | DISPATCH | Django admin (endpoint/model-specific) | django.contrib.auth.admin.UserAdmin.add_view | - | - |
| `/api/v1/ai/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:217 | - | - |
| `/api/v1/ai/admin/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1474 | 27 | - |
| `/api/v1/ai/ask/` | POST | IsAuthenticated | backend/apps/ai_tutor/views.py:48 | - | - |
| `/api/v1/ai/audit-exports/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1275 | 6, 7 | - |
| `/api/v1/ai/audit-exports/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1275 | 6, 7 | - |
| `/api/v1/ai/bias/report/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1430 | 34 | - |
| `/api/v1/ai/cache/statistics/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1396 | 33 | - |
| `/api/v1/ai/career-advice/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:323 | - | - |
| `/api/v1/ai/career/analytics/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:419 | 4 | - |
| `/api/v1/ai/career/assessment/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:353 | 1, 2 | - |
| `/api/v1/ai/career/goals/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:330 | 1 | - |
| `/api/v1/ai/career/goals/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:330 | 1 | - |
| `/api/v1/ai/career/goals/<uuid:goal_id>/` | PATCH | IsAuthenticated | backend/apps/ai_platform/views.py:343 | 3, 4 | - |
| `/api/v1/ai/career/history/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:407 | 4 | - |
| `/api/v1/ai/career/learning-recommendations/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:386 | 5 | - |
| `/api/v1/ai/career/recruiter-summary/<uuid:candidate_id>/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:425 | - | - |
| `/api/v1/ai/career/roadmap/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:364 | 1 | - |
| `/api/v1/ai/career/skill-gap/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:375 | 1 | - |
| `/api/v1/ai/career/weekly-coaching/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:396 | 1 | - |
| `/api/v1/ai/chat/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:234 | 28, 29, 30, 32 | - |
| `/api/v1/ai/comparisons/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1262 | 6, 7 | - |
| `/api/v1/ai/comparisons/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1262 | 6, 7 | - |
| `/api/v1/ai/confidence/explain/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1452 | 34 | - |
| `/api/v1/ai/conversations/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:845 | - | - |
| `/api/v1/ai/costs/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1359 | - | - |
| `/api/v1/ai/costs/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1359 | - | - |
| `/api/v1/ai/evaluations/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1139 | - | - |
| `/api/v1/ai/evaluations/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1139 | - | - |
| `/api/v1/ai/evaluations/results/<uuid:result_id>/review/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1212 | 9 | - |
| `/api/v1/ai/evaluations/reviewer-queue/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1180 | 7 | - |
| `/api/v1/ai/evaluations/reviewer-queue/bulk-approve/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1203 | 14 | - |
| `/api/v1/ai/evaluations/reviewer-queue/bulk-assign/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1193 | - | - |
| `/api/v1/ai/evaluations/run-filtered/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1154 | 10 | - |
| `/api/v1/ai/evaluations/run/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1341 | - | - |
| `/api/v1/ai/feature-flags/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1127 | - | - |
| `/api/v1/ai/feature-flags/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1127 | - | - |
| `/api/v1/ai/feedback/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1404 | 34 | - |
| `/api/v1/ai/feedback/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1404 | 34 | - |
| `/api/v1/ai/history/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:838 | - | - |
| `/api/v1/ai/history/<uuid:lesson_id>/` | GET | IsAuthenticated | backend/apps/ai_tutor/views.py:146 | - | - |
| `/api/v1/ai/history/<uuid:lesson_id>/clear/` | DELETE | IsAuthenticated | backend/apps/ai_tutor/views.py:169 | - | - |
| `/api/v1/ai/interview/analytics/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:812 | 16 | 200 |
| `/api/v1/ai/interview/sessions/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:724 | 15, 16, 17 | 200 |
| `/api/v1/ai/interview/sessions/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:724 | 15, 16, 17 | 201 |
| `/api/v1/ai/interview/sessions/<uuid:session_id>/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:739 | 16, 18 | 200, 403 |
| `/api/v1/ai/interview/sessions/<uuid:session_id>/cancel/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:797 | - | - |
| `/api/v1/ai/interview/sessions/<uuid:session_id>/evaluate-answer/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:776 | - | - |
| `/api/v1/ai/interview/sessions/<uuid:session_id>/finish/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:804 | 17 | 200 |
| `/api/v1/ai/interview/sessions/<uuid:session_id>/next-question/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:745 | 15, 17 | 201, 403 |
| `/api/v1/ai/interview/sessions/<uuid:session_id>/pause/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:783 | - | - |
| `/api/v1/ai/interview/sessions/<uuid:session_id>/resume/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:790 | - | - |
| `/api/v1/ai/interview/sessions/<uuid:session_id>/submit-answer/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:764 | 17 | 201 |
| `/api/v1/ai/interview/templates/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:819 | 19 | 200 |
| `/api/v1/ai/interview/templates/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:819 | 19 | 201, 403 |
| `/api/v1/ai/job-matching/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:717 | - | - |
| `/api/v1/ai/jobs/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:852 | - | - |
| `/api/v1/ai/jobs/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:852 | - | - |
| `/api/v1/ai/knowledge/citations/preview/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1019 | 20 | 200 |
| `/api/v1/ai/knowledge/embedding-status/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1079 | 20 | 200 |
| `/api/v1/ai/knowledge/index-status/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1038 | 20 | 200 |
| `/api/v1/ai/knowledge/reindex/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:983 | 20 | 201 |
| `/api/v1/ai/knowledge/retrieval-evaluations/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1103 | - | - |
| `/api/v1/ai/knowledge/retrieval-evaluations/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1103 | - | - |
| `/api/v1/ai/knowledge/retrieval-evaluations/run/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1116 | - | - |
| `/api/v1/ai/knowledge/retrieval/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:997 | - | - |
| `/api/v1/ai/knowledge/search/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:962 | 20 | 200 |
| `/api/v1/ai/knowledge/vector-health/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1095 | - | - |
| `/api/v1/ai/launch-checklist/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1334 | 11 | - |
| `/api/v1/ai/learning-recommendations/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:548 | - | - |
| `/api/v1/ai/learning/analytics/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:711 | 26 | 200 |
| `/api/v1/ai/learning/availability/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:674 | 40 | 200, 401 |
| `/api/v1/ai/learning/context/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:680 | - | 200 |
| `/api/v1/ai/learning/course-tutor/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:565 | 21, 23, 41 | 503 |
| `/api/v1/ai/learning/history/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:663 | 26, 40 | 200 |
| `/api/v1/ai/learning/instructor-tools/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:640 | 22 | - |
| `/api/v1/ai/learning/lesson-summary/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:583 | 24 | - |
| `/api/v1/ai/learning/quiz-feedback/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:626 | 25 | - |
| `/api/v1/ai/learning/quiz-generation/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:606 | 22 | - |
| `/api/v1/ai/learning/records/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:695 | - | - |
| `/api/v1/ai/learning/study-plan/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:595 | 26, 42 | 201 |
| `/api/v1/ai/moderation/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:906 | 31 | - |
| `/api/v1/ai/portfolio-review/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:316 | - | - |
| `/api/v1/ai/privacy/report/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1441 | 34 | - |
| `/api/v1/ai/providers/comparison/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1389 | 33 | - |
| `/api/v1/ai/providers/status/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:888 | 31 | - |
| `/api/v1/ai/quality/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1383 | 34 | - |
| `/api/v1/ai/recruiter/analytics/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:542 | 38 | - |
| `/api/v1/ai/recruiter/candidate-analysis/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:456 | 35, 36, 39 | - |
| `/api/v1/ai/recruiter/candidate-comparison/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:481 | 38 | - |
| `/api/v1/ai/recruiter/candidate-ranking/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:469 | 37 | - |
| `/api/v1/ai/recruiter/history/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:535 | 38 | - |
| `/api/v1/ai/recruiter/interview-plan/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:510 | 38 | - |
| `/api/v1/ai/recruiter/job-analysis/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:494 | 38 | - |
| `/api/v1/ai/recruiter/pipeline-insights/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:523 | 38 | - |
| `/api/v1/ai/red-team/run/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1251 | 8, 12 | - |
| `/api/v1/ai/red-team/suites/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1238 | 7 | - |
| `/api/v1/ai/red-team/suites/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1238 | 7 | - |
| `/api/v1/ai/release-gates/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1288 | 13 | - |
| `/api/v1/ai/release-gates/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1288 | 13 | - |
| `/api/v1/ai/release-gates/<uuid:gate_id>/action/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:1313 | 13 | - |
| `/api/v1/ai/release-gates/history/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:1326 | - | - |
| `/api/v1/ai/requests/<uuid:request_id>/cancel/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:285 | - | - |
| `/api/v1/ai/resume-review/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:309 | - | - |
| `/api/v1/ai/settings/` | GET | IsAuthenticated | backend/apps/ai_platform/views.py:870 | - | - |
| `/api/v1/ai/vectors/index/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:917 | 31 | - |
| `/api/v1/ai/vectors/search/` | POST | IsAuthenticated | backend/apps/ai_platform/views.py:934 | 31 | - |
| `/api/v1/assessments/<uuid:course_id>/attempts/` | GET | IsAuthenticated | backend/apps/assessments/views.py:100 | - | - |
| `/api/v1/assessments/<uuid:course_id>/can-attempt/` | GET | IsAuthenticated | backend/apps/assessments/views.py:116 | - | - |
| `/api/v1/assessments/<uuid:course_id>/questions/` | GET | IsAuthenticated | backend/apps/assessments/views.py:39 | - | - |
| `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/` | DELETE | IsAuthenticated, IsInstructor | backend/apps/assessments/views.py:155 | - | - |
| `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/` | PATCH | IsAuthenticated, IsInstructor | backend/apps/assessments/views.py:155 | - | - |
| `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/approve/` | POST | IsAuthenticated, IsInstructor | backend/apps/assessments/views.py:186 | - | - |
| `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/structured-review/` | POST | IsAuthenticated | backend/apps/assessments/views.py:200 | - | - |
| `/api/v1/assessments/<uuid:course_id>/questions/bulk/` | POST | IsAuthenticated, IsInstructor | backend/apps/assessments/views.py:268 | - | - |
| `/api/v1/assessments/<uuid:course_id>/questions/create/` | POST | IsAuthenticated, IsInstructor | backend/apps/assessments/views.py:130 | - | - |
| `/api/v1/assessments/<uuid:course_id>/questions/reorder/` | POST | IsAuthenticated, IsInstructor | backend/apps/assessments/views.py:297 | - | - |
| `/api/v1/assessments/<uuid:course_id>/rate/` | POST | IsAuthenticated | backend/apps/assessments/views.py:228 | - | - |
| `/api/v1/assessments/<uuid:course_id>/ratings/` | GET | AllowAny | backend/apps/assessments/views.py:249 | - | - |
| `/api/v1/assessments/<uuid:course_id>/start/` | POST | IsAuthenticated | backend/apps/assessments/views.py:30 | - | - |
| `/api/v1/assessments/<uuid:course_id>/submit/` | POST | IsAuthenticated | backend/apps/assessments/views.py:72 | - | - |
| `/api/v1/auth/change-password/` | POST | IsAuthenticated | backend/apps/users/views.py:362 | 160, 161, 162 | 204, 400, 401 |
| `/api/v1/auth/forgot-password/` | POST | AllowAny | backend/apps/users/views.py:391 | - | - |
| `/api/v1/auth/google/` | POST | AllowAny | backend/apps/users/views.py:290 | 165, 166, 167, 168 | 200, 201, 400 |
| `/api/v1/auth/login/` | POST | native/custom; inspect | backend/apps/users/views.py:119 | 152, 169, 170, 171, 172, 173, 177, 181 | 200, 401 |
| `/api/v1/auth/logout/` | POST | IsAuthenticated | backend/apps/users/views.py:250 | 152, 159, 164, 174, 175, 176, 177 | 204, 400, 401, 500 |
| `/api/v1/auth/me/` | GET | IsAuthenticated | backend/apps/users/views.py:328 | 158, 159, 164, 174, 178, 179, 180 | 200, 401 |
| `/api/v1/auth/me/update/` | PATCH | IsAuthenticated | backend/apps/users/views.py:539 | - | - |
| `/api/v1/auth/privacy/` | GET | IsAuthenticated | backend/apps/users/views.py:576 | 157, 197 | - |
| `/api/v1/auth/privacy/` | PATCH | IsAuthenticated | backend/apps/users/views.py:576 | 157, 197 | - |
| `/api/v1/auth/profile/<slug:username>/` | GET | AllowAny | backend/apps/users/views.py:465 | - | - |
| `/api/v1/auth/register/` | POST | AllowAny | backend/apps/users/views.py:195 | 183, 184, 185, 186, 187, 188, 189, 190, 191, 192, 193 | 201, 400, 500 |
| `/api/v1/auth/resend-verification/` | POST | IsAuthenticated | backend/apps/users/views.py:639 | - | - |
| `/api/v1/auth/reset-password/` | POST | AllowAny | backend/apps/users/views.py:419 | - | - |
| `/api/v1/auth/token/refresh/` | POST | native/custom; inspect | backend/apps/users/views.py:163 | 163, 174, 181, 182 | 200, 401, 403 |
| `/api/v1/auth/verify-email/` | POST | AllowAny | backend/apps/users/views.py:608 | 158 | 200, 400 |
| `/api/v1/careers/portfolio/<slug:username>/` | GET | AllowAny | backend/apps/careers/views.py:240 | 63 | 200 |
| `/api/v1/careers/portfolio/<slug:username>/ai/recruiter-summary/` | GET | IsAuthenticated | backend/apps/careers/views.py:737 | 49 | - |
| `/api/v1/careers/portfolio/<slug:username>/recruiter-view/` | GET | IsAuthenticated | backend/apps/careers/views.py:275 | 58, 59, 60, 155 | - |
| `/api/v1/careers/portfolio/me/` | GET | IsAuthenticated | backend/apps/careers/views.py:79 | - | - |
| `/api/v1/careers/portfolio/me/` | PATCH | IsAuthenticated | backend/apps/careers/views.py:79 | - | - |
| `/api/v1/careers/portfolio/me/ai/analytics/` | GET | IsAuthenticated | backend/apps/careers/views.py:712 | 46 | - |
| `/api/v1/careers/portfolio/me/ai/github/` | POST | IsAuthenticated | backend/apps/careers/views.py:671 | 48 | - |
| `/api/v1/careers/portfolio/me/ai/history/` | GET | IsAuthenticated | backend/apps/careers/views.py:704 | 46 | - |
| `/api/v1/careers/portfolio/me/ai/job-match/` | POST | IsAuthenticated | backend/apps/careers/views.py:691 | 46 | - |
| `/api/v1/careers/portfolio/me/ai/project-review/` | POST | IsAuthenticated | backend/apps/careers/views.py:660 | 44, 48 | - |
| `/api/v1/careers/portfolio/me/ai/review/` | POST | IsAuthenticated | backend/apps/careers/views.py:652 | 43, 47 | - |
| `/api/v1/careers/portfolio/me/ai/review/stream/` | POST | IsAuthenticated | backend/apps/careers/views.py:719 | 45 | - |
| `/api/v1/careers/portfolio/me/ai/skills/` | POST | IsAuthenticated | backend/apps/careers/views.py:683 | 48 | - |
| `/api/v1/careers/portfolio/me/projects/` | GET | IsAuthenticated | backend/apps/careers/views.py:150 | - | - |
| `/api/v1/careers/portfolio/me/projects/` | POST | IsAuthenticated | backend/apps/careers/views.py:150 | - | - |
| `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/` | DELETE | IsAuthenticated | backend/apps/careers/views.py:172 | - | - |
| `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/` | GET | IsAuthenticated | backend/apps/careers/views.py:172 | - | - |
| `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/` | PATCH | IsAuthenticated | backend/apps/careers/views.py:172 | - | - |
| `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/` | POST | IsAuthenticated | backend/apps/careers/views.py:193 | 62 | 201, 400 |
| `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/<uuid:media_id>/` | DELETE | IsAuthenticated | backend/apps/careers/views.py:222 | - | - |
| `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/<uuid:media_id>/` | PATCH | IsAuthenticated | backend/apps/careers/views.py:222 | - | - |
| `/api/v1/careers/portfolio/me/skills/` | GET | IsAuthenticated | backend/apps/careers/views.py:97 | - | - |
| `/api/v1/careers/portfolio/me/skills/` | POST | IsAuthenticated | backend/apps/careers/views.py:97 | - | - |
| `/api/v1/careers/portfolio/me/skills/<uuid:skill_id>/` | DELETE | IsAuthenticated | backend/apps/careers/views.py:121 | - | - |
| `/api/v1/careers/portfolio/me/skills/sync/` | POST | IsAuthenticated | backend/apps/careers/views.py:131 | - | - |
| `/api/v1/careers/resume/me/` | GET | IsAuthenticated | backend/apps/careers/views.py:322 | - | - |
| `/api/v1/careers/resume/me/` | PATCH | IsAuthenticated | backend/apps/careers/views.py:322 | - | - |
| `/api/v1/careers/resume/me/generate-pdf/` | POST | IsAuthenticated | backend/apps/careers/views.py:338 | - | - |
| `/api/v1/careers/resumes/` | GET | IsAuthenticated | backend/apps/careers/views.py:384 | 61 | - |
| `/api/v1/careers/resumes/` | POST | IsAuthenticated | backend/apps/careers/views.py:384 | 61 | 201 |
| `/api/v1/careers/resumes/<uuid:resume_id>/` | GET | IsAuthenticated | backend/apps/careers/views.py:399 | 61 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/` | PATCH | IsAuthenticated | backend/apps/careers/views.py:399 | 61 | 200 |
| `/api/v1/careers/resumes/<uuid:resume_id>/ai/analytics/` | GET | IsAuthenticated | backend/apps/careers/views.py:608 | 54 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/ai/ats/` | POST | IsAuthenticated | backend/apps/careers/views.py:563 | 54, 57 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/ai/compare/` | POST | IsAuthenticated | backend/apps/careers/views.py:584 | 55 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/ai/history/` | GET | IsAuthenticated | backend/apps/careers/views.py:600 | 54 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/ai/job-match/` | POST | IsAuthenticated | backend/apps/careers/views.py:571 | 55 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/ai/recruiter-summary/` | GET | IsAuthenticated | backend/apps/careers/views.py:633 | 50 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/ai/review/` | POST | IsAuthenticated | backend/apps/careers/views.py:547 | 51, 52, 54, 56 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/ai/review/stream/` | POST | IsAuthenticated | backend/apps/careers/views.py:615 | 53 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/ai/skills/` | POST | IsAuthenticated | backend/apps/careers/views.py:555 | 57 | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/archive/` | POST | IsAuthenticated | backend/apps/careers/views.py:442 | - | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/default/` | POST | IsAuthenticated | backend/apps/careers/views.py:432 | - | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/download/` | POST | IsAuthenticated | backend/apps/careers/views.py:500 | 64, 65, 72, 109, 114, 156, 196 | 200, 403 |
| `/api/v1/careers/resumes/<uuid:resume_id>/duplicate/` | POST | IsAuthenticated | backend/apps/careers/views.py:413 | - | - |
| `/api/v1/careers/resumes/<uuid:resume_id>/files/` | POST | IsAuthenticated | backend/apps/careers/views.py:458 | 65, 66 | 201, 400 |
| `/api/v1/certificates/` | GET | IsAuthenticated | backend/apps/certificates/views.py:35 | - | - |
| `/api/v1/certificates/verify/<str:cert_number>/` | GET | AllowAny | backend/apps/certificates/views.py:51 | - | - |
| `/api/v1/community/courses/<uuid:course_id>/reviews/` | GET | AllowAny | backend/apps/community/views.py:84 | - | - |
| `/api/v1/community/courses/<uuid:course_id>/reviews/create/` | POST | IsAuthenticated | backend/apps/community/views.py:113 | - | - |
| `/api/v1/community/lessons/<uuid:lesson_id>/discussions/` | GET | AllowAny | backend/apps/community/views.py:165 | - | - |
| `/api/v1/community/lessons/<uuid:lesson_id>/discussions/create/` | POST | IsAuthenticated | backend/apps/community/views.py:183 | - | - |
| `/api/v1/community/reviews/<uuid:review_id>/helpful/` | POST | IsAuthenticated | backend/apps/community/views.py:152 | - | - |
| `/api/v1/community/threads/<uuid:thread_id>/delete/` | DELETE | IsAuthenticated | backend/apps/community/views.py:272 | - | - |
| `/api/v1/community/threads/<uuid:thread_id>/replies/` | POST | IsAuthenticated | backend/apps/community/views.py:229 | - | - |
| `/api/v1/courses/` | GET | AllowAny | backend/apps/courses/views.py:145 | 73, 78, 82, 83 | - |
| `/api/v1/courses/<slug:slug>/` | GET | AllowAny | backend/apps/courses/views.py:161 | 67, 76, 79 | 200 |
| `/api/v1/courses/<uuid:course_id>/academic-preview/` | GET | IsAuthenticated | backend/apps/courses/views.py:108 | - | 200, 403 |
| `/api/v1/courses/<uuid:course_id>/delete/` | DELETE | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:202 | - | - |
| `/api/v1/courses/<uuid:course_id>/enroll/` | POST | IsAuthenticated | backend/apps/courses/views.py:801 | 74, 77, 81, 87 | - |
| `/api/v1/courses/<uuid:course_id>/lessons/` | GET | AllowAny | backend/apps/courses/views.py:604 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/` | GET | IsAuthenticated | backend/apps/courses/views.py:621 | - | 200 |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/complete/` | POST | IsAuthenticated | backend/apps/courses/views.py:851 | 75 | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/confirm-upload/` | POST | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:780 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/progress/` | POST | IsAuthenticated | backend/apps/courses/views.py:826 | 88, 89 | 403 |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/review/` | POST | IsAuthenticated | backend/apps/courses/views.py:722 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/structured-review/` | POST | IsAuthenticated | backend/apps/courses/views.py:742 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/update/` | PATCH | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:647 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/upload-url/` | POST | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:763 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/` | GET | IsAuthenticated | backend/apps/courses/views.py:660 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/` | POST | IsAuthenticated | backend/apps/courses/views.py:660 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/<uuid:version_id>/rollback/` | POST | IsAuthenticated | backend/apps/courses/views.py:686 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/compare/` | POST | IsAuthenticated | backend/apps/courses/views.py:700 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/create/` | POST | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:632 | - | - |
| `/api/v1/courses/<uuid:course_id>/lessons/reorder/` | POST | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:875 | - | - |
| `/api/v1/courses/<uuid:course_id>/participation/` | GET | IsAuthenticated | backend/apps/courses/views.py:96 | - | 200 |
| `/api/v1/courses/<uuid:course_id>/progress/` | GET | IsAuthenticated | backend/apps/courses/views.py:863 | - | - |
| `/api/v1/courses/<uuid:course_id>/project/` | GET | IsAuthenticated | backend/apps/courses/views.py:451 | - | - |
| `/api/v1/courses/<uuid:course_id>/project/` | POST | IsAuthenticated | backend/apps/courses/views.py:451 | - | - |
| `/api/v1/courses/<uuid:course_id>/project/review/` | POST | IsAuthenticated | backend/apps/courses/views.py:473 | - | - |
| `/api/v1/courses/<uuid:course_id>/project/structured-review/` | POST | IsAuthenticated | backend/apps/courses/views.py:491 | - | - |
| `/api/v1/courses/<uuid:course_id>/publish-blockers/` | GET | IsAuthenticated | backend/apps/courses/views.py:385 | - | - |
| `/api/v1/courses/<uuid:course_id>/publish/` | POST | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:194 | - | - |
| `/api/v1/courses/<uuid:course_id>/quality/` | GET | IsAuthenticated | backend/apps/courses/views.py:374 | - | - |
| `/api/v1/courses/<uuid:course_id>/reviews/` | GET | IsAuthenticated | backend/apps/courses/views.py:401 | - | - |
| `/api/v1/courses/<uuid:course_id>/reviews/decision/` | POST | IsAuthenticated | backend/apps/courses/views.py:433 | - | - |
| `/api/v1/courses/<uuid:course_id>/reviews/submit/` | POST | IsAuthenticated | backend/apps/courses/views.py:417 | - | - |
| `/api/v1/courses/<uuid:course_id>/update/` | PATCH | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:182 | - | - |
| `/api/v1/courses/academic-audit/` | GET | IsAuthenticated | backend/apps/courses/views.py:251 | - | - |
| `/api/v1/courses/author-analytics/` | GET | IsAuthenticated | backend/apps/courses/views.py:220 | - | - |
| `/api/v1/courses/create/` | POST | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:170 | 80, 85, 86 | - |
| `/api/v1/courses/enrollments/` | GET | IsAuthenticated | backend/apps/courses/views.py:809 | 81, 84 | - |
| `/api/v1/courses/lessons/<uuid:lesson_id>/` | PATCH | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:894 | - | - |
| `/api/v1/courses/mine/` | GET | IsAuthenticated, IsInstructor | backend/apps/courses/views.py:210 | - | - |
| `/api/v1/courses/quality-dashboard/` | GET | IsAuthenticated | backend/apps/courses/views.py:227 | - | - |
| `/api/v1/courses/resources/` | GET | IsAuthenticated | backend/apps/courses/views.py:513 | - | - |
| `/api/v1/courses/resources/` | POST | IsAuthenticated | backend/apps/courses/views.py:513 | - | - |
| `/api/v1/courses/resources/<uuid:resource_id>/download/` | GET | IsAuthenticated | backend/apps/courses/views.py:594 | - | - |
| `/api/v1/courses/resources/<uuid:resource_id>/review/` | POST | IsAuthenticated | backend/apps/courses/views.py:558 | - | - |
| `/api/v1/courses/resources/<uuid:resource_id>/scan/` | POST | IsAuthenticated | backend/apps/courses/views.py:575 | - | - |
| `/api/v1/courses/resources/upload-url/` | POST | IsAuthenticated | backend/apps/courses/views.py:529 | - | - |
| `/api/v1/courses/reviewer/assignments/<uuid:assignment_id>/reassign/` | POST | IsAuthenticated | backend/apps/courses/views.py:335 | - | - |
| `/api/v1/courses/reviewer/assignments/<uuid:assignment_id>/response/` | POST | IsAuthenticated | backend/apps/courses/views.py:357 | - | - |
| `/api/v1/courses/reviewer/dashboard/` | GET | IsAuthenticated | backend/apps/courses/views.py:234 | - | - |
| `/api/v1/courses/reviewer/queue/` | GET | IsAuthenticated | backend/apps/courses/views.py:304 | - | - |
| `/api/v1/courses/reviewer/queue/` | POST | IsAuthenticated | backend/apps/courses/views.py:304 | - | - |
| `/api/v1/courses/webhooks/mediaconvert/` | POST | AllowAny | backend/apps/courses/views.py:917 | - | - |
| `/api/v1/english/^.*$` | DISPATCH | AllowAny | apps.profiles.english_urls.View.as_view.<locals>.view | - | - |
| `/api/v1/english/^study/development/(?P<action>targets\|replace\|personal\|import\|begin-recall\|follow)/$` | POST | IsAuthenticated | backend/apps/profiles/advanced_study.py:221 | - | - |
| `/api/v1/english/^study/development/week/(?P<kind>days\|activities\|reviews)/$` | GET | IsAuthenticated | backend/apps/profiles/study_week.py:48 | - | - |
| `/api/v1/english/classroom/document-store/` | DISPATCH | native/custom; inspect | backend/apps/profiles/notebook.py:86 | - | 200, 401, 403, 404, 409, 413, 423 |
| `/api/v1/english/classroom/media-gate/` | DISPATCH | native/custom; inspect | backend/apps/profiles/classroom.py:319 | - | 200, 403, 404 |
| `/api/v1/english/dashboard/` | GET | IsAuthenticated | backend/apps/profiles/learning_progress.py:216 | - | 200, 401 |
| `/api/v1/english/display-currency/` | GET | IsAuthenticated | backend/apps/profiles/english_offers.py:353 | - | - |
| `/api/v1/english/display-currency/` | PUT | IsAuthenticated | backend/apps/profiles/english_offers.py:357 | - | - |
| `/api/v1/english/lessons/` | GET | IsAuthenticated | backend/apps/profiles/lesson_management.py:169 | - | 200, 401 |
| `/api/v1/english/lessons/<uuid:pk>/` | GET | IsAuthenticated | backend/apps/profiles/lesson_management.py:169 | - | 200, 404 |
| `/api/v1/english/lessons/<uuid:pk>/actions/` | POST | IsAuthenticated | backend/apps/profiles/lesson_management.py:394 | - | 200, 400, 403, 404, 409, 500 |
| `/api/v1/english/lessons/<uuid:pk>/attendance/` | GET | IsAuthenticated | backend/apps/profiles/attendance.py:216 | - | 200, 401, 404 |
| `/api/v1/english/lessons/<uuid:pk>/attendance/` | POST | IsAuthenticated | backend/apps/profiles/attendance.py:220 | - | 200, 400, 403, 404, 409 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/` | POST | IsAuthenticated | backend/apps/profiles/classroom.py:188 | - | 200, 401, 403, 404 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/<slug:operation>/` | GET | IsAuthenticated | backend/apps/profiles/classroom.py:241 | - | 200, 401, 403, 404 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/<slug:operation>/` | POST | IsAuthenticated | backend/apps/profiles/classroom.py:254 | - | 200, 204, 400, 401, 403, 404 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/activities/` | GET | IsAuthenticated | backend/apps/profiles/classroom_activities.py:143 | - | 200 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/activities/` | POST | IsAuthenticated | backend/apps/profiles/classroom_activities.py:147 | - | 200, 201 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/` | GET | IsAuthenticated | backend/apps/profiles/classroom_chat.py:77 | - | 200 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/` | POST | IsAuthenticated | backend/apps/profiles/classroom_chat.py:80 | - | 200, 201, 400 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/uploads/` | POST | IsAuthenticated | backend/apps/profiles/lesson_files.py:117 | - | 200, 201, 400, 403, 404 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/uploads/<uuid:client_id>/` | DELETE | IsAuthenticated | backend/apps/profiles/lesson_files.py:147 | - | 204 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/document/` | POST | IsAuthenticated | backend/apps/profiles/notebook.py:65 | - | 200, 401, 403, 404 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/extensions/` | POST | IsAuthenticated | backend/apps/profiles/lesson_extensions.py:86 | - | 200, 400, 401, 403, 404, 409 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/extensions/<uuid:proposal_id>/decision/` | POST | IsAuthenticated | backend/apps/profiles/lesson_extensions.py:86 | - | 200, 403, 409 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/interactions/` | POST | IsAuthenticated | backend/apps/profiles/classroom_interactions.py:50 | - | 200 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/pages/` | GET | IsAuthenticated | backend/apps/profiles/teaching_workspace.py:87 | - | 200, 401, 403, 404 |
| `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/pages/` | POST | IsAuthenticated | backend/apps/profiles/teaching_workspace.py:93 | - | 200, 400, 403, 404, 409, 500 |
| `/api/v1/english/lessons/<uuid:pk>/factual-report/` | GET | IsAuthenticated | backend/apps/profiles/lesson_reports.py:46 | - | - |
| `/api/v1/english/lessons/<uuid:pk>/feedback/` | GET | IsAuthenticated | backend/apps/profiles/lesson_reports.py:177 | - | 200 |
| `/api/v1/english/lessons/<uuid:pk>/feedback/` | POST | IsAuthenticated | backend/apps/profiles/lesson_reports.py:181 | - | - |
| `/api/v1/english/lessons/<uuid:pk>/feedback/<uuid:revision>/viewed/` | POST | IsAuthenticated | backend/apps/profiles/lesson_reports.py:164 | - | 200 |
| `/api/v1/english/lessons/<uuid:pk>/homework/` | GET | IsAuthenticated | backend/apps/profiles/homework.py:95 | - | 200 |
| `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/` | GET | IsAuthenticated | backend/apps/profiles/homework.py:108 | - | 200, 404 |
| `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/` | POST | IsAuthenticated | backend/apps/profiles/homework.py:112 | - | 200, 400, 403, 409 |
| `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/files/<uuid:file_id>/` | GET | IsAuthenticated | backend/apps/profiles/homework_files.py:68 | - | 200, 404 |
| `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/uploads/` | POST | IsAuthenticated | backend/apps/profiles/homework_files.py:29 | - | 200, 400, 403 |
| `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/uploads/<uuid:key>/` | DELETE | IsAuthenticated | backend/apps/profiles/homework_files.py:56 | - | - |
| `/api/v1/english/lessons/<uuid:pk>/materials/` | GET | IsAuthenticated | backend/apps/profiles/notebook.py:36 | - | 200, 401, 404 |
| `/api/v1/english/lessons/<uuid:pk>/materials/<uuid:room_id>/activities/` | GET | IsAuthenticated | backend/apps/profiles/classroom_activities.py:90 | - | - |
| `/api/v1/english/lessons/<uuid:pk>/materials/<uuid:room_id>/chat/` | GET | IsAuthenticated | backend/apps/profiles/classroom_chat.py:60 | - | - |
| `/api/v1/english/lessons/<uuid:pk>/materials/<uuid:room_id>/files/<uuid:file_id>/` | GET | IsAuthenticated | backend/apps/profiles/lesson_files.py:177 | - | 200, 404 |
| `/api/v1/english/lessons/<uuid:pk>/preparation/` | GET | IsAuthenticated | backend/apps/profiles/preparation.py:28 | - | 200, 401, 403, 404 |
| `/api/v1/english/lessons/<uuid:pk>/preparation/` | PUT | IsAuthenticated | backend/apps/profiles/preparation.py:33 | - | 200, 400, 401, 403, 404, 409, 500 |
| `/api/v1/english/messages/` | GET | IsAuthenticated | backend/apps/profiles/english_chat.py:77 | - | 200 |
| `/api/v1/english/messages/<uuid:pk>/` | GET | IsAuthenticated | backend/apps/profiles/english_chat.py:112 | - | 200, 400, 401, 403, 404 |
| `/api/v1/english/messages/<uuid:pk>/` | POST | IsAuthenticated | backend/apps/profiles/english_chat.py:127 | - | 200, 201, 400, 403, 404, 409, 429 |
| `/api/v1/english/messages/<uuid:pk>/read/` | POST | IsAuthenticated | backend/apps/profiles/english_chat.py:153 | - | 200, 403, 404 |
| `/api/v1/english/messages/availability/` | GET | AllowAny | backend/apps/profiles/english_chat.py:27 | - | 200 |
| `/api/v1/english/options/` | GET | AllowAny | backend/apps/profiles/english_offers.py:285 | - | 200 |
| `/api/v1/english/placement/attempts/` | GET | IsAuthenticated | backend/apps/assessments/english_placement.py:244 | - | - |
| `/api/v1/english/placement/attempts/` | POST | IsAuthenticated | backend/apps/assessments/english_placement.py:250 | - | - |
| `/api/v1/english/placement/attempts/<uuid:pk>/` | GET | IsAuthenticated | backend/apps/assessments/english_placement.py:244 | - | - |
| `/api/v1/english/placement/attempts/<uuid:pk>/submit/` | POST | IsAuthenticated | backend/apps/assessments/english_placement.py:271 | - | - |
| `/api/v1/english/progress/` | GET | IsAuthenticated | backend/apps/profiles/learning_progress.py:122 | - | 200, 401, 403 |
| `/api/v1/english/reviews/forms/` | GET | IsAuthenticated | backend/apps/assessments/english_placement.py:119 | - | - |
| `/api/v1/english/reviews/forms/` | POST | IsAuthenticated | backend/apps/assessments/english_placement.py:131 | - | - |
| `/api/v1/english/reviews/forms/<uuid:pk>/` | DELETE | IsAuthenticated | backend/apps/assessments/english_placement.py:205 | - | - |
| `/api/v1/english/reviews/forms/<uuid:pk>/` | GET | IsAuthenticated | backend/apps/assessments/english_placement.py:119 | - | - |
| `/api/v1/english/reviews/forms/<uuid:pk>/` | POST | IsAuthenticated | backend/apps/assessments/english_placement.py:131 | - | - |
| `/api/v1/english/reviews/forms/<uuid:pk>/` | PUT | IsAuthenticated | backend/apps/assessments/english_placement.py:182 | - | - |
| `/api/v1/english/reviews/offers/` | GET | IsAuthenticated | backend/apps/profiles/english_offers.py:439 | - | - |
| `/api/v1/english/reviews/offers/<uuid:pk>/` | POST | IsAuthenticated | backend/apps/profiles/english_offers.py:448 | - | 200, 403, 409 |
| `/api/v1/english/reviews/teacher-cancellations/<uuid:teacher_id>/` | GET | IsAuthenticated | backend/apps/profiles/lesson_management.py:401 | - | 200, 403 |
| `/api/v1/english/study/academic/desk/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:284 | - | 403 |
| `/api/v1/english/study/academic/desk/` | POST | IsAuthenticated | backend/apps/profiles/academics.py:291 | - | 201 |
| `/api/v1/english/study/academic/desk/<uuid:pk>/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:284 | - | 403, 404 |
| `/api/v1/english/study/academic/desk/<uuid:pk>/` | POST | IsAuthenticated | backend/apps/profiles/academics.py:291 | - | 200, 400, 403, 409, 500 |
| `/api/v1/english/study/academic/desk/<uuid:pk>/editions/<int:number>/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:360 | - | 200, 403 |
| `/api/v1/english/study/academic/library/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:395 | - | 200, 401 |
| `/api/v1/english/study/academic/library/<uuid:pk>/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:395 | - | 200, 404 |
| `/api/v1/english/study/academic/library/<uuid:pk>/file/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:465 | - | 200, 404 |
| `/api/v1/english/study/academic/library/<uuid:pk>/teaching-source/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:454 | - | 200, 403 |
| `/api/v1/english/study/academic/options/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:344 | - | - |
| `/api/v1/english/study/academic/taxonomy/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:379 | - | - |
| `/api/v1/english/study/attempts/` | GET | IsAuthenticated | backend/apps/profiles/english_study.py:100 | - | - |
| `/api/v1/english/study/attempts/<uuid:pk>/` | GET | IsAuthenticated | backend/apps/profiles/english_study.py:100 | - | 200, 404 |
| `/api/v1/english/study/attempts/<uuid:pk>/` | PUT | IsAuthenticated | backend/apps/profiles/english_study.py:120 | - | 200 |
| `/api/v1/english/study/attempts/<uuid:pk>/audio/` | GET | IsAuthenticated | backend/apps/profiles/academics.py:159 | - | 200, 404 |
| `/api/v1/english/study/courses/` | GET | AllowAny | backend/apps/profiles/english_study.py:60 | - | - |
| `/api/v1/english/study/development/` | GET | IsAuthenticated | backend/apps/profiles/advanced_study.py:144 | - | 200 |
| `/api/v1/english/study/development/words/` | GET | IsAuthenticated | backend/apps/profiles/advanced_study.py:115 | - | - |
| `/api/v1/english/study/development/words/<uuid:pk>/recall/` | POST | IsAuthenticated | backend/apps/profiles/advanced_study.py:294 | - | - |
| `/api/v1/english/study/plan/` | GET | IsAuthenticated | backend/apps/profiles/english_plan.py:107 | - | 200 |
| `/api/v1/english/study/plan/` | POST | IsAuthenticated | backend/apps/profiles/english_plan.py:110 | - | - |
| `/api/v1/english/study/practice/` | GET | AllowAny | backend/apps/profiles/english_study.py:60 | - | - |
| `/api/v1/english/study/practice/<uuid:resource>/start/` | GET | IsAuthenticated | backend/apps/profiles/english_study.py:100 | - | - |
| `/api/v1/english/study/practice/<uuid:resource>/start/` | POST | IsAuthenticated | backend/apps/profiles/english_study.py:109 | - | 200, 404 |
| `/api/v1/english/study/professions/` | GET | AllowAny | backend/apps/profiles/professional.py:126 | - | 200 |
| `/api/v1/english/study/professions/<uuid:pk>/` | GET | AllowAny | backend/apps/profiles/professional.py:126 | - | 200, 404 |
| `/api/v1/english/study/professions/manage/` | GET | IsAuthenticated | backend/apps/profiles/professional.py:72 | - | - |
| `/api/v1/english/study/professions/manage/` | POST | IsAuthenticated | backend/apps/profiles/professional.py:77 | - | 201, 400, 401, 403 |
| `/api/v1/english/study/professions/manage/<uuid:pk>/` | POST | IsAuthenticated | backend/apps/profiles/professional.py:77 | - | 200, 400, 403, 409 |
| `/api/v1/english/study/reviews/` | GET | IsAuthenticated | backend/apps/profiles/teacher_ratings.py:82 | - | - |
| `/api/v1/english/study/reviews/<uuid:pk>/` | POST | IsAuthenticated | backend/apps/profiles/teacher_ratings.py:117 | - | - |
| `/api/v1/english/study/reviews/booking/<uuid:booking>/` | PUT | IsAuthenticated | backend/apps/profiles/teacher_ratings.py:102 | - | - |
| `/api/v1/english/study/reviews/moderation/` | GET | IsAuthenticated | backend/apps/profiles/teacher_ratings.py:82 | - | - |
| `/api/v1/english/teachers/` | GET | AllowAny | backend/apps/profiles/english_offers.py:305 | - | 200, 400 |
| `/api/v1/english/teachers/<uuid:pk>/` | GET | AllowAny | backend/apps/profiles/english_offers.py:305 | - | 200, 404 |
| `/api/v1/english/teachers/<uuid:pk>/availability/` | GET | AllowAny | backend/apps/profiles/public_calendar.py:35 | - | - |
| `/api/v1/english/teachers/<uuid:pk>/conversation/` | POST | IsAuthenticated | backend/apps/profiles/english_chat.py:67 | - | 200, 201, 403, 404, 429 |
| `/api/v1/english/teachers/<uuid:pk>/reviews/` | GET | AllowAny | backend/apps/profiles/teacher_ratings.py:45 | - | - |
| `/api/v1/english/teaching-calendar/` | GET | IsAuthenticated | backend/apps/profiles/calendar_api.py:126 | - | 200, 401, 403 |
| `/api/v1/english/teaching-calendar/` | PUT | IsAuthenticated | backend/apps/profiles/calendar_api.py:131 | - | 200, 400, 409 |
| `/api/v1/english/teaching-calendar/preview/` | GET | IsAuthenticated | backend/apps/profiles/calendar_api.py:162 | - | 200, 400, 401, 403 |
| `/api/v1/english/teaching-offer/` | GET | IsAuthenticated | backend/apps/profiles/english_offers.py:366 | - | 200, 401 |
| `/api/v1/english/teaching-offer/` | PUT | IsAuthenticated | backend/apps/profiles/english_offers.py:371 | - | 200, 400, 403, 409 |
| `/api/v1/english/teaching-offer/publish/` | POST | IsAuthenticated | backend/apps/profiles/english_offers.py:413 | - | 200, 403, 409 |
| `/api/v1/english/trial-bookings/requests/<uuid:key>/` | GET | IsAuthenticated | backend/apps/profiles/trial_booking.py:196 | - | - |
| `/api/v1/english/trial-bookings/requests/<uuid:key>/` | POST | IsAuthenticated | backend/apps/profiles/trial_booking.py:203 | - | 201 |
| `/api/v1/geo/bootstrap/` | GET | AllowAny | backend/apps/geo/views.py:152 | - | - |
| `/api/v1/geo/countries/` | GET | AllowAny | backend/apps/geo/views.py:44 | - | - |
| `/api/v1/geo/countries/<str:code>/` | GET | AllowAny | backend/apps/geo/views.py:70 | - | - |
| `/api/v1/geo/countries/<str:code>/settings/` | GET | AllowAny | backend/apps/geo/views.py:83 | - | - |
| `/api/v1/geo/currencies/` | GET | AllowAny | backend/apps/geo/views.py:95 | - | - |
| `/api/v1/geo/currencies/<str:code>/` | GET | AllowAny | backend/apps/geo/views.py:104 | - | - |
| `/api/v1/geo/languages/` | GET | AllowAny | backend/apps/geo/views.py:115 | - | - |
| `/api/v1/geo/markets/` | GET | AllowAny | backend/apps/geo/views.py:24 | - | - |
| `/api/v1/geo/markets/<str:code>/` | GET | AllowAny | backend/apps/geo/views.py:33 | - | - |
| `/api/v1/geo/rates/<str:from_code>/<str:to_code>/` | GET | AllowAny | backend/apps/geo/views.py:137 | - | - |
| `/api/v1/geo/rates/update/` | POST | IsAuthenticated | backend/apps/geo/views.py:180 | 71 | - |
| `/api/v1/health/` | GET | AllowAny | backend/common/health.py:194 | - | - |
| `/api/v1/health/live/` | GET | AllowAny | backend/common/health.py:210 | - | - |
| `/api/v1/health/ops/` | GET | IsAdminUser | backend/common/health.py:217 | - | - |
| `/api/v1/health/ready/` | GET | AllowAny | backend/common/health.py:201 | - | - |
| `/api/v1/jobs/` | GET | AllowAny | backend/apps/jobs/views.py:609 | 101 | 200 |
| `/api/v1/jobs/<uuid:job_id>/` | GET | AllowAny | backend/apps/jobs/views.py:627 | 101, 228 | 200 |
| `/api/v1/jobs/<uuid:job_id>/apply/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1043 | 93, 105, 107 | 201, 400 |
| `/api/v1/jobs/<uuid:job_id>/draft/` | POST | IsAuthenticated | backend/apps/jobs/views.py:733 | 103 | 201 |
| `/api/v1/jobs/<uuid:job_id>/preview/` | POST | IsAuthenticated | backend/apps/jobs/views.py:760 | 106 | 200 |
| `/api/v1/jobs/<uuid:job_id>/recommended-click/` | POST | IsAuthenticated | backend/apps/jobs/views.py:911 | - | - |
| `/api/v1/jobs/applications/<uuid:application_id>/withdraw/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1242 | 93, 103 | 200 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/` | GET | IsAuthenticated | backend/apps/jobs/views.py:949 | 90, 91, 92 | 200 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/` | POST | IsAuthenticated | backend/apps/jobs/views.py:949 | 90, 91, 92 | 201, 403 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/` | PATCH | IsAuthenticated | backend/apps/jobs/views.py:983 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/archive/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1024 | 90 | 200 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/publish/` | POST | IsAuthenticated | backend/apps/jobs/views.py:996 | 90 | 200 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/questions/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1193 | 111 | 200 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/questions/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1193 | 111 | 201, 403 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/questions/<uuid:question_id>/` | DELETE | IsAuthenticated | backend/apps/jobs/views.py:1208 | 111 | 200 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/questions/<uuid:question_id>/` | PATCH | IsAuthenticated | backend/apps/jobs/views.py:1208 | 111 | 200 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1147 | 96, 227 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/assign/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1308 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/notes/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1333 | 97 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/notes/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1333 | 97 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/stage/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1226 | 97 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/timeline/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1137 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-archive/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1273 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-reject/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1288 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-stage/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1250 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/candidates/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1354 | 94, 153, 154, 194, 222 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/candidates/<uuid:candidate_id>/unlock/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1468 | 98 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/dashboard/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1089 | 99, 230 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1563 | 95, 108 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1563 | 95, 108 | 201 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/` | PATCH | IsAuthenticated | backend/apps/jobs/views.py:1588 | 95, 108 | 200 |
| `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/feedback/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1635 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/scorecard/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1653 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/pipeline/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1096 | 100 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1515 | 94 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1515 | 94 | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/<uuid:candidate_id>/` | DELETE | IsAuthenticated | backend/apps/jobs/views.py:1539 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/talent-pools/` | GET | IsAuthenticated | backend/apps/jobs/views.py:1547 | - | - |
| `/api/v1/jobs/organizations/<uuid:organization_id>/talent-pools/` | POST | IsAuthenticated | backend/apps/jobs/views.py:1547 | - | - |
| `/api/v1/jobs/recruit/` | POST | AllowAny | backend/apps/jobs/views.py:919 | - | - |
| `/api/v1/jobs/student/alerts/` | GET | IsAuthenticated | backend/apps/jobs/views.py:899 | - | - |
| `/api/v1/jobs/student/alerts/` | POST | IsAuthenticated | backend/apps/jobs/views.py:899 | - | - |
| `/api/v1/jobs/student/applications/` | GET | IsAuthenticated | backend/apps/jobs/views.py:711 | - | 200, 401 |
| `/api/v1/jobs/student/applications/<uuid:application_id>/` | GET | IsAuthenticated | backend/apps/jobs/views.py:718 | 113 | 404 |
| `/api/v1/jobs/student/applications/<uuid:application_id>/submit/` | POST | IsAuthenticated | backend/apps/jobs/views.py:814 | 103 | 200 |
| `/api/v1/jobs/student/collections/` | GET | IsAuthenticated | backend/apps/jobs/views.py:845 | 102 | - |
| `/api/v1/jobs/student/collections/` | POST | IsAuthenticated | backend/apps/jobs/views.py:845 | 102 | 201 |
| `/api/v1/jobs/student/dashboard/` | GET | IsAuthenticated | backend/apps/jobs/views.py:648 | 104, 110, 112, 231 | 200 |
| `/api/v1/jobs/student/recently-viewed/` | GET | IsAuthenticated | backend/apps/jobs/views.py:892 | - | - |
| `/api/v1/jobs/student/saved/` | GET | IsAuthenticated | backend/apps/jobs/views.py:860 | 102 | - |
| `/api/v1/jobs/student/saved/` | POST | IsAuthenticated | backend/apps/jobs/views.py:860 | 102 | 201 |
| `/api/v1/jobs/student/saved/<uuid:job_id>/` | DELETE | IsAuthenticated | backend/apps/jobs/views.py:885 | 102 | 200 |
| `/api/v1/notifications/` | GET | IsAuthenticated | backend/apps/notifications/views.py:122 | - | 200, 401 |
| `/api/v1/notifications/<uuid:notification_id>/read/` | POST | IsAuthenticated | backend/apps/notifications/views.py:413 | 113 | 404 |
| `/api/v1/notifications/delivery-history/` | GET | IsAuthenticated | backend/apps/notifications/views.py:199 | 115, 229 | 200 |
| `/api/v1/notifications/email/provider-webhook/` | POST | AllowAny | backend/apps/notifications/views.py:290 | 221, 223, 224, 225, 226, 232, 233, 234 | - |
| `/api/v1/notifications/preferences/` | GET | IsAuthenticated | backend/apps/notifications/views.py:146 | 116, 195, 197 | - |
| `/api/v1/notifications/preferences/` | PATCH | IsAuthenticated | backend/apps/notifications/views.py:146 | 116, 195, 197 | 200 |
| `/api/v1/notifications/read-all/` | POST | IsAuthenticated | backend/apps/notifications/views.py:428 | - | - |
| `/api/v1/notifications/resubscribe/` | POST | IsAuthenticated | backend/apps/notifications/views.py:349 | - | - |
| `/api/v1/notifications/unsubscribe/` | POST | IsAuthenticated | backend/apps/notifications/views.py:317 | 117 | 200 |
| `/api/v1/notifications/unsubscribe/<str:token>/` | POST | AllowAny | backend/apps/notifications/views.py:381 | - | - |
| `/api/v1/organizations/` | GET | IsAuthenticated | backend/apps/organizations/views.py:127 | 146 | - |
| `/api/v1/organizations/` | POST | IsAuthenticated | backend/apps/organizations/views.py:127 | 146 | - |
| `/api/v1/organizations/<uuid:organization_id>/` | GET | IsAuthenticated | backend/apps/organizations/views.py:149 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/analytics/` | GET | IsAuthenticated | backend/apps/organizations/views.py:848 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/audit/` | GET | IsAuthenticated | backend/apps/organizations/views.py:378 | 118, 124 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/branding/` | GET | IsAuthenticated | backend/apps/organizations/views.py:426 | 125, 141 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/branding/` | PATCH | IsAuthenticated | backend/apps/organizations/views.py:426 | 125, 141 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/branding/upload/` | POST | IsAuthenticated | backend/apps/organizations/views.py:446 | 120 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/` | GET | IsAuthenticated | backend/apps/organizations/views.py:625 | 143 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/` | POST | IsAuthenticated | backend/apps/organizations/views.py:625 | 143 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/` | DELETE | IsAuthenticated | backend/apps/organizations/views.py:638 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/` | GET | IsAuthenticated | backend/apps/organizations/views.py:638 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/` | PATCH | IsAuthenticated | backend/apps/organizations/views.py:638 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/members/` | POST | IsAuthenticated | backend/apps/organizations/views.py:663 | 143 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/dashboard/` | GET | IsAuthenticated | backend/apps/organizations/views.py:270 | 126, 127, 141 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/` | GET | IsAuthenticated | backend/apps/organizations/views.py:482 | 123 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/` | POST | IsAuthenticated | backend/apps/organizations/views.py:482 | 123 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/` | DELETE | IsAuthenticated | backend/apps/organizations/views.py:502 | 142 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/` | GET | IsAuthenticated | backend/apps/organizations/views.py:502 | 142 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/` | PATCH | IsAuthenticated | backend/apps/organizations/views.py:502 | 142 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/members/` | POST | IsAuthenticated | backend/apps/organizations/views.py:533 | 123 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/exports/` | GET | IsAuthenticated | backend/apps/organizations/views.py:752 | 119, 121, 133, 138 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/exports/` | POST | IsAuthenticated | backend/apps/organizations/views.py:752 | 119, 121, 133, 138 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/exports/<uuid:export_id>/` | DELETE | IsAuthenticated | backend/apps/organizations/views.py:791 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/exports/<uuid:export_id>/download/` | GET | IsAuthenticated | backend/apps/organizations/views.py:774 | 132, 138, 144 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/imports/` | POST | IsAuthenticated | backend/apps/organizations/views.py:687 | 121, 136, 137, 140 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/imports/<uuid:import_id>/<str:file_kind>/download/` | GET | IsAuthenticated | backend/apps/organizations/views.py:713 | 135 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/imports/jobs/` | GET | IsAuthenticated | backend/apps/organizations/views.py:705 | 134 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/imports/template/` | GET | IsAuthenticated | backend/apps/organizations/views.py:737 | 122 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/lifecycle/` | POST | IsAuthenticated | backend/apps/organizations/views.py:331 | 139 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/policies/` | GET | IsAuthenticated | backend/apps/organizations/views.py:462 | 128, 133 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/policies/` | PATCH | IsAuthenticated | backend/apps/organizations/views.py:462 | 128, 133 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/reports/` | GET | IsAuthenticated | backend/apps/organizations/views.py:803 | 129, 130, 144 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/reports/` | POST | IsAuthenticated | backend/apps/organizations/views.py:803 | 129, 130, 144 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/roles/` | GET | IsAuthenticated | backend/apps/organizations/views.py:350 | 131 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/roles/` | POST | IsAuthenticated | backend/apps/organizations/views.py:350 | 131 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/settings/` | GET | IsAuthenticated | backend/apps/organizations/views.py:296 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/settings/` | PATCH | IsAuthenticated | backend/apps/organizations/views.py:296 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/` | GET | IsAuthenticated | backend/apps/organizations/views.py:557 | 143 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/` | POST | IsAuthenticated | backend/apps/organizations/views.py:557 | 143 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/` | DELETE | IsAuthenticated | backend/apps/organizations/views.py:573 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/` | GET | IsAuthenticated | backend/apps/organizations/views.py:573 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/` | PATCH | IsAuthenticated | backend/apps/organizations/views.py:573 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/members/` | POST | IsAuthenticated | backend/apps/organizations/views.py:601 | 143 | - |
| `/api/v1/organizations/<uuid:organization_id>/enterprise/worker-jobs/` | GET | IsAuthenticated | backend/apps/organizations/views.py:823 | 145 | - |
| `/api/v1/organizations/<uuid:organization_id>/invitations/` | POST | IsAuthenticated | backend/apps/organizations/views.py:208 | 149 | - |
| `/api/v1/organizations/<uuid:organization_id>/members/` | GET | IsAuthenticated | backend/apps/organizations/views.py:158 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/members/<uuid:membership_id>/` | DELETE | IsAuthenticated | backend/apps/organizations/views.py:257 | - | - |
| `/api/v1/organizations/<uuid:organization_id>/members/<uuid:membership_id>/role/` | PATCH | IsAuthenticated | backend/apps/organizations/views.py:238 | 148 | - |
| `/api/v1/organizations/<uuid:organization_id>/recruiter-settings/` | GET | IsAuthenticated | backend/apps/organizations/views.py:168 | 150 | - |
| `/api/v1/organizations/invitations/accept/` | POST | IsAuthenticated | backend/apps/organizations/views.py:225 | 147 | - |
| `/api/v1/payments/billing-portal/` | POST | IsAuthenticated | backend/apps/payments/views.py:45 | - | - |
| `/api/v1/payments/checkout/` | POST | IsAuthenticated | backend/apps/payments/views.py:15 | - | - |
| `/api/v1/payments/subscription/` | GET | IsAuthenticated | backend/apps/payments/views.py:69 | - | - |
| `/api/v1/payments/webhook/` | POST | AllowAny | backend/apps/payments/views.py:94 | - | - |
| `/api/v1/platform/audit/` | GET | IsAuthenticated | backend/common/platform_operations.py:507 | 202 | 200 |
| `/api/v1/platform/management/dashboard/` | GET | IsAuthenticated | backend/common/platform_management.py:22 | 198, 199, 200, 201 | - |
| `/api/v1/platform/operations/` | GET | IsAuthenticated | backend/common/platform_operations.py:155 | 206, 207 | 200, 401, 403 |
| `/api/v1/platform/operations/<str:resource>/<uuid:object_id>/<str:action>/` | POST | IsAuthenticated | backend/common/platform_operations.py:250 | 203, 204, 205, 208, 209, 210, 211, 212, 213, 214 | 200, 400 |
| `/api/v1/platform/verification/` | GET | IsAuthenticated | backend/common/platform_operations.py:275 | 218, 219 | 200, 401, 403 |
| `/api/v1/platform/verification/<uuid:request_id>/` | GET | IsAuthenticated | backend/common/platform_operations.py:330 | 216 | 200 |
| `/api/v1/platform/verification/<uuid:request_id>/<str:action>/` | POST | IsAuthenticated | backend/common/platform_operations.py:345 | 215, 217, 220 | 200, 400 |
| `/api/v1/profiles/me/languages/<str:code>/` | GET | IsAuthenticated | backend/apps/profiles/language.py:43 | - | 401 |
| `/api/v1/profiles/me/languages/<str:code>/` | PUT | IsAuthenticated | backend/apps/profiles/language.py:43 | - | - |
| `/api/v1/schema/` | GET | AllowAny | drf_spectacular.views.SpectacularAPIView.get | - | - |
| `/api/v1/schema/redoc/` | GET | AllowAny | drf_spectacular.views.SpectacularRedocView.get | - | - |
| `/api/v1/schema/swagger-ui/` | GET | AllowAny | drf_spectacular.views.SpectacularSwaggerView.get | - | - |
| `/api/v1/search/` | GET | AllowAny | backend/apps/search/views.py:23 | - | - |
| `/api/v1/staff/appointments/<uuid:pk>/` | POST | IsAuthenticated | backend/apps/users/staff_views.py:152 | - | - |
| `/api/v1/staff/invitations/` | GET | IsAuthenticated | backend/apps/users/staff_views.py:158 | - | - |
| `/api/v1/staff/invitations/` | POST | IsAuthenticated | backend/apps/users/staff_views.py:161 | - | - |
| `/api/v1/staff/invitations/<uuid:pk>/<str:action>/` | GET | IsAuthenticated | backend/apps/users/staff_views.py:158 | - | - |
| `/api/v1/staff/invitations/<uuid:pk>/<str:action>/` | POST | IsAuthenticated | backend/apps/users/staff_views.py:161 | - | - |
| `/api/v1/staff/management/<str:section>/` | GET | IsAuthenticated | backend/apps/users/staff_views.py:67 | - | - |
| `/api/v1/staff/management/<str:section>/` | POST | IsAuthenticated | backend/apps/users/staff_views.py:127 | - | - |
| `/api/v1/staff/workspaces/` | GET | IsAuthenticated | backend/apps/users/staff_views.py:173 | - | - |
| `/api/v1/tracks/` | GET | AllowAny | backend/apps/tracks/views.py:19 | - | - |
| `/api/v1/tracks/<slug:slug>/` | GET | AllowAny | backend/apps/tracks/views.py:40 | 68, 69 | - |
| `/api/v1/tracks/<slug:slug>/enroll/` | POST | IsAuthenticated | backend/apps/tracks/views.py:53 | - | - |
| `/api/v1/tracks/<slug:slug>/progress/` | POST | IsAuthenticated | backend/apps/tracks/views.py:99 | - | - |
| `/api/v1/tracks/categories/` | GET | AllowAny | backend/apps/tracks/views.py:167 | - | - |
| `/api/v1/tracks/mine/` | GET | IsAuthenticated | backend/apps/tracks/views.py:84 | - | - |
| `/api/v1/verification/my-status/` | GET | IsAuthenticated | backend/apps/verification/views.py:179 | - | - |
| `/api/v1/verification/staff/audit-log/` | GET | IsVerificationStaff | backend/apps/verification/views.py:450 | - | - |
| `/api/v1/verification/staff/documents/<uuid:document_id>/signed-url/` | GET | MayOpenDocument | backend/apps/verification/views.py:421 | - | - |
| `/api/v1/verification/staff/queue/` | GET | CasePermission | backend/apps/verification/views.py:208 | - | - |
| `/api/v1/verification/staff/queue/<uuid:request_id>/` | GET | CasePermission | backend/apps/verification/views.py:245 | 70 | - |
| `/api/v1/verification/staff/queue/<uuid:request_id>/approve/` | POST | MayApprove | backend/apps/verification/views.py:275 | 70 | - |
| `/api/v1/verification/staff/queue/<uuid:request_id>/assign/` | POST | IsVerificationStaff | backend/apps/verification/views.py:255 | - | - |
| `/api/v1/verification/staff/queue/<uuid:request_id>/more-info/` | POST | MayRequestInfo | backend/apps/verification/views.py:334 | - | - |
| `/api/v1/verification/staff/queue/<uuid:request_id>/reject/` | POST | MayReject | backend/apps/verification/views.py:305 | - | - |
| `/api/v1/verification/staff/subjects/<str:subject_type>/<uuid:subject_id>/reinstate/` | POST | IsVerificationStaff | backend/apps/verification/views.py:392 | - | - |
| `/api/v1/verification/staff/subjects/<str:subject_type>/<uuid:subject_id>/suspend/` | POST | IsVerificationStaff | backend/apps/verification/views.py:363 | - | - |
| `/api/v1/verification/submit/` | POST | IsAuthenticated | backend/apps/verification/views.py:137 | - | - |
| `/api/v1/verification/upload/` | POST | IsAuthenticated | backend/apps/verification/views.py:79 | - | - |
| `/health/` | DISPATCH | native/custom; inspect | backend/config/urls.py:10 | - | - |
| `/social/complete/<str:backend>/` | DISPATCH | native/custom; inspect | social_django.views.complete | - | - |
| `/social/disconnect/<str:backend>/` | DISPATCH | native/custom; inspect | social_django.views.disconnect | - | - |
| `/social/disconnect/<str:backend>/<int:association_id>/` | DISPATCH | native/custom; inspect | social_django.views.disconnect | - | - |
| `/social/login/<str:backend>/` | DISPATCH | native/custom; inspect | social_django.views.auth | - | - |

## Named test references (relative to backend)
- 1: `apps/ai_platform/tests/test_ai_career_coach.py::test_career_assessment_roadmap_skill_gap_and_weekly_coaching`
- 2: `apps/ai_platform/tests/test_ai_career_coach.py::test_career_coach_feature_flag_and_budget_enforced`
- 3: `apps/ai_platform/tests/test_ai_career_coach.py::test_career_goal_permissions`
- 4: `apps/ai_platform/tests/test_ai_career_coach.py::test_career_goal_update_history_and_analytics`
- 5: `apps/ai_platform/tests/test_ai_career_coach.py::test_learning_recommendations_use_skill_gap`
- 6: `apps/ai_platform/tests/test_ai_evaluation_ops.py::test_comparison_report_and_export_permissions`
- 7: `apps/ai_platform/tests/test_ai_evaluation_ops.py::test_ops_dashboard_apis_require_admin`
- 8: `apps/ai_platform/tests/test_ai_evaluation_ops.py::test_red_team_suite_run_records_results`
- 9: `apps/ai_platform/tests/test_ai_evaluation_ops.py::test_reviewer_workflow_assigns_and_submits_review`
- 10: `apps/ai_platform/tests/test_ai_governance_release.py::test_eval_budget_hard_stop_and_dry_run_estimate`
- 11: `apps/ai_platform/tests/test_ai_governance_release.py::test_launch_checklist_summary`
- 12: `apps/ai_platform/tests/test_ai_governance_release.py::test_red_team_severity_and_expected_safe_behavior`
- 13: `apps/ai_platform/tests/test_ai_governance_release.py::test_release_gate_pass_fail_and_rollback`
- 14: `apps/ai_platform/tests/test_ai_governance_release.py::test_reviewer_permissions_and_bulk_approve`
- 15: `apps/ai_platform/tests/test_ai_interview_coach.py::test_interview_feature_flag_and_budget_are_enforced`
- 16: `apps/ai_platform/tests/test_ai_interview_coach.py::test_interview_history_detail_and_analytics`
- 17: `apps/ai_platform/tests/test_ai_interview_coach.py::test_interview_session_lifecycle_uses_ai_service`
- 18: `apps/ai_platform/tests/test_ai_interview_coach.py::test_interview_sessions_are_private`
- 19: `apps/ai_platform/tests/test_ai_interview_coach.py::test_interview_template_permissions`
- 20: `apps/ai_platform/tests/test_ai_knowledge_rag.py::test_knowledge_api_reindex_search_and_status`
- 21: `apps/ai_platform/tests/test_ai_learning_tutor.py::test_course_tutor_uses_ai_service_and_tracks_session`
- 22: `apps/ai_platform/tests/test_ai_learning_tutor.py::test_instructor_generates_reviewable_quiz_and_tools`
- 23: `apps/ai_platform/tests/test_ai_learning_tutor.py::test_learning_permissions_feature_flag_and_budget`
- 24: `apps/ai_platform/tests/test_ai_learning_tutor.py::test_lesson_intelligence_is_cached_and_can_regenerate`
- 25: `apps/ai_platform/tests/test_ai_learning_tutor.py::test_quiz_feedback_for_attempt_owner`
- 26: `apps/ai_platform/tests/test_ai_learning_tutor.py::test_study_plan_and_learning_analytics`
- 27: `apps/ai_platform/tests/test_ai_platform.py::test_ai_admin_overview_requires_platform_admin`
- 28: `apps/ai_platform/tests/test_ai_platform.py::test_ai_api_denies_cross_organization_access`
- 29: `apps/ai_platform/tests/test_ai_platform.py::test_ai_chat_api_requires_authentication`
- 30: `apps/ai_platform/tests/test_ai_platform.py::test_ai_chat_api_returns_usage`
- 31: `apps/ai_platform/tests/test_ai_platform.py::test_new_ai_api_surfaces`
- 32: `apps/ai_platform/tests/test_ai_platform.py::test_unusable_local_reply_returns_unavailable_to_api`
- 33: `apps/ai_platform/tests/test_ai_quality_safety.py::test_admin_only_provider_and_cache_api`
- 34: `apps/ai_platform/tests/test_ai_quality_safety.py::test_quality_feedback_and_reports_api`
- 35: `apps/ai_platform/tests/test_ai_recruiter_copilot.py::test_candidate_analysis_denies_student_without_recruiter_visibility`
- 36: `apps/ai_platform/tests/test_ai_recruiter_copilot.py::test_candidate_analysis_uses_ai_service_permissions_audit_and_analytics`
- 37: `apps/ai_platform/tests/test_ai_recruiter_copilot.py::test_candidate_ranking_includes_fairness_disclaimer_and_no_auto_reject`
- 38: `apps/ai_platform/tests/test_ai_recruiter_copilot.py::test_comparison_job_analysis_interview_plan_pipeline_history_and_analytics`
- 39: `apps/ai_platform/tests/test_ai_recruiter_copilot.py::test_feature_flags_and_budget_are_enforced`
- 40: `apps/ai_platform/tests/test_batch7_consolidation.py::test_learning_availability_is_read_only_and_history_is_independent`
- 41: `apps/ai_platform/tests/test_batch7_consolidation.py::test_no_authorized_provider_does_not_initialize_or_dispatch`
- 42: `apps/ai_platform/tests/test_batch7_consolidation.py::test_plan_serializes_quiz_evidence_and_uses_real_lessons`
- 43: `apps/careers/tests/test_ai_portfolio_intelligence.py::test_portfolio_ai_feature_flag_and_budget_are_enforced`
- 44: `apps/careers/tests/test_ai_portfolio_intelligence.py::test_portfolio_ai_permissions`
- 45: `apps/careers/tests/test_ai_portfolio_intelligence.py::test_portfolio_ai_stream_endpoint`
- 46: `apps/careers/tests/test_ai_portfolio_intelligence.py::test_portfolio_job_match_and_analytics`
- 47: `apps/careers/tests/test_ai_portfolio_intelligence.py::test_portfolio_review_creates_ai_request_and_history`
- 48: `apps/careers/tests/test_ai_portfolio_intelligence.py::test_project_github_and_skill_intelligence`
- 49: `apps/careers/tests/test_ai_portfolio_intelligence.py::test_recruiter_portfolio_summary_requires_visibility`
- 50: `apps/careers/tests/test_ai_resume_intelligence.py::test_recruiter_summary_requires_resume_visibility`
- 51: `apps/careers/tests/test_ai_resume_intelligence.py::test_resume_ai_feature_flag_and_budget_are_enforced`
- 52: `apps/careers/tests/test_ai_resume_intelligence.py::test_resume_ai_permissions`
- 53: `apps/careers/tests/test_ai_resume_intelligence.py::test_resume_ai_stream_endpoint_uses_ai_service`
- 54: `apps/careers/tests/test_ai_resume_intelligence.py::test_resume_history_and_analytics`
- 55: `apps/careers/tests/test_ai_resume_intelligence.py::test_resume_job_matching_and_comparison`
- 56: `apps/careers/tests/test_ai_resume_intelligence.py::test_resume_review_creates_ai_request_and_history`
- 57: `apps/careers/tests/test_ai_resume_intelligence.py::test_resume_skill_extraction_and_ats`
- 58: `apps/careers/tests/test_recruiter_candidate_visibility.py::test_recruiter_can_view_visible_candidate_with_entitled_organization`
- 59: `apps/careers/tests/test_recruiter_candidate_visibility.py::test_recruiter_cannot_view_private_candidate`
- 60: `apps/careers/tests/test_recruiter_candidate_visibility.py::test_recruiter_view_requires_organization_id`
- 61: `apps/careers/tests/test_student_career_pass2.py::test_multi_resume_crud_and_default_rules`
- 62: `apps/careers/tests/test_student_career_pass2.py::test_portfolio_media_upload_validation`
- 63: `apps/careers/tests/test_student_career_pass2.py::test_private_project_media_is_hidden_from_public_portfolio`
- 64: `apps/careers/tests/test_student_career_pass2.py::test_resume_download_requires_owner_or_admin`
- 65: `apps/careers/tests/test_student_career_pass2.py::test_resume_download_tracking`
- 66: `apps/careers/tests/test_student_career_pass2.py::test_storage_resume_upload_validates_file_type_and_size`
- 67: `apps/courses/tests/test_data_analyst_curriculum.py::test_draft_lessons_hidden_publicly_and_published_lessons_exposed`
- 68: `apps/courses/tests/test_production_course_catalog.py::test_full_stack_seed_creates_priced_track_courses`
- 69: `apps/courses/tests/test_production_course_catalog.py::test_public_track_hides_draft_courses_and_returns_published_courses`
- 70: `apps/courses/tests/test_role_boundaries.py::test_assigned_case_visibility_and_revocation`
- 71: `apps/courses/tests/test_role_boundaries.py::test_independent_domain_grants_and_revocation`
- 72: `apps/courses/tests/test_role_boundaries.py::test_private_resume_download_requires_candidate_relationship`
- 73: `apps/courses/tests/test_views.py::test_anonymous_access_allowed`
- 74: `apps/courses/tests/test_views.py::test_cannot_enroll_twice`
- 75: `apps/courses/tests/test_views.py::test_completed_text_retry_returns_original_progress`
- 76: `apps/courses/tests/test_views.py::test_draft_course_returns_404`
- 77: `apps/courses/tests/test_views.py::test_enroll_in_free_course`
- 78: `apps/courses/tests/test_views.py::test_filter_by_level`
- 79: `apps/courses/tests/test_views.py::test_get_published_course`
- 80: `apps/courses/tests/test_views.py::test_instructor_can_create_course`
- 81: `apps/courses/tests/test_views.py::test_my_enrollments_returns_list`
- 82: `apps/courses/tests/test_views.py::test_returns_published_courses_only`
- 83: `apps/courses/tests/test_views.py::test_search_by_title`
- 84: `apps/courses/tests/test_views.py::test_single_course_enrollment_lookup_is_owner_scoped`
- 85: `apps/courses/tests/test_views.py::test_student_cannot_create_course`
- 86: `apps/courses/tests/test_views.py::test_unauthenticated_cannot_create_course`
- 87: `apps/courses/tests/test_views.py::test_unauthenticated_cannot_enroll`
- 88: `apps/courses/tests/test_views.py::test_unenrolled_student_cannot_update_progress`
- 89: `apps/courses/tests/test_views.py::test_update_progress`
- 90: `apps/jobs/tests/test_recruiter_jobs.py::test_recruiter_can_create_publish_archive_and_list_org_job`
- 91: `apps/jobs/tests/test_recruiter_jobs.py::test_recruiter_without_entitlement_cannot_create_job`
- 92: `apps/jobs/tests/test_recruiter_jobs.py::test_student_cannot_create_job`
- 93: `apps/jobs/tests/test_revenue_pass2.py::test_candidate_can_apply_and_withdraw`
- 94: `apps/jobs/tests/test_revenue_pass2.py::test_candidate_search_and_save_candidate`
- 95: `apps/jobs/tests/test_revenue_pass2.py::test_interview_schedule_and_complete`
- 96: `apps/jobs/tests/test_revenue_pass2.py::test_recruiter_application_detail_returns_aggregate`
- 97: `apps/jobs/tests/test_revenue_pass2.py::test_recruiter_can_move_application_and_add_note`
- 98: `apps/jobs/tests/test_revenue_pass2.py::test_recruiter_can_unlock_candidate`
- 99: `apps/jobs/tests/test_revenue_pass2.py::test_recruiter_dashboard_counts_pipeline`
- 100: `apps/jobs/tests/test_revenue_pass2.py::test_student_cannot_access_pipeline`
- 101: `apps/jobs/tests/test_student_career_pass1.py::test_job_discovery_filters_and_tracks_view`
- 102: `apps/jobs/tests/test_student_career_pass1.py::test_student_can_save_and_remove_job`
- 103: `apps/jobs/tests/test_student_career_pass1.py::test_student_can_save_draft_submit_and_withdraw`
- 104: `apps/jobs/tests/test_student_career_pass1.py::test_student_dashboard_returns_career_summary`
- 105: `apps/jobs/tests/test_student_career_pass2.py::test_application_can_reference_selected_career_resume`
- 106: `apps/jobs/tests/test_student_career_pass2.py::test_application_preview_returns_selected_resume_and_profile`
- 107: `apps/jobs/tests/test_student_career_pass2.py::test_application_questions_validate_and_save_answers`
- 108: `apps/jobs/tests/test_student_career_pass2.py::test_interview_notifications_create_email_delivery_records`
- 109: `apps/jobs/tests/test_student_career_pass2.py::test_locked_recruiter_cannot_download_private_resume`
- 110: `apps/jobs/tests/test_student_career_pass2.py::test_recommendations_include_scoring_explanations`
- 111: `apps/jobs/tests/test_student_career_pass2.py::test_recruiter_application_question_crud_permissions`
- 112: `apps/jobs/tests/test_student_career_pass2.py::test_student_dashboard_includes_analytics_counts`
- 113: `apps/jobs/tests/test_student_career_pass2.py::test_student_session_scopes_private_endpoints`
- 114: `apps/jobs/tests/test_student_career_pass2.py::test_unlocked_recruiter_can_download_private_resume`
- 115: `apps/notifications/tests/test_notification_preferences.py::test_notification_history_exposes_delivery_fields`
- 116: `apps/notifications/tests/test_notification_preferences.py::test_notification_preferences_security_always_enabled`
- 117: `apps/notifications/tests/test_notification_preferences.py::test_unsubscribe_suppresses_non_security_email`
- 118: `apps/organizations/tests/test_enterprise_platform.py::test_audit_center_filters_severity_prefix_and_target`
- 119: `apps/organizations/tests/test_enterprise_platform.py::test_audit_log_export_requires_export_manager_or_platform_admin`
- 120: `apps/organizations/tests/test_enterprise_platform.py::test_branding_upload_validation`
- 121: `apps/organizations/tests/test_enterprise_platform.py::test_bulk_import_preview_commit_and_export`
- 122: `apps/organizations/tests/test_enterprise_platform.py::test_bulk_import_template_endpoint`
- 123: `apps/organizations/tests/test_enterprise_platform.py::test_department_crud_and_member_assignment_are_tenant_scoped`
- 124: `apps/organizations/tests/test_enterprise_platform.py::test_enterprise_audit_center_filters_events`
- 125: `apps/organizations/tests/test_enterprise_platform.py::test_enterprise_branding_update_requires_org_admin`
- 126: `apps/organizations/tests/test_enterprise_platform.py::test_enterprise_dashboard_denies_non_admin_member`
- 127: `apps/organizations/tests/test_enterprise_platform.py::test_enterprise_dashboard_returns_hierarchy_branding_policy`
- 128: `apps/organizations/tests/test_enterprise_platform.py::test_enterprise_policy_update_is_scoped`
- 129: `apps/organizations/tests/test_enterprise_platform.py::test_enterprise_report_generation`
- 130: `apps/organizations/tests/test_enterprise_platform.py::test_enterprise_report_types_generate_real_export_rows`
- 131: `apps/organizations/tests/test_enterprise_platform.py::test_enterprise_role_management_endpoint`
- 132: `apps/organizations/tests/test_enterprise_platform.py::test_export_download_auth_expiry_and_cache_headers`
- 133: `apps/organizations/tests/test_enterprise_platform.py::test_export_manager_can_export_but_not_change_policies`
- 134: `apps/organizations/tests/test_enterprise_platform.py::test_historical_import_public_contract_and_download`
- 135: `apps/organizations/tests/test_enterprise_platform.py::test_import_error_file_download_is_tenant_scoped`
- 136: `apps/organizations/tests/test_enterprise_platform.py::test_import_materializes_skills_courses_assignments_and_files`
- 137: `apps/organizations/tests/test_enterprise_platform.py::test_invalid_csv_never_imports_rows`
- 138: `apps/organizations/tests/test_enterprise_platform.py::test_legacy_export_must_be_regenerated`
- 139: `apps/organizations/tests/test_enterprise_platform.py::test_organization_lifecycle_suspend_and_reactivate`
- 140: `apps/organizations/tests/test_enterprise_platform.py::test_partial_row_rollback_and_safe_feedback`
- 141: `apps/organizations/tests/test_enterprise_platform.py::test_report_viewer_can_view_dashboard_but_cannot_update_branding`
- 142: `apps/organizations/tests/test_enterprise_platform.py::test_scoped_managers_can_manage_only_assigned_hierarchy_records`
- 143: `apps/organizations/tests/test_enterprise_platform.py::test_team_and_cohort_endpoints`
- 144: `apps/organizations/tests/test_enterprise_platform.py::test_tenant_isolation_denies_cross_org_reports_and_exports`
- 145: `apps/organizations/tests/test_enterprise_platform.py::test_worker_status_and_stuck_job_detection`
- 146: `apps/organizations/tests/test_views.py::test_authenticated_user_can_create_and_list_own_organization`
- 147: `apps/organizations/tests/test_views.py::test_invitation_accept_endpoint_accepts_token`
- 148: `apps/organizations/tests/test_views.py::test_member_role_change_requires_authorized_admin`
- 149: `apps/organizations/tests/test_views.py::test_org_admin_can_invite_member_through_api`
- 150: `apps/organizations/tests/test_views.py::test_recruiter_settings_returns_members_entitlement_and_audit`
- 151: `apps/profiles/test_admin_field_indicators.py::test_django_admin_uses_project_field_assets`
- 152: `apps/profiles/test_language.py::test_profile_survives_signout_and_new_login`
- 153: `apps/users/tests/test_privacy_settings.py::test_candidate_search_hides_contact_when_disabled`
- 154: `apps/users/tests/test_privacy_settings.py::test_candidate_search_respects_public_profile_privacy`
- 155: `apps/users/tests/test_privacy_settings.py::test_hidden_portfolio_is_not_visible_to_recruiter`
- 156: `apps/users/tests/test_privacy_settings.py::test_hidden_resume_cannot_be_downloaded_by_unlocked_recruiter`
- 157: `apps/users/tests/test_privacy_settings.py::test_privacy_settings_endpoint_updates_profile_visibility`
- 158: `apps/users/tests/test_registration_integrity.py::test_committed_account_verification_and_rotating_session`
- 159: `apps/users/tests/test_views.py::test_cannot_sign_out_another_account`
- 160: `apps/users/tests/test_views.py::test_change_password_requires_auth`
- 161: `apps/users/tests/test_views.py::test_change_password_success`
- 162: `apps/users/tests/test_views.py::test_change_password_wrong_current`
- 163: `apps/users/tests/test_views.py::test_expired_cookie_with_matching_csrf_cannot_restore_session`
- 164: `apps/users/tests/test_views.py::test_failed_revocation_does_not_acknowledge_logout`
- 165: `apps/users/tests/test_views.py::test_google_auth_fails_with_invalid_token`
- 166: `apps/users/tests/test_views.py::test_google_auth_missing_token`
- 167: `apps/users/tests/test_views.py::test_google_auth_returns_200_for_existing_user`
- 168: `apps/users/tests/test_views.py::test_google_auth_success_new_user`
- 169: `apps/users/tests/test_views.py::test_login_inactive_user`
- 170: `apps/users/tests/test_views.py::test_login_nonexistent_email`
- 171: `apps/users/tests/test_views.py::test_login_response_includes_user_data`
- 172: `apps/users/tests/test_views.py::test_login_success`
- 173: `apps/users/tests/test_views.py::test_login_wrong_password`
- 174: `apps/users/tests/test_views.py::test_logout_after_rotation_revokes_family_but_not_separate_login`
- 175: `apps/users/tests/test_views.py::test_logout_requires_authentication`
- 176: `apps/users/tests/test_views.py::test_logout_requires_refresh_token`
- 177: `apps/users/tests/test_views.py::test_logout_success`
- 178: `apps/users/tests/test_views.py::test_me_requires_authentication`
- 179: `apps/users/tests/test_views.py::test_me_returns_user_data`
- 180: `apps/users/tests/test_views.py::test_me_with_expired_token`
- 181: `apps/users/tests/test_views.py::test_refresh_returns_new_access_token`
- 182: `apps/users/tests/test_views.py::test_refresh_with_invalid_token`
- 183: `apps/users/tests/test_views.py::test_register_as_instructor`
- 184: `apps/users/tests/test_views.py::test_register_as_mentor`
- 185: `apps/users/tests/test_views.py::test_register_as_recruiter`
- 186: `apps/users/tests/test_views.py::test_register_creates_student_by_default`
- 187: `apps/users/tests/test_views.py::test_register_does_not_accept_admin_roles`
- 188: `apps/users/tests/test_views.py::test_register_duplicate_email`
- 189: `apps/users/tests/test_views.py::test_register_invalid_email`
- 190: `apps/users/tests/test_views.py::test_register_missing_email`
- 191: `apps/users/tests/test_views.py::test_register_password_mismatch`
- 192: `apps/users/tests/test_views.py::test_register_success`
- 193: `apps/users/tests/test_views.py::test_register_weak_password`
- 194: `common/tests/test_platform_hardening.py::test_candidate_search_query_count_is_bounded`
- 195: `common/tests/test_platform_hardening.py::test_notification_preferences_are_throttled`
- 196: `common/tests/test_platform_hardening.py::test_permission_errors_use_standard_error_shape`
- 197: `common/tests/test_platform_hardening.py::test_privacy_and_notification_changes_are_audited`
- 198: `common/tests/test_platform_management_dashboard.py::test_platform_management_dashboard_allows_django_superuser`
- 199: `common/tests/test_platform_management_dashboard.py::test_platform_management_dashboard_allows_platform_roles`
- 200: `common/tests/test_platform_management_dashboard.py::test_platform_management_dashboard_rejects_student`
- 201: `common/tests/test_platform_management_dashboard.py::test_platform_management_dashboard_requires_authentication`
- 202: `common/tests/test_platform_operations.py::test_platform_audit_search_filters_results`
- 203: `common/tests/test_platform_operations.py::test_platform_course_archive_action`
- 204: `common/tests/test_platform_operations.py::test_platform_email_cancel_action`
- 205: `common/tests/test_platform_operations.py::test_platform_email_retry_action_uses_email_service`
- 206: `common/tests/test_platform_operations.py::test_platform_operations_requires_platform_admin`
- 207: `common/tests/test_platform_operations.py::test_platform_operations_returns_queues`
- 208: `common/tests/test_platform_operations.py::test_platform_organization_lifecycle_action`
- 209: `common/tests/test_platform_operations.py::test_platform_sensitive_actions_require_reason`
- 210: `common/tests/test_platform_operations.py::test_platform_user_action_blocks_self_deactivation`
- 211: `common/tests/test_platform_operations.py::test_platform_user_action_deactivates_and_audits`
- 212: `common/tests/test_platform_operations.py::test_platform_verification_approve_action`
- 213: `common/tests/test_platform_operations.py::test_platform_verification_more_info_action`
- 214: `common/tests/test_platform_operations.py::test_platform_verification_reject_requires_reason`
- 215: `common/tests/test_platform_verification_workbench.py::test_platform_verification_approve_updates_request_and_audits`
- 216: `common/tests/test_platform_verification_workbench.py::test_platform_verification_detail_hides_private_storage_fields`
- 217: `common/tests/test_platform_verification_workbench.py::test_platform_verification_more_info_requires_reason`
- 218: `common/tests/test_platform_verification_workbench.py::test_platform_verification_queue_filters_by_status`
- 219: `common/tests/test_platform_verification_workbench.py::test_platform_verification_queue_requires_platform_admin`
- 220: `common/tests/test_platform_verification_workbench.py::test_platform_verification_reject_requires_reason`
- 221: `common/tests/test_production_ops.py::test_bounce_and_complaint_create_suppression_and_audit`
- 222: `common/tests/test_production_ops.py::test_candidate_search_writes_audit_event`
- 223: `common/tests/test_production_ops.py::test_email_provider_webhook_invalid_signature_fails_closed`
- 224: `common/tests/test_production_ops.py::test_email_provider_webhook_is_idempotent`
- 225: `common/tests/test_production_ops.py::test_mailgun_webhook_verification`
- 226: `common/tests/test_production_ops.py::test_production_rejects_shared_secret_fallback`
- 227: `common/tests/test_production_ops.py::test_query_budget_application_detail`
- 228: `common/tests/test_production_ops.py::test_query_budget_job_detail`
- 229: `common/tests/test_production_ops.py::test_query_budget_notification_history`
- 230: `common/tests/test_production_ops.py::test_query_budget_recruiter_dashboard`
- 231: `common/tests/test_production_ops.py::test_query_budget_student_dashboard`
- 232: `common/tests/test_production_ops.py::test_security_email_bounce_does_not_suppress`
- 233: `common/tests/test_production_ops.py::test_sendgrid_webhook_verification`
- 234: `common/tests/test_production_ops.py::test_ses_webhook_verification_updates_delivery`

## Business operation trace leads
Calls below are syntactic leads from each handler, including alternative branches. A call is not proof that it enforces the right principal. Follow the linked implementation for nested services, queryset ownership, class permissions, serializers and conditional actions. A dash means unresolved, not unrestricted. For current decision and test credit see the role matrix and verification ledger.
| Operation | Direct service / guard references |
|---|---|
| GET `/api/v1/ai/` | - |
| GET `/api/v1/ai/admin/` | _require_ai_admin |
| POST `/api/v1/ai/ask/` | AIService.generate_text, EntitlementService.can_use_ai_tutor, check_daily_limit |
| GET `/api/v1/ai/audit-exports/` | AIEvaluationOpsService.create_export, _require_ai_admin |
| POST `/api/v1/ai/audit-exports/` | AIEvaluationOpsService.create_export, _require_ai_admin |
| POST `/api/v1/ai/bias/report/` | AIFairnessService.evaluate_text |
| GET `/api/v1/ai/cache/statistics/` | AICacheService.stats, _require_ai_admin |
| POST `/api/v1/ai/career-advice/` | - |
| GET `/api/v1/ai/career/analytics/` | AICareerCoachService.analytics |
| POST `/api/v1/ai/career/assessment/` | AICareerCoachService.assess |
| GET `/api/v1/ai/career/goals/` | AICareerCoachService.create_goal |
| POST `/api/v1/ai/career/goals/` | AICareerCoachService.create_goal |
| PATCH `/api/v1/ai/career/goals/<uuid:goal_id>/` | AICareerCoachService.update_goal |
| GET `/api/v1/ai/career/history/` | AICareerCoachService.history |
| POST `/api/v1/ai/career/learning-recommendations/` | AICareerCoachService.learning_recommendations |
| GET `/api/v1/ai/career/recruiter-summary/<uuid:candidate_id>/` | AICareerCoachService.recruiter_summary |
| POST `/api/v1/ai/career/roadmap/` | AICareerCoachService.generate_roadmap |
| POST `/api/v1/ai/career/skill-gap/` | AICareerCoachService.skill_gap |
| POST `/api/v1/ai/career/weekly-coaching/` | AICareerCoachService.weekly_coaching |
| POST `/api/v1/ai/chat/` | AIService.generate_text, AIService.stream_text, PermissionService.is_platform_admin |
| GET `/api/v1/ai/comparisons/` | AIEvaluationOpsService.comparison_report, _require_ai_admin |
| POST `/api/v1/ai/comparisons/` | AIEvaluationOpsService.comparison_report, _require_ai_admin |
| POST `/api/v1/ai/confidence/explain/` | AICalibrationService.explain_score, PermissionService.is_platform_admin |
| GET `/api/v1/ai/conversations/` | - |
| GET `/api/v1/ai/costs/` | AIService.reconcile_costs, _require_ai_admin |
| POST `/api/v1/ai/costs/` | AIService.reconcile_costs, _require_ai_admin |
| GET `/api/v1/ai/evaluations/` | _require_ai_admin |
| POST `/api/v1/ai/evaluations/` | _require_ai_admin |
| POST `/api/v1/ai/evaluations/results/<uuid:result_id>/review/` | AIEvaluationOpsService.assign_review, AIEvaluationOpsService.submit_review, _require_ai_admin |
| GET `/api/v1/ai/evaluations/reviewer-queue/` | AIEvaluationOpsService.reviewer_console |
| POST `/api/v1/ai/evaluations/reviewer-queue/bulk-approve/` | AIEvaluationOpsService.bulk_approve_reviews |
| POST `/api/v1/ai/evaluations/reviewer-queue/bulk-assign/` | AIEvaluationOpsService.bulk_assign_reviews |
| POST `/api/v1/ai/evaluations/run-filtered/` | AIEvaluationOpsService.run_scheduled, _require_ai_admin |
| POST `/api/v1/ai/evaluations/run/` | AIEvaluationService.run_dataset, _require_ai_admin |
| GET `/api/v1/ai/feature-flags/` | _require_ai_admin |
| POST `/api/v1/ai/feature-flags/` | _require_ai_admin |
| GET `/api/v1/ai/feedback/` | AIFeedbackService.record, PermissionService.is_platform_admin |
| POST `/api/v1/ai/feedback/` | AIFeedbackService.record, PermissionService.is_platform_admin |
| GET `/api/v1/ai/history/` | - |
| GET `/api/v1/ai/history/<uuid:lesson_id>/` | - |
| DELETE `/api/v1/ai/history/<uuid:lesson_id>/clear/` | - |
| GET `/api/v1/ai/interview/analytics/` | AIInterviewCoachService.analytics |
| GET `/api/v1/ai/interview/sessions/` | AIInterviewCoachService.start_session |
| POST `/api/v1/ai/interview/sessions/` | AIInterviewCoachService.start_session |
| GET `/api/v1/ai/interview/sessions/<uuid:session_id>/` | - |
| POST `/api/v1/ai/interview/sessions/<uuid:session_id>/cancel/` | AIInterviewCoachService.set_status |
| POST `/api/v1/ai/interview/sessions/<uuid:session_id>/evaluate-answer/` | - |
| POST `/api/v1/ai/interview/sessions/<uuid:session_id>/finish/` | AIInterviewCoachService.finish_session |
| POST `/api/v1/ai/interview/sessions/<uuid:session_id>/next-question/` | AIInterviewCoachService.next_question |
| POST `/api/v1/ai/interview/sessions/<uuid:session_id>/pause/` | AIInterviewCoachService.set_status |
| POST `/api/v1/ai/interview/sessions/<uuid:session_id>/resume/` | AIInterviewCoachService.set_status |
| POST `/api/v1/ai/interview/sessions/<uuid:session_id>/submit-answer/` | AIInterviewCoachService.submit_answer |
| GET `/api/v1/ai/interview/templates/` | AIInterviewCoachService.create_template |
| POST `/api/v1/ai/interview/templates/` | AIInterviewCoachService.create_template |
| POST `/api/v1/ai/job-matching/` | - |
| GET `/api/v1/ai/jobs/` | AIService.create_job |
| POST `/api/v1/ai/jobs/` | AIService.create_job |
| POST `/api/v1/ai/knowledge/citations/preview/` | RetrievalService.search |
| GET `/api/v1/ai/knowledge/embedding-status/` | PermissionService.is_platform_admin |
| GET `/api/v1/ai/knowledge/index-status/` | PermissionService.is_platform_admin |
| POST `/api/v1/ai/knowledge/reindex/` | KnowledgeIndexingService.reindex_from_payload, PermissionService.can_manage_organization, PermissionService.is_platform_admin |
| GET `/api/v1/ai/knowledge/retrieval-evaluations/` | _require_ai_admin |
| POST `/api/v1/ai/knowledge/retrieval-evaluations/` | _require_ai_admin |
| POST `/api/v1/ai/knowledge/retrieval-evaluations/run/` | RetrievalEvaluationService.run_dataset, _require_ai_admin |
| POST `/api/v1/ai/knowledge/retrieval/` | - |
| POST `/api/v1/ai/knowledge/search/` | RetrievalService.search |
| GET `/api/v1/ai/knowledge/vector-health/` | _require_ai_admin |
| GET `/api/v1/ai/launch-checklist/` | AIReleaseGateService.launch_checklist, _require_ai_admin |
| POST `/api/v1/ai/learning-recommendations/` | - |
| GET `/api/v1/ai/learning/analytics/` | AILearningTutorService.analytics |
| GET `/api/v1/ai/learning/availability/` | AILearningTutorService.availability |
| GET `/api/v1/ai/learning/context/` | PermissionService.can_publish_course, PermissionService.is_platform_admin |
| POST `/api/v1/ai/learning/course-tutor/` | AILearningTutorService.tutor |
| GET `/api/v1/ai/learning/history/` | AILearningTutorService.history |
| POST `/api/v1/ai/learning/instructor-tools/` | AILearningTutorService.instructor_tool |
| POST `/api/v1/ai/learning/lesson-summary/` | AILearningTutorService.lesson_intelligence |
| POST `/api/v1/ai/learning/quiz-feedback/` | AILearningTutorService.quiz_feedback |
| POST `/api/v1/ai/learning/quiz-generation/` | AILearningTutorService.generate_quiz |
| GET `/api/v1/ai/learning/records/` | - |
| POST `/api/v1/ai/learning/study-plan/` | AILearningTutorService.study_plan |
| POST `/api/v1/ai/moderation/` | AIModerationService.moderate_text |
| POST `/api/v1/ai/portfolio-review/` | - |
| POST `/api/v1/ai/privacy/report/` | AIPrivacyService.create_report |
| GET `/api/v1/ai/providers/comparison/` | AIQualityDashboardService.provider_comparison, _require_ai_admin |
| GET `/api/v1/ai/providers/status/` | PermissionService.is_platform_admin |
| GET `/api/v1/ai/quality/` | AIQualityDashboardService.summary |
| GET `/api/v1/ai/recruiter/analytics/` | AIRecruiterCopilotService.analytics |
| POST `/api/v1/ai/recruiter/candidate-analysis/` | AIRecruiterCopilotService.analyze_candidate |
| POST `/api/v1/ai/recruiter/candidate-comparison/` | AIRecruiterCopilotService.compare_candidates |
| POST `/api/v1/ai/recruiter/candidate-ranking/` | AIRecruiterCopilotService.rank_candidates |
| GET `/api/v1/ai/recruiter/history/` | AIRecruiterCopilotService.history |
| POST `/api/v1/ai/recruiter/interview-plan/` | AIRecruiterCopilotService.interview_plan |
| POST `/api/v1/ai/recruiter/job-analysis/` | AIRecruiterCopilotService.analyze_job |
| POST `/api/v1/ai/recruiter/pipeline-insights/` | AIRecruiterCopilotService.pipeline_insights |
| POST `/api/v1/ai/red-team/run/` | AIEvaluationOpsService.run_red_team_suite, _require_ai_admin |
| GET `/api/v1/ai/red-team/suites/` | _require_ai_admin |
| POST `/api/v1/ai/red-team/suites/` | _require_ai_admin |
| GET `/api/v1/ai/release-gates/` | AIReleaseGateService.create_gate, _require_ai_admin |
| POST `/api/v1/ai/release-gates/` | AIReleaseGateService.create_gate, _require_ai_admin |
| POST `/api/v1/ai/release-gates/<uuid:gate_id>/action/` | AIReleaseGateService.promote, AIReleaseGateService.rollback |
| GET `/api/v1/ai/release-gates/history/` | _require_ai_admin |
| POST `/api/v1/ai/requests/<uuid:request_id>/cancel/` | AIService.cancel_request |
| POST `/api/v1/ai/resume-review/` | - |
| GET `/api/v1/ai/settings/` | PermissionService.is_platform_admin |
| POST `/api/v1/ai/vectors/index/` | AIVectorService.get_collection, AIVectorService.index_document |
| POST `/api/v1/ai/vectors/search/` | AIVectorService.search |
| GET `/api/v1/assessments/<uuid:course_id>/attempts/` | QuizService.get_attempt_history |
| GET `/api/v1/assessments/<uuid:course_id>/can-attempt/` | QuizService.can_attempt |
| GET `/api/v1/assessments/<uuid:course_id>/questions/` | QuizService.can_attempt, QuizService.get_certificate_questions, QuizService.get_questions |
| DELETE `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/` | QuestionReviewService.require_review |
| PATCH `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/` | QuestionReviewService.require_review |
| POST `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/approve/` | QuestionReviewService.approve |
| POST `/api/v1/assessments/<uuid:course_id>/questions/<uuid:question_id>/structured-review/` | QuestionReviewService.structured_review |
| POST `/api/v1/assessments/<uuid:course_id>/questions/bulk/` | QuizBuilderService.bulk_create |
| POST `/api/v1/assessments/<uuid:course_id>/questions/create/` | - |
| POST `/api/v1/assessments/<uuid:course_id>/questions/reorder/` | QuizBuilderService.reorder_questions |
| POST `/api/v1/assessments/<uuid:course_id>/rate/` | RatingService.create_rating |
| GET `/api/v1/assessments/<uuid:course_id>/ratings/` | RatingService.get_course_stats |
| POST `/api/v1/assessments/<uuid:course_id>/start/` | QuizService.start |
| POST `/api/v1/assessments/<uuid:course_id>/submit/` | QuizService.submit_attempt |
| POST `/api/v1/auth/change-password/` | AuthService.change_password |
| POST `/api/v1/auth/forgot-password/` | - |
| POST `/api/v1/auth/google/` | AuthService.authenticate_google, AuthService.issue_tokens |
| POST `/api/v1/auth/login/` | - |
| POST `/api/v1/auth/logout/` | AuthService.revoke_refresh_token, _require_cookie_csrf |
| GET `/api/v1/auth/me/` | - |
| PATCH `/api/v1/auth/me/update/` | PrivacyService.get_settings |
| GET `/api/v1/auth/privacy/` | PrivacyService.get_settings |
| PATCH `/api/v1/auth/privacy/` | PrivacyService.get_settings |
| GET `/api/v1/auth/profile/<slug:username>/` | - |
| POST `/api/v1/auth/register/` | AuthService.issue_tokens, NotificationService.welcome |
| POST `/api/v1/auth/resend-verification/` | - |
| POST `/api/v1/auth/reset-password/` | - |
| POST `/api/v1/auth/token/refresh/` | _require_cookie_csrf |
| POST `/api/v1/auth/verify-email/` | - |
| GET `/api/v1/careers/portfolio/<slug:username>/` | PortfolioService.increment_profile_views |
| GET `/api/v1/careers/portfolio/<slug:username>/ai/recruiter-summary/` | CandidateVisibilityService.can_view_portfolio |
| GET `/api/v1/careers/portfolio/<slug:username>/recruiter-view/` | CandidateVisibilityService.can_view_portfolio |
| GET `/api/v1/careers/portfolio/me/` | PortfolioService.get_or_create |
| PATCH `/api/v1/careers/portfolio/me/` | PortfolioService.get_or_create |
| GET `/api/v1/careers/portfolio/me/ai/analytics/` | PortfolioIntelligenceService.portfolio_analytics, PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/ai/github/` | PortfolioIntelligenceService.create_portfolio_review, PortfolioService.get_or_create |
| GET `/api/v1/careers/portfolio/me/ai/history/` | PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/ai/job-match/` | PortfolioIntelligenceService.create_portfolio_review, PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/ai/project-review/` | PortfolioIntelligenceService.create_portfolio_review, PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/ai/review/` | PortfolioIntelligenceService.create_portfolio_review, PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/ai/review/stream/` | AIService.stream_text, PortfolioIntelligenceService.portfolio_text, PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/ai/skills/` | PortfolioIntelligenceService.create_portfolio_review, PortfolioService.get_or_create |
| GET `/api/v1/careers/portfolio/me/projects/` | PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/projects/` | PortfolioService.get_or_create |
| DELETE `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/` | PortfolioService.get_or_create |
| GET `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/` | PortfolioService.get_or_create |
| PATCH `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/` | PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/` | PortfolioService.get_or_create, UploadValidationService.validate_metadata |
| DELETE `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/<uuid:media_id>/` | PortfolioService.get_or_create |
| PATCH `/api/v1/careers/portfolio/me/projects/<uuid:project_id>/media/<uuid:media_id>/` | PortfolioService.get_or_create |
| GET `/api/v1/careers/portfolio/me/skills/` | PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/skills/` | PortfolioService.get_or_create |
| DELETE `/api/v1/careers/portfolio/me/skills/<uuid:skill_id>/` | PortfolioService.get_or_create |
| POST `/api/v1/careers/portfolio/me/skills/sync/` | PortfolioService.get_or_create, PortfolioService.sync_skills_from_courses, PortfolioService.sync_skills_from_tracks |
| GET `/api/v1/careers/resume/me/` | ResumeService.get_or_create |
| PATCH `/api/v1/careers/resume/me/` | ResumeService.get_or_create |
| POST `/api/v1/careers/resume/me/generate-pdf/` | ResumeService.generate_pdf, ResumeService.get_or_create |
| GET `/api/v1/careers/resumes/` | - |
| POST `/api/v1/careers/resumes/` | - |
| GET `/api/v1/careers/resumes/<uuid:resume_id>/` | - |
| PATCH `/api/v1/careers/resumes/<uuid:resume_id>/` | - |
| GET `/api/v1/careers/resumes/<uuid:resume_id>/ai/analytics/` | ResumeIntelligenceService.analytics |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/ai/ats/` | ResumeIntelligenceService.create_review |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/ai/compare/` | ResumeIntelligenceService.create_review |
| GET `/api/v1/careers/resumes/<uuid:resume_id>/ai/history/` | - |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/ai/job-match/` | ResumeIntelligenceService.create_review |
| GET `/api/v1/careers/resumes/<uuid:resume_id>/ai/recruiter-summary/` | CandidateVisibilityService.can_view_resume |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/ai/review/` | ResumeIntelligenceService.create_review |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/ai/review/stream/` | AIService.stream_text, ResumeIntelligenceService.resume_text |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/ai/skills/` | ResumeIntelligenceService.create_review |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/archive/` | - |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/default/` | - |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/download/` | - |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/duplicate/` | - |
| POST `/api/v1/careers/resumes/<uuid:resume_id>/files/` | UploadValidationService.validate_metadata |
| GET `/api/v1/certificates/` | - |
| GET `/api/v1/certificates/verify/<str:cert_number>/` | CertificateService.verify |
| GET `/api/v1/community/courses/<uuid:course_id>/reviews/` | - |
| POST `/api/v1/community/courses/<uuid:course_id>/reviews/create/` | - |
| GET `/api/v1/community/lessons/<uuid:lesson_id>/discussions/` | - |
| POST `/api/v1/community/lessons/<uuid:lesson_id>/discussions/create/` | - |
| POST `/api/v1/community/reviews/<uuid:review_id>/helpful/` | - |
| DELETE `/api/v1/community/threads/<uuid:thread_id>/delete/` | - |
| POST `/api/v1/community/threads/<uuid:thread_id>/replies/` | NotificationService.discussion_reply |
| GET `/api/v1/courses/` | CourseService.get_published_courses |
| GET `/api/v1/courses/<slug:slug>/` | - |
| GET `/api/v1/courses/<uuid:course_id>/academic-preview/` | - |
| DELETE `/api/v1/courses/<uuid:course_id>/delete/` | CourseService.soft_delete_course |
| POST `/api/v1/courses/<uuid:course_id>/enroll/` | EnrollmentService.enroll |
| GET `/api/v1/courses/<uuid:course_id>/lessons/` | PermissionService.can_publish_course |
| GET `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/` | PermissionService.can_access_lesson |
| POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/complete/` | ProgressService.mark_text_lesson_complete |
| POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/confirm-upload/` | LessonService.confirm_upload, PermissionService.can_publish_course |
| POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/progress/` | ProgressService.update_progress |
| POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/review/` | AcademicReviewService.review_lesson |
| POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/structured-review/` | AcademicReviewService.structured_lesson_review |
| PATCH `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/update/` | PermissionService.can_publish_course |
| POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/upload-url/` | LessonService.get_upload_url, PermissionService.can_publish_course |
| GET `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/` | LessonVersionService.capture, PermissionService.can_publish_course |
| POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/` | LessonVersionService.capture, PermissionService.can_publish_course |
| POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/<uuid:version_id>/rollback/` | LessonVersionService.rollback |
| POST `/api/v1/courses/<uuid:course_id>/lessons/<uuid:lesson_id>/versions/compare/` | LessonVersionService.compare, PermissionService.can_publish_course |
| POST `/api/v1/courses/<uuid:course_id>/lessons/create/` | PermissionService.can_publish_course |
| POST `/api/v1/courses/<uuid:course_id>/lessons/reorder/` | LessonReorderService.reorder, PermissionService.can_publish_course |
| GET `/api/v1/courses/<uuid:course_id>/participation/` | EntitlementService.can_access_course, PermissionService.can_participate_as_learner |
| GET `/api/v1/courses/<uuid:course_id>/progress/` | EnrollmentService.get_enrollment, ProgressService.get_course_progress |
| GET `/api/v1/courses/<uuid:course_id>/project/` | CourseProjectService.upsert, PermissionService.can_publish_course, PermissionService.is_platform_admin |
| POST `/api/v1/courses/<uuid:course_id>/project/` | CourseProjectService.upsert, PermissionService.can_publish_course, PermissionService.is_platform_admin |
| POST `/api/v1/courses/<uuid:course_id>/project/review/` | CourseProjectService.review |
| POST `/api/v1/courses/<uuid:course_id>/project/structured-review/` | CourseProjectService.structured_review |
| GET `/api/v1/courses/<uuid:course_id>/publish-blockers/` | CourseService.publish_blockers, PermissionService.can_publish_course, PermissionService.is_academic_reviewer |
| POST `/api/v1/courses/<uuid:course_id>/publish/` | CourseService.publish_course |
| GET `/api/v1/courses/<uuid:course_id>/quality/` | CourseQualityService.readiness, PermissionService.can_publish_course |
| GET `/api/v1/courses/<uuid:course_id>/reviews/` | PermissionService.can_publish_course, PermissionService.is_platform_admin |
| POST `/api/v1/courses/<uuid:course_id>/reviews/decision/` | AcademicReviewService.review_course |
| POST `/api/v1/courses/<uuid:course_id>/reviews/submit/` | AcademicReviewService.submit_course |
| PATCH `/api/v1/courses/<uuid:course_id>/update/` | PermissionService.can_publish_course |
| GET `/api/v1/courses/academic-audit/` | PermissionService.is_academic_admin |
| GET `/api/v1/courses/author-analytics/` | InstructorAnalyticsService.summary |
| POST `/api/v1/courses/create/` | - |
| GET `/api/v1/courses/enrollments/` | - |
| PATCH `/api/v1/courses/lessons/<uuid:lesson_id>/` | LessonInlineUpdateService.update, PermissionService.can_publish_course |
| GET `/api/v1/courses/mine/` | CourseService.get_instructor_courses |
| GET `/api/v1/courses/quality-dashboard/` | CourseQualityService.dashboard |
| GET `/api/v1/courses/resources/` | ResourceLibraryService.create, ResourceLibraryService.list_for_user |
| POST `/api/v1/courses/resources/` | ResourceLibraryService.create, ResourceLibraryService.list_for_user |
| GET `/api/v1/courses/resources/<uuid:resource_id>/download/` | ResourceLibraryService.download |
| POST `/api/v1/courses/resources/<uuid:resource_id>/review/` | ResourceLibraryService.review |
| POST `/api/v1/courses/resources/<uuid:resource_id>/scan/` | MalwareScanService.scan_resource, PermissionService.is_academic_reviewer |
| POST `/api/v1/courses/resources/upload-url/` | ResourceLibraryService.request_upload |
| POST `/api/v1/courses/reviewer/assignments/<uuid:assignment_id>/reassign/` | AcademicReviewAssignmentService.reassign |
| POST `/api/v1/courses/reviewer/assignments/<uuid:assignment_id>/response/` | AcademicReviewService.instructor_response |
| GET `/api/v1/courses/reviewer/dashboard/` | AcademicReviewAssignmentService.metrics, PermissionService.is_academic_reviewer |
| GET `/api/v1/courses/reviewer/queue/` | AcademicReviewAssignmentService.assign, AcademicReviewAssignmentService.queue_for, PermissionService.is_academic_reviewer |
| POST `/api/v1/courses/reviewer/queue/` | AcademicReviewAssignmentService.assign, AcademicReviewAssignmentService.queue_for, PermissionService.is_academic_reviewer |
| POST `/api/v1/courses/webhooks/mediaconvert/` | WebhookSecurityService.verify_static_secret |
| DISPATCH `/api/v1/english/^.*$` | self.dispatch, self.setup |
| POST `/api/v1/english/^study/development/(?P<action>targets\|replace\|personal\|import\|begin-recall\|follow)/$` | require_role |
| GET `/api/v1/english/^study/development/week/(?P<kind>days\|activities\|reviews)/$` | - |
| DISPATCH `/api/v1/english/classroom/document-store/` | - |
| DISPATCH `/api/v1/english/classroom/media-gate/` | - |
| GET `/api/v1/english/dashboard/` | - |
| GET `/api/v1/english/display-currency/` | - |
| PUT `/api/v1/english/display-currency/` | - |
| GET `/api/v1/english/lessons/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/actions/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/attendance/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/attendance/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/<slug:operation>/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/<slug:operation>/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/activities/` | self.authority |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/activities/` | self.authority |
| GET `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/` | self.authority |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/` | self.authority |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/uploads/` | self.authority |
| DELETE `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/uploads/<uuid:client_id>/` | self.authority |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/document/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/extensions/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/extensions/<uuid:proposal_id>/decision/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/interactions/` | self.authority |
| GET `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/pages/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/classroom/<uuid:lease_id>/pages/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/factual-report/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/feedback/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/feedback/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/feedback/<uuid:revision>/viewed/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/homework/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/files/<uuid:file_id>/` | - |
| POST `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/uploads/` | - |
| DELETE `/api/v1/english/lessons/<uuid:pk>/homework/<uuid:aid>/uploads/<uuid:key>/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/materials/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/materials/<uuid:room_id>/activities/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/materials/<uuid:room_id>/chat/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/materials/<uuid:room_id>/files/<uuid:file_id>/` | - |
| GET `/api/v1/english/lessons/<uuid:pk>/preparation/` | self.booking |
| PUT `/api/v1/english/lessons/<uuid:pk>/preparation/` | self.booking |
| GET `/api/v1/english/messages/` | - |
| GET `/api/v1/english/messages/<uuid:pk>/` | - |
| POST `/api/v1/english/messages/<uuid:pk>/` | - |
| POST `/api/v1/english/messages/<uuid:pk>/read/` | - |
| GET `/api/v1/english/messages/availability/` | - |
| GET `/api/v1/english/options/` | - |
| GET `/api/v1/english/placement/attempts/` | - |
| POST `/api/v1/english/placement/attempts/` | require_role |
| GET `/api/v1/english/placement/attempts/<uuid:pk>/` | - |
| POST `/api/v1/english/placement/attempts/<uuid:pk>/submit/` | - |
| GET `/api/v1/english/progress/` | - |
| GET `/api/v1/english/reviews/forms/` | PermissionService.is_platform_admin, require_permission |
| POST `/api/v1/english/reviews/forms/` | require_permission |
| DELETE `/api/v1/english/reviews/forms/<uuid:pk>/` | require_permission |
| GET `/api/v1/english/reviews/forms/<uuid:pk>/` | PermissionService.is_platform_admin, require_permission |
| POST `/api/v1/english/reviews/forms/<uuid:pk>/` | require_permission |
| PUT `/api/v1/english/reviews/forms/<uuid:pk>/` | require_permission |
| GET `/api/v1/english/reviews/offers/` | require_permission |
| POST `/api/v1/english/reviews/offers/<uuid:pk>/` | require_permission |
| GET `/api/v1/english/reviews/teacher-cancellations/<uuid:teacher_id>/` | - |
| GET `/api/v1/english/study/academic/desk/` | - |
| POST `/api/v1/english/study/academic/desk/` | check_bank_scope |
| GET `/api/v1/english/study/academic/desk/<uuid:pk>/` | - |
| POST `/api/v1/english/study/academic/desk/<uuid:pk>/` | check_bank_scope |
| GET `/api/v1/english/study/academic/desk/<uuid:pk>/editions/<int:number>/` | - |
| GET `/api/v1/english/study/academic/library/` | - |
| GET `/api/v1/english/study/academic/library/<uuid:pk>/` | - |
| GET `/api/v1/english/study/academic/library/<uuid:pk>/file/` | ResourceLibraryService.download |
| GET `/api/v1/english/study/academic/library/<uuid:pk>/teaching-source/` | require_role |
| GET `/api/v1/english/study/academic/options/` | PermissionService.editorial_scopes, can_manage |
| GET `/api/v1/english/study/academic/taxonomy/` | - |
| GET `/api/v1/english/study/attempts/` | - |
| GET `/api/v1/english/study/attempts/<uuid:pk>/` | - |
| PUT `/api/v1/english/study/attempts/<uuid:pk>/` | require_role |
| GET `/api/v1/english/study/attempts/<uuid:pk>/audio/` | - |
| GET `/api/v1/english/study/courses/` | - |
| GET `/api/v1/english/study/development/` | require_role |
| GET `/api/v1/english/study/development/words/` | require_role |
| POST `/api/v1/english/study/development/words/<uuid:pk>/recall/` | require_role |
| GET `/api/v1/english/study/plan/` | require_role |
| POST `/api/v1/english/study/plan/` | require_role |
| GET `/api/v1/english/study/practice/` | - |
| GET `/api/v1/english/study/practice/<uuid:resource>/start/` | - |
| POST `/api/v1/english/study/practice/<uuid:resource>/start/` | require_role |
| GET `/api/v1/english/study/professions/` | ProgressService.get_course_progress |
| GET `/api/v1/english/study/professions/<uuid:pk>/` | ProgressService.get_course_progress |
| GET `/api/v1/english/study/professions/manage/` | can_manage |
| POST `/api/v1/english/study/professions/manage/` | can_manage |
| POST `/api/v1/english/study/professions/manage/<uuid:pk>/` | can_manage |
| GET `/api/v1/english/study/reviews/` | require_role |
| POST `/api/v1/english/study/reviews/<uuid:pk>/` | require_role |
| PUT `/api/v1/english/study/reviews/booking/<uuid:booking>/` | require_role |
| GET `/api/v1/english/study/reviews/moderation/` | require_role |
| GET `/api/v1/english/teachers/` | - |
| GET `/api/v1/english/teachers/<uuid:pk>/` | - |
| GET `/api/v1/english/teachers/<uuid:pk>/availability/` | - |
| POST `/api/v1/english/teachers/<uuid:pk>/conversation/` | require_role |
| GET `/api/v1/english/teachers/<uuid:pk>/reviews/` | - |
| GET `/api/v1/english/teaching-calendar/` | - |
| PUT `/api/v1/english/teaching-calendar/` | self.get |
| GET `/api/v1/english/teaching-calendar/preview/` | - |
| GET `/api/v1/english/teaching-offer/` | require_role |
| PUT `/api/v1/english/teaching-offer/` | check_edit_token, require_role |
| POST `/api/v1/english/teaching-offer/publish/` | check_edit_token, require_role |
| GET `/api/v1/english/trial-bookings/requests/<uuid:key>/` | require_role |
| POST `/api/v1/english/trial-bookings/requests/<uuid:key>/` | require_role |
| GET `/api/v1/geo/bootstrap/` | - |
| GET `/api/v1/geo/countries/` | - |
| GET `/api/v1/geo/countries/<str:code>/` | - |
| GET `/api/v1/geo/countries/<str:code>/settings/` | - |
| GET `/api/v1/geo/currencies/` | - |
| GET `/api/v1/geo/currencies/<str:code>/` | - |
| GET `/api/v1/geo/languages/` | - |
| GET `/api/v1/geo/markets/` | - |
| GET `/api/v1/geo/markets/<str:code>/` | - |
| GET `/api/v1/geo/rates/<str:from_code>/<str:to_code>/` | - |
| POST `/api/v1/geo/rates/update/` | PermissionService.explicitly_granted |
| GET `/api/v1/health/` | - |
| GET `/api/v1/health/live/` | - |
| GET `/api/v1/health/ops/` | - |
| GET `/api/v1/health/ready/` | - |
| GET `/api/v1/jobs/` | - |
| GET `/api/v1/jobs/<uuid:job_id>/` | - |
| POST `/api/v1/jobs/<uuid:job_id>/apply/` | RecruitingService.create_application |
| POST `/api/v1/jobs/<uuid:job_id>/draft/` | RecruitingService.create_timeline |
| POST `/api/v1/jobs/<uuid:job_id>/preview/` | - |
| POST `/api/v1/jobs/<uuid:job_id>/recommended-click/` | - |
| POST `/api/v1/jobs/applications/<uuid:application_id>/withdraw/` | RecruitingService.withdraw_application |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/` | EntitlementService.can_post_job, PermissionService.can_manage_organization |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/` | EntitlementService.can_post_job, PermissionService.can_manage_organization |
| PATCH `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/` | PermissionService.can_manage_job |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/archive/` | PermissionService.can_manage_job |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/publish/` | EntitlementService.can_post_job, PermissionService.can_publish_job |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/questions/` | PermissionService.can_manage_job |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/questions/` | PermissionService.can_manage_job |
| DELETE `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/questions/<uuid:question_id>/` | PermissionService.can_manage_job |
| PATCH `/api/v1/jobs/organizations/<uuid:organization_id>/<uuid:job_id>/questions/<uuid:question_id>/` | PermissionService.can_manage_job |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/` | CandidateVisibilityService.evaluate, PermissionService.can_view_application |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/assign/` | RecruitingService.create_activity, RecruitingService.create_timeline, RecruitingService.ensure_can_manage_application |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/notes/` | RecruitingService.create_activity, RecruitingService.create_timeline, RecruitingService.ensure_can_manage_application |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/notes/` | RecruitingService.create_activity, RecruitingService.create_timeline, RecruitingService.ensure_can_manage_application |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/stage/` | RecruitingService.transition_application |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/applications/<uuid:application_id>/timeline/` | PermissionService.can_view_application |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-archive/` | RecruitingService.archive_application |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-reject/` | RecruitingService.transition_application |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/applications/bulk-stage/` | RecruitingService.transition_application |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/candidates/` | CandidateVisibilityService.evaluate_search_result, CandidateVisibilityService.visible_candidate_filter |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/candidates/<uuid:candidate_id>/unlock/` | CandidateVisibilityService.can_unlock_candidate, EntitlementService.can_search_candidates, EntitlementService.get_recruiter_entitlement |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/dashboard/` | RecruitingService.dashboard_summary |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/` | RecruitingService.schedule_interview |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/` | RecruitingService.schedule_interview |
| PATCH `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/` | NotificationService.notify, PermissionService.can_manage_interview, RecruitingService.create_timeline, RecruitingService.transition_application |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/feedback/` | PermissionService.can_manage_interview, RecruitingService.create_timeline |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/interviews/<uuid:interview_id>/scorecard/` | PermissionService.can_manage_interview, RecruitingService.create_timeline |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/pipeline/` | - |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/` | RecruitingService.save_candidate |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/` | RecruitingService.save_candidate |
| DELETE `/api/v1/jobs/organizations/<uuid:organization_id>/saved-candidates/<uuid:candidate_id>/` | - |
| GET `/api/v1/jobs/organizations/<uuid:organization_id>/talent-pools/` | - |
| POST `/api/v1/jobs/organizations/<uuid:organization_id>/talent-pools/` | - |
| POST `/api/v1/jobs/recruit/` | - |
| GET `/api/v1/jobs/student/alerts/` | - |
| POST `/api/v1/jobs/student/alerts/` | - |
| GET `/api/v1/jobs/student/applications/` | - |
| GET `/api/v1/jobs/student/applications/<uuid:application_id>/` | - |
| POST `/api/v1/jobs/student/applications/<uuid:application_id>/submit/` | RecruitingService.create_activity, RecruitingService.create_timeline |
| GET `/api/v1/jobs/student/collections/` | - |
| POST `/api/v1/jobs/student/collections/` | - |
| GET `/api/v1/jobs/student/dashboard/` | - |
| GET `/api/v1/jobs/student/recently-viewed/` | - |
| GET `/api/v1/jobs/student/saved/` | - |
| POST `/api/v1/jobs/student/saved/` | - |
| DELETE `/api/v1/jobs/student/saved/<uuid:job_id>/` | - |
| GET `/api/v1/notifications/` | - |
| POST `/api/v1/notifications/<uuid:notification_id>/read/` | - |
| GET `/api/v1/notifications/delivery-history/` | - |
| POST `/api/v1/notifications/email/provider-webhook/` | EmailProviderWebhookService.process_event |
| GET `/api/v1/notifications/preferences/` | - |
| PATCH `/api/v1/notifications/preferences/` | - |
| POST `/api/v1/notifications/read-all/` | - |
| POST `/api/v1/notifications/resubscribe/` | - |
| POST `/api/v1/notifications/unsubscribe/` | - |
| POST `/api/v1/notifications/unsubscribe/<str:token>/` | - |
| GET `/api/v1/organizations/` | OrganizationService.create_organization, PermissionService.is_platform_admin |
| POST `/api/v1/organizations/` | OrganizationService.create_organization, PermissionService.is_platform_admin |
| GET `/api/v1/organizations/<uuid:organization_id>/` | PermissionService.can_view_organization |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/analytics/` | EnterpriseOrganizationService.dashboard, EnterpriseOrganizationService.hierarchy_summary |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/audit/` | EnterpriseOrganizationService.csv_export, EnterpriseOrganizationService.ensure_can_export, EnterpriseOrganizationService.xlsx_export |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/branding/` | EnterpriseOrganizationService.get_or_create_profile |
| PATCH `/api/v1/organizations/<uuid:organization_id>/enterprise/branding/` | EnterpriseOrganizationService.get_or_create_profile |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/branding/upload/` | EnterpriseOrganizationService.update_branding_asset |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/` | - |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/` | - |
| DELETE `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/` | PermissionService.can_manage_cohort, PermissionService.can_view_enterprise_reports |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/` | PermissionService.can_manage_cohort, PermissionService.can_view_enterprise_reports |
| PATCH `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/` | PermissionService.can_manage_cohort, PermissionService.can_view_enterprise_reports |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/cohorts/<uuid:cohort_id>/members/` | - |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/dashboard/` | EnterpriseOrganizationService.dashboard, EnterpriseOrganizationService.get_or_create_policy, EnterpriseOrganizationService.get_or_create_profile, EnterpriseOrganizationService.hierarchy_summary, PermissionService.can_manage_organization |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/` | - |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/` | - |
| DELETE `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/` | PermissionService.can_manage_department, PermissionService.can_view_enterprise_reports |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/` | PermissionService.can_manage_department, PermissionService.can_view_enterprise_reports |
| PATCH `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/` | PermissionService.can_manage_department, PermissionService.can_view_enterprise_reports |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/departments/<uuid:department_id>/members/` | - |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/exports/` | EnterpriseOrganizationService.process_export, EnterpriseOrganizationService.queue_export |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/exports/` | EnterpriseOrganizationService.process_export, EnterpriseOrganizationService.queue_export |
| DELETE `/api/v1/organizations/<uuid:organization_id>/enterprise/exports/<uuid:export_id>/` | - |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/exports/<uuid:export_id>/download/` | EnterpriseOrganizationService.ensure_can_export, EnterpriseOrganizationService.mark_export_downloaded |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/imports/` | EnterpriseOrganizationService.bulk_import |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/imports/<uuid:import_id>/<str:file_kind>/download/` | EnterpriseOrganizationService.csv_export |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/imports/jobs/` | - |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/imports/template/` | EnterpriseOrganizationService.csv_export, EnterpriseOrganizationService.import_template |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/lifecycle/` | EnterpriseOrganizationService.lifecycle_transition |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/policies/` | EnterpriseOrganizationService.get_or_create_policy |
| PATCH `/api/v1/organizations/<uuid:organization_id>/enterprise/policies/` | EnterpriseOrganizationService.get_or_create_policy |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/reports/` | EnterpriseOrganizationService.process_report, EnterpriseOrganizationService.queue_report |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/reports/` | EnterpriseOrganizationService.process_report, EnterpriseOrganizationService.queue_report |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/roles/` | OrganizationService.change_member_role |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/roles/` | OrganizationService.change_member_role |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/settings/` | EnterpriseOrganizationService.get_or_create_policy, EnterpriseOrganizationService.get_or_create_profile |
| PATCH `/api/v1/organizations/<uuid:organization_id>/enterprise/settings/` | EnterpriseOrganizationService.get_or_create_policy, EnterpriseOrganizationService.get_or_create_profile |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/` | - |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/` | - |
| DELETE `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/` | PermissionService.can_manage_team, PermissionService.can_view_enterprise_reports |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/` | PermissionService.can_manage_team, PermissionService.can_view_enterprise_reports |
| PATCH `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/` | PermissionService.can_manage_team, PermissionService.can_view_enterprise_reports |
| POST `/api/v1/organizations/<uuid:organization_id>/enterprise/teams/<uuid:team_id>/members/` | - |
| GET `/api/v1/organizations/<uuid:organization_id>/enterprise/worker-jobs/` | EnterpriseOrganizationService._worker_key, EnterpriseOrganizationService.record_worker_event, PermissionService.can_manage_organization |
| POST `/api/v1/organizations/<uuid:organization_id>/invitations/` | OrganizationService.invite_member |
| GET `/api/v1/organizations/<uuid:organization_id>/members/` | PermissionService.can_view_organization |
| DELETE `/api/v1/organizations/<uuid:organization_id>/members/<uuid:membership_id>/` | OrganizationService.remove_member |
| PATCH `/api/v1/organizations/<uuid:organization_id>/members/<uuid:membership_id>/role/` | OrganizationService.change_member_role |
| GET `/api/v1/organizations/<uuid:organization_id>/recruiter-settings/` | EntitlementService.active_recruiter_seats, EntitlementService.get_recruiter_entitlement, EntitlementService.has_active_recruiter_entitlement, EntitlementService.max_recruiter_seats, PermissionService.can_manage_organization, PermissionService.can_view_organization |
| POST `/api/v1/organizations/invitations/accept/` | OrganizationService.accept_invitation |
| POST `/api/v1/payments/billing-portal/` | PaymentService.create_billing_portal_session |
| POST `/api/v1/payments/checkout/` | PaymentService.create_checkout_session |
| GET `/api/v1/payments/subscription/` | - |
| POST `/api/v1/payments/webhook/` | PaymentService.handle_checkout_complete, PaymentService.handle_subscription_deleted, PaymentService.handle_subscription_updated, WebhookSecurityService.require_configured_secret |
| GET `/api/v1/platform/audit/` | _require_platform_admin |
| GET `/api/v1/platform/management/dashboard/` | PermissionService.is_platform_admin |
| GET `/api/v1/platform/operations/` | PermissionService.can_manage_verification, _require_platform_admin |
| POST `/api/v1/platform/operations/<str:resource>/<uuid:object_id>/<str:action>/` | _require_platform_admin |
| GET `/api/v1/platform/verification/` | PermissionService.can_manage_verification, _require_platform_admin |
| GET `/api/v1/platform/verification/<uuid:request_id>/` | PermissionService.can_manage_verification, _require_platform_admin |
| POST `/api/v1/platform/verification/<uuid:request_id>/<str:action>/` | _require_platform_admin |
| GET `/api/v1/profiles/me/languages/<str:code>/` | - |
| PUT `/api/v1/profiles/me/languages/<str:code>/` | - |
| GET `/api/v1/schema/` | self._get_schema_response |
| GET `/api/v1/schema/redoc/` | self._dump, self._get_schema_url, self._redoc_standalone |
| GET `/api/v1/schema/swagger-ui/` | self._dump, self._get_csrf_header_name, self._get_schema_auth_names, self._get_schema_url, self._swagger_ui_favicon, self._swagger_ui_resource |
| GET `/api/v1/search/` | - |
| POST `/api/v1/staff/appointments/<uuid:pk>/` | g.describe, g.withdraw |
| GET `/api/v1/staff/invitations/` | - |
| POST `/api/v1/staff/invitations/` | g.describe, g.invitation |
| GET `/api/v1/staff/invitations/<uuid:pk>/<str:action>/` | - |
| POST `/api/v1/staff/invitations/<uuid:pk>/<str:action>/` | g.describe, g.invitation |
| GET `/api/v1/staff/management/<str:section>/` | g.describe, g.managers, g.may_manage, g.verified, self.allowed |
| POST `/api/v1/staff/management/<str:section>/` | g.accounts, g.attest, g.audit, g.describe, g.invite, self.allowed |
| GET `/api/v1/staff/workspaces/` | PermissionService.can_participate_as_learner, PermissionService.editorial_scopes, PermissionService.is_platform_admin, g.managers |
| GET `/api/v1/tracks/` | - |
| GET `/api/v1/tracks/<slug:slug>/` | - |
| POST `/api/v1/tracks/<slug:slug>/enroll/` | PermissionService.can_participate_as_learner |
| POST `/api/v1/tracks/<slug:slug>/progress/` | - |
| GET `/api/v1/tracks/categories/` | - |
| GET `/api/v1/tracks/mine/` | - |
| GET `/api/v1/verification/my-status/` | - |
| GET `/api/v1/verification/staff/audit-log/` | - |
| GET `/api/v1/verification/staff/documents/<uuid:document_id>/signed-url/` | - |
| GET `/api/v1/verification/staff/queue/` | - |
| GET `/api/v1/verification/staff/queue/<uuid:request_id>/` | - |
| POST `/api/v1/verification/staff/queue/<uuid:request_id>/approve/` | - |
| POST `/api/v1/verification/staff/queue/<uuid:request_id>/assign/` | - |
| POST `/api/v1/verification/staff/queue/<uuid:request_id>/more-info/` | - |
| POST `/api/v1/verification/staff/queue/<uuid:request_id>/reject/` | - |
| POST `/api/v1/verification/staff/subjects/<str:subject_type>/<uuid:subject_id>/reinstate/` | - |
| POST `/api/v1/verification/staff/subjects/<str:subject_type>/<uuid:subject_id>/suspend/` | - |
| POST `/api/v1/verification/submit/` | PermissionService.can_manage_verification |
| POST `/api/v1/verification/upload/` | PermissionService.can_manage_verification |
| DISPATCH `/health/` | - |
| DISPATCH `/social/complete/<str:backend>/` | - |
| DISPATCH `/social/disconnect/<str:backend>/` | - |
| DISPATCH `/social/disconnect/<str:backend>/<int:association_id>/` | - |
| DISPATCH `/social/login/<str:backend>/` | - |

## Registered model administration
Inherited framework permission methods are model permissions, not evidence of a domain-specific check. Per-instance, bulk and delegated actions require separate acceptance.
| Model | Admin class | Locally overridden authorization / persistence hooks |
|---|---|---|
| ai_platform.AIAuditExport | backend/apps/ai_platform/admin.py:458 | No local override on class; inspect inherited behavior |
| ai_platform.AIBudgetPolicy | backend/apps/ai_platform/admin.py:121 | No local override on class; inspect inherited behavior |
| ai_platform.AICalibrationReport | backend/apps/ai_platform/admin.py:370 | No local override on class; inspect inherited behavior |
| ai_platform.AICareerAssessment | backend/apps/ai_platform/admin.py:290 | No local override on class; inspect inherited behavior |
| ai_platform.AICareerCoachingSummary | backend/apps/ai_platform/admin.py:314 | No local override on class; inspect inherited behavior |
| ai_platform.AICareerGoal | backend/apps/ai_platform/admin.py:282 | No local override on class; inspect inherited behavior |
| ai_platform.AICareerRoadmap | backend/apps/ai_platform/admin.py:298 | No local override on class; inspect inherited behavior |
| ai_platform.AICareerSkillGap | backend/apps/ai_platform/admin.py:306 | No local override on class; inspect inherited behavior |
| ai_platform.AIChangeHistory | backend/apps/ai_platform/admin.py:442 | No local override on class; inspect inherited behavior |
| ai_platform.AIComparisonReport | backend/apps/ai_platform/admin.py:450 | No local override on class; inspect inherited behavior |
| ai_platform.AIConversation | backend/apps/ai_platform/admin.py:83 | No local override on class; inspect inherited behavior |
| ai_platform.AIEvaluationDataset | backend/apps/ai_platform/admin.py:229 | No local override on class; inspect inherited behavior |
| ai_platform.AIEvaluationResult | backend/apps/ai_platform/admin.py:244 | No local override on class; inspect inherited behavior |
| ai_platform.AIEvaluationReview | backend/apps/ai_platform/admin.py:410 | No local override on class; inspect inherited behavior |
| ai_platform.AIEvaluationRun | backend/apps/ai_platform/admin.py:237 | No local override on class; inspect inherited behavior |
| ai_platform.AIFairnessReport | backend/apps/ai_platform/admin.py:378 | No local override on class; inspect inherited behavior |
| ai_platform.AIFeatureFlag | backend/apps/ai_platform/admin.py:152 | No local override on class; inspect inherited behavior |
| ai_platform.AIFeedback | backend/apps/ai_platform/admin.py:394 | No local override on class; inspect inherited behavior |
| ai_platform.AIGeneratedQuiz | backend/apps/ai_platform/admin.py:354 | No local override on class; inspect inherited behavior |
| ai_platform.AIInterviewAnswerEvaluation | backend/apps/ai_platform/admin.py:266 | No local override on class; inspect inherited behavior |
| ai_platform.AIInterviewQuestion | backend/apps/ai_platform/admin.py:259 | No local override on class; inspect inherited behavior |
| ai_platform.AIInterviewSession | backend/apps/ai_platform/admin.py:251 | No local override on class; inspect inherited behavior |
| ai_platform.AIInterviewTemplate | backend/apps/ai_platform/admin.py:274 | No local override on class; inspect inherited behavior |
| ai_platform.AIJob | backend/apps/ai_platform/admin.py:129 | No local override on class; inspect inherited behavior |
| ai_platform.AILearningTutorSession | backend/apps/ai_platform/admin.py:330 | No local override on class; inspect inherited behavior |
| ai_platform.AILessonIntelligence | backend/apps/ai_platform/admin.py:338 | No local override on class; inspect inherited behavior |
| ai_platform.AIModelConfiguration | backend/apps/ai_platform/admin.py:67 | No local override on class; inspect inherited behavior |
| ai_platform.AIModerationResult | backend/apps/ai_platform/admin.py:144 | No local override on class; inspect inherited behavior |
| ai_platform.AIPrivacyReport | backend/apps/ai_platform/admin.py:386 | No local override on class; inspect inherited behavior |
| ai_platform.AIPromptTemplate | backend/apps/ai_platform/admin.py:75 | No local override on class; inspect inherited behavior |
| ai_platform.AIProvider | backend/apps/ai_platform/admin.py:59 | No local override on class; inspect inherited behavior |
| ai_platform.AIQuizFeedback | backend/apps/ai_platform/admin.py:362 | No local override on class; inspect inherited behavior |
| ai_platform.AIRecruiterReport | backend/apps/ai_platform/admin.py:322 | No local override on class; inspect inherited behavior |
| ai_platform.AIRedTeamResult | backend/apps/ai_platform/admin.py:426 | No local override on class; inspect inherited behavior |
| ai_platform.AIRedTeamSuite | backend/apps/ai_platform/admin.py:418 | No local override on class; inspect inherited behavior |
| ai_platform.AIReleaseGate | backend/apps/ai_platform/admin.py:434 | No local override on class; inspect inherited behavior |
| ai_platform.AIRequest | backend/apps/ai_platform/admin.py:91 | No local override on class; inspect inherited behavior |
| ai_platform.AIResponse | backend/apps/ai_platform/admin.py:99 | No local override on class; inspect inherited behavior |
| ai_platform.AIResponseCache | backend/apps/ai_platform/admin.py:402 | No local override on class; inspect inherited behavior |
| ai_platform.AIResult | backend/apps/ai_platform/admin.py:137 | No local override on class; inspect inherited behavior |
| ai_platform.AIStudyPlan | backend/apps/ai_platform/admin.py:346 | No local override on class; inspect inherited behavior |
| ai_platform.AITokenUsage | backend/apps/ai_platform/admin.py:106 | No local override on class; inspect inherited behavior |
| ai_platform.AIUsage | backend/apps/ai_platform/admin.py:113 | No local override on class; inspect inherited behavior |
| ai_platform.KnowledgeChunk | backend/apps/ai_platform/admin.py:191 | No local override on class; inspect inherited behavior |
| ai_platform.KnowledgeCollection | backend/apps/ai_platform/admin.py:175 | No local override on class; inspect inherited behavior |
| ai_platform.KnowledgeDocument | backend/apps/ai_platform/admin.py:183 | No local override on class; inspect inherited behavior |
| ai_platform.RetrievalEvaluationDataset | backend/apps/ai_platform/admin.py:206 | No local override on class; inspect inherited behavior |
| ai_platform.RetrievalEvaluationResult | backend/apps/ai_platform/admin.py:221 | No local override on class; inspect inherited behavior |
| ai_platform.RetrievalEvaluationRun | backend/apps/ai_platform/admin.py:214 | No local override on class; inspect inherited behavior |
| ai_platform.RetrievalEvent | backend/apps/ai_platform/admin.py:198 | No local override on class; inspect inherited behavior |
| ai_platform.VectorCollection | backend/apps/ai_platform/admin.py:160 | No local override on class; inspect inherited behavior |
| ai_platform.VectorDocument | backend/apps/ai_platform/admin.py:167 | No local override on class; inspect inherited behavior |
| analytics.AnalyticsEvent | backend/apps/analytics/admin.py:6 | has_add_permission, has_change_permission, has_delete_permission |
| assessments.CourseRating | backend/apps/assessments/admin.py:50 | No local override on class; inspect inherited behavior |
| assessments.QuestionReviewDecision | backend/apps/assessments/admin.py:57 | No local override on class; inspect inherited behavior |
| assessments.QuizAttempt | backend/apps/assessments/admin.py:43 | No local override on class; inspect inherited behavior |
| assessments.QuizQuestion | backend/apps/assessments/admin.py:6 | No local override on class; inspect inherited behavior |
| audit.AuditLog | backend/apps/audit/admin.py:6 | has_add_permission, has_change_permission, has_delete_permission |
| auth.Group | django.contrib.auth.admin.GroupAdmin | No local override on class; inspect inherited behavior |
| careers.CareerResume | backend/apps/careers/admin.py:44 | No local override on class; inspect inherited behavior |
| careers.Portfolio | backend/apps/careers/admin.py:18 | No local override on class; inspect inherited behavior |
| careers.PortfolioAIReview | backend/apps/careers/admin.py:92 | has_add_permission, has_change_permission |
| careers.PortfolioProject | backend/apps/careers/admin.py:28 | No local override on class; inspect inherited behavior |
| careers.Resume | backend/apps/careers/admin.py:36 | No local override on class; inspect inherited behavior |
| careers.ResumeAIReview | backend/apps/careers/admin.py:52 | has_add_permission, has_change_permission |
| certificates.Certificate | backend/apps/certificates/admin.py:4 | No local override on class; inspect inherited behavior |
| courses.AcademicOverrideLog | backend/apps/courses/admin.py:200 | has_add_permission, has_change_permission |
| courses.AcademicReviewerProfile | backend/apps/courses/admin.py:135 | No local override on class; inspect inherited behavior |
| courses.Course | backend/apps/courses/admin.py:21 | No local override on class; inspect inherited behavior |
| courses.CourseProject | backend/apps/courses/admin.py:98 | No local override on class; inspect inherited behavior |
| courses.CourseProjectReviewDecision | backend/apps/courses/admin.py:191 | No local override on class; inspect inherited behavior |
| courses.CourseReview | backend/apps/courses/admin.py:80 | No local override on class; inspect inherited behavior |
| courses.Enrollment | backend/apps/courses/admin.py:66 | No local override on class; inspect inherited behavior |
| courses.Lesson | backend/apps/courses/admin.py:39 | No local override on class; inspect inherited behavior |
| courses.LessonProgress | backend/apps/courses/admin.py:74 | No local override on class; inspect inherited behavior |
| courses.LessonStructuredReview | backend/apps/courses/admin.py:182 | No local override on class; inspect inherited behavior |
| courses.LessonVersion | backend/apps/courses/admin.py:89 | No local override on class; inspect inherited behavior |
| courses.ResourceLibraryItem | backend/apps/courses/admin.py:114 | No local override on class; inspect inherited behavior |
| courses.ReviewAssignment | backend/apps/courses/admin.py:157 | No local override on class; inspect inherited behavior |
| courses.VideoLesson | backend/apps/courses/admin.py:59 | No local override on class; inspect inherited behavior |
| django_celery_beat.ClockedSchedule | django_celery_beat.admin.ClockedScheduleAdmin | No local override on class; inspect inherited behavior |
| django_celery_beat.CrontabSchedule | django_celery_beat.admin.CrontabScheduleAdmin | No local override on class; inspect inherited behavior |
| django_celery_beat.IntervalSchedule | django_celery_beat.admin.IntervalScheduleAdmin | No local override on class; inspect inherited behavior |
| django_celery_beat.PeriodicTask | django_celery_beat.admin.PeriodicTaskAdmin | actions, get_queryset |
| django_celery_beat.SolarSchedule | django_celery_beat.admin.SolarScheduleAdmin | No local override on class; inspect inherited behavior |
| geo.Country | backend/apps/geo/admin.py:13 | No local override on class; inspect inherited behavior |
| geo.CountrySettings | backend/apps/geo/admin.py:32 | No local override on class; inspect inherited behavior |
| geo.Currency | backend/apps/geo/admin.py:20 | No local override on class; inspect inherited behavior |
| geo.ExchangeRate | backend/apps/geo/admin.py:38 | No local override on class; inspect inherited behavior |
| geo.Language | backend/apps/geo/admin.py:26 | No local override on class; inspect inherited behavior |
| geo.Market | backend/apps/geo/admin.py:6 | No local override on class; inspect inherited behavior |
| jobs.ApplicationActivity | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.ApplicationAttachment | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.ApplicationNote | backend/apps/jobs/admin.py:61 | No local override on class; inspect inherited behavior |
| jobs.ApplicationTimeline | backend/apps/jobs/admin.py:53 | No local override on class; inspect inherited behavior |
| jobs.Interview | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.InterviewFeedback | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.InterviewParticipant | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.InterviewScorecard | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.JobAlert | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.JobApplication | backend/apps/jobs/admin.py:44 | No local override on class; inspect inherited behavior |
| jobs.JobListing | backend/apps/jobs/admin.py:23 | No local override on class; inspect inherited behavior |
| jobs.RecentlyViewedJob | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.RecruiterWaitlist | backend/apps/jobs/admin.py:32 | actions |
| jobs.SavedCandidate | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.SavedJob | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.SavedJobCollection | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| jobs.TalentPool | django.contrib.admin.options.ModelAdmin | actions, delete_model, delete_queryset, get_actions, save_model |
| notifications.EmailDelivery | backend/apps/notifications/admin.py:52 | actions, has_add_permission, has_delete_permission |
| notifications.EmailSuppression | backend/apps/notifications/admin.py:83 | No local override on class; inspect inherited behavior |
| notifications.Notification | backend/apps/notifications/admin.py:16 | No local override on class; inspect inherited behavior |
| notifications.NotificationPreference | backend/apps/notifications/admin.py:76 | No local override on class; inspect inherited behavior |
| notifications.NotificationUnsubscribeToken | backend/apps/notifications/admin.py:90 | No local override on class; inspect inherited behavior |
| organizations.BulkImportJob | backend/apps/organizations/admin.py:133 | No local override on class; inspect inherited behavior |
| organizations.CandidateProfileUnlock | backend/apps/organizations/admin.py:63 | No local override on class; inspect inherited behavior |
| organizations.Cohort | backend/apps/organizations/admin.py:117 | No local override on class; inspect inherited behavior |
| organizations.CohortMember | backend/apps/organizations/admin.py:125 | No local override on class; inspect inherited behavior |
| organizations.DataExportJob | backend/apps/organizations/admin.py:141 | No local override on class; inspect inherited behavior |
| organizations.Department | backend/apps/organizations/admin.py:85 | No local override on class; inspect inherited behavior |
| organizations.DepartmentMember | backend/apps/organizations/admin.py:93 | No local override on class; inspect inherited behavior |
| organizations.EnterpriseReportJob | backend/apps/organizations/admin.py:149 | No local override on class; inspect inherited behavior |
| organizations.EnterpriseWorkerStatus | backend/apps/organizations/admin.py:157 | No local override on class; inspect inherited behavior |
| organizations.Organization | backend/apps/organizations/admin.py:24 | No local override on class; inspect inherited behavior |
| organizations.OrganizationInvitation | backend/apps/organizations/admin.py:40 | No local override on class; inspect inherited behavior |
| organizations.OrganizationMembership | backend/apps/organizations/admin.py:32 | No local override on class; inspect inherited behavior |
| organizations.OrganizationPolicy | backend/apps/organizations/admin.py:77 | No local override on class; inspect inherited behavior |
| organizations.OrganizationProfile | backend/apps/organizations/admin.py:70 | No local override on class; inspect inherited behavior |
| organizations.OrganizationRecruiterEntitlement | backend/apps/organizations/admin.py:48 | No local override on class; inspect inherited behavior |
| organizations.OrganizationTeam | backend/apps/organizations/admin.py:101 | No local override on class; inspect inherited behavior |
| organizations.TeamMember | backend/apps/organizations/admin.py:109 | No local override on class; inspect inherited behavior |
| payments.Subscription | backend/apps/payments/admin.py:4 | No local override on class; inspect inherited behavior |
| profiles.EnglishResource | backend/apps/profiles/admin.py:37 | actions, has_approve_permission, has_change_permission, has_delete_permission, save_model |
| social_django.Association | social_django.admin.AssociationOption | No local override on class; inspect inherited behavior |
| social_django.Nonce | social_django.admin.NonceOption | No local override on class; inspect inherited behavior |
| social_django.UserSocialAuth | social_django.admin.UserSocialAuthOption | No local override on class; inspect inherited behavior |
| token_blacklist.BlacklistedToken | rest_framework_simplejwt.token_blacklist.admin.BlacklistedTokenAdmin | get_queryset |
| token_blacklist.OutstandingToken | rest_framework_simplejwt.token_blacklist.admin.OutstandingTokenAdmin | actions, get_queryset, get_readonly_fields, has_add_permission, has_change_permission, has_delete_permission |
| tracks.CareerTrack | backend/apps/tracks/admin.py:28 | No local override on class; inspect inherited behavior |
| tracks.TrackCourse | backend/apps/tracks/admin.py:71 | No local override on class; inspect inherited behavior |
| tracks.UserTrackEnrollment | backend/apps/tracks/admin.py:60 | No local override on class; inspect inherited behavior |
| users.OAuthAccount | backend/apps/users/admin.py:62 | No local override on class; inspect inherited behavior |
| users.User | backend/apps/users/admin.py:9 | delete_queryset, get_readonly_fields, has_change_permission, has_delete_permission, save_model |

## Frontend and non-HTTP surfaces
Pages are navigation entry points, not authorization guards. The following companion index identifies implementations for manual review, not successful live tests.
### frontend/src/app: page.tsx (156)
- `frontend/src/app/(ai)/ai/admin/page.tsx`
- `frontend/src/app/(ai)/ai/career/goals/page.tsx`
- `frontend/src/app/(ai)/ai/career/history/page.tsx`
- `frontend/src/app/(ai)/ai/career/page.tsx`
- `frontend/src/app/(ai)/ai/career/roadmap/page.tsx`
- `frontend/src/app/(ai)/ai/history/page.tsx`
- `frontend/src/app/(ai)/ai/interview/history/page.tsx`
- `frontend/src/app/(ai)/ai/interview/page.tsx`
- `frontend/src/app/(ai)/ai/interview/session/[sessionId]/page.tsx`
- `frontend/src/app/(ai)/ai/learning/history/page.tsx`
- `frontend/src/app/(ai)/ai/learning/page.tsx`
- `frontend/src/app/(ai)/ai/learning/plans/page.tsx`
- `frontend/src/app/(ai)/ai/learning/records/page.tsx`
- `frontend/src/app/(ai)/ai/page.tsx`
- `frontend/src/app/(ai)/ai/quality/page.tsx`
- `frontend/src/app/(ai)/ai/recruiter/candidates/page.tsx`
- `frontend/src/app/(ai)/ai/recruiter/history/page.tsx`
- `frontend/src/app/(ai)/ai/recruiter/jobs/page.tsx`
- `frontend/src/app/(ai)/ai/recruiter/page.tsx`
- `frontend/src/app/(ai)/ai/reviewer/page.tsx`
- `frontend/src/app/(ai)/ai/settings/page.tsx`
- `frontend/src/app/(auth)/forgot-password/page.tsx`
- `frontend/src/app/(auth)/login/page.tsx`
- `frontend/src/app/(auth)/register/page.tsx`
- `frontend/src/app/(auth)/reset-password/page.tsx`
- `frontend/src/app/(auth)/verify-email/page.tsx`
- `frontend/src/app/(instructor)/instructor/content-quality/page.tsx`
- `frontend/src/app/(instructor)/instructor/courses/[id]/page.tsx`
- `frontend/src/app/(instructor)/instructor/courses/[id]/review/page.tsx`
- `frontend/src/app/(instructor)/instructor/courses/[id]/versions/page.tsx`
- `frontend/src/app/(instructor)/instructor/courses/new/page.tsx`
- `frontend/src/app/(instructor)/instructor/courses/page.tsx`
- `frontend/src/app/(instructor)/instructor/dashboard/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/availability/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/dashboard/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/lessons/[bookingId]/classroom/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/lessons/[bookingId]/materials/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/lessons/[bookingId]/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/lessons/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/preparation/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/progress/page.tsx`
- `frontend/src/app/(instructor)/instructor/language-teaching/reviews/page.tsx`
- `frontend/src/app/(organization)/organization/analytics/page.tsx`
- `frontend/src/app/(organization)/organization/audit/page.tsx`
- `frontend/src/app/(organization)/organization/branding/page.tsx`
- `frontend/src/app/(organization)/organization/cohorts/page.tsx`
- `frontend/src/app/(organization)/organization/dashboard/page.tsx`
- `frontend/src/app/(organization)/organization/departments/page.tsx`
- `frontend/src/app/(organization)/organization/export/page.tsx`
- `frontend/src/app/(organization)/organization/import/page.tsx`
- `frontend/src/app/(organization)/organization/page.tsx`
- `frontend/src/app/(organization)/organization/policies/page.tsx`
- `frontend/src/app/(organization)/organization/reports/page.tsx`
- `frontend/src/app/(organization)/organization/roles/page.tsx`
- `frontend/src/app/(organization)/organization/settings/page.tsx`
- `frontend/src/app/(organization)/organization/teams/page.tsx`
- `frontend/src/app/(platform)/platform/academic-audit/page.tsx`
- `frontend/src/app/(platform)/platform/audit/page.tsx`
- `frontend/src/app/(platform)/platform/dashboard/page.tsx`
- `frontend/src/app/(platform)/platform/english-reviews/page.tsx`
- `frontend/src/app/(platform)/platform/operations/page.tsx`
- `frontend/src/app/(platform)/platform/staff/page.tsx`
- `frontend/src/app/(platform)/platform/verification/page.tsx`
- `frontend/src/app/(public)/about/page.tsx`
- `frontend/src/app/(public)/accessibility/page.tsx`
- `frontend/src/app/(public)/blog/page.tsx`
- `frontend/src/app/(public)/careers/page.tsx`
- `frontend/src/app/(public)/contact/page.tsx`
- `frontend/src/app/(public)/courses/[slug]/page.tsx`
- `frontend/src/app/(public)/courses/page.tsx`
- `frontend/src/app/(public)/help/page.tsx`
- `frontend/src/app/(public)/jobs/[jobId]/page.tsx`
- `frontend/src/app/(public)/jobs/page.tsx`
- `frontend/src/app/(public)/page.tsx`
- `frontend/src/app/(public)/privacy/page.tsx`
- `frontend/src/app/(public)/recruit/page.tsx`
- `frontend/src/app/(public)/search/page.tsx`
- `frontend/src/app/(public)/security/page.tsx`
- `frontend/src/app/(public)/terms/page.tsx`
- `frontend/src/app/(public)/tracks/[slug]/page.tsx`
- `frontend/src/app/(public)/tracks/page.tsx`
- `frontend/src/app/(public)/u/[username]/page.tsx`
- `frontend/src/app/(public)/verify/[certNumber]/page.tsx`
- `frontend/src/app/(public)/verify/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/applications/[applicationId]/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/candidates/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/dashboard/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/interviews/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/jobs/[jobId]/edit/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/jobs/[jobId]/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/jobs/new/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/jobs/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/pipeline/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/saved-candidates/page.tsx`
- `frontend/src/app/(recruiter)/recruiter/settings/page.tsx`
- `frontend/src/app/(reviewer)/reviewer/courses/[courseId]/page.tsx`
- `frontend/src/app/(reviewer)/reviewer/dashboard/page.tsx`
- `frontend/src/app/(reviewer)/reviewer/lessons/[lessonId]/page.tsx`
- `frontend/src/app/(reviewer)/reviewer/projects/[projectId]/page.tsx`
- `frontend/src/app/(reviewer)/reviewer/questions/[questionId]/page.tsx`
- `frontend/src/app/(reviewer)/reviewer/queue/page.tsx`
- `frontend/src/app/(student)/applications/page.tsx`
- `frontend/src/app/(student)/career-profile/page.tsx`
- `frontend/src/app/(student)/certificates/page.tsx`
- `frontend/src/app/(student)/dashboard/page.tsx`
- `frontend/src/app/(student)/language-learning/academic/page.tsx`
- `frontend/src/app/(student)/language-learning/career-english/[id]/page.tsx`
- `frontend/src/app/(student)/language-learning/career-english/manage/page.tsx`
- `frontend/src/app/(student)/language-learning/career-english/material/[id]/page.tsx`
- `frontend/src/app/(student)/language-learning/career-english/page.tsx`
- `frontend/src/app/(student)/language-learning/continue/page.tsx`
- `frontend/src/app/(student)/language-learning/courses/page.tsx`
- `frontend/src/app/(student)/language-learning/curriculum/page.tsx`
- `frontend/src/app/(student)/language-learning/dashboard/page.tsx`
- `frontend/src/app/(student)/language-learning/lessons/[bookingId]/classroom/page.tsx`
- `frontend/src/app/(student)/language-learning/lessons/[bookingId]/materials/page.tsx`
- `frontend/src/app/(student)/language-learning/lessons/[bookingId]/page.tsx`
- `frontend/src/app/(student)/language-learning/lessons/device-check/page.tsx`
- `frontend/src/app/(student)/language-learning/lessons/page.tsx`
- `frontend/src/app/(student)/language-learning/messages/[id]/page.tsx`
- `frontend/src/app/(student)/language-learning/messages/page.tsx`
- `frontend/src/app/(student)/language-learning/page.tsx`
- `frontend/src/app/(student)/language-learning/placement/[id]/page.tsx`
- `frontend/src/app/(student)/language-learning/placement/history/page.tsx`
- `frontend/src/app/(student)/language-learning/placement/page.tsx`
- `frontend/src/app/(student)/language-learning/plan/page.tsx`
- `frontend/src/app/(student)/language-learning/practice/attempt/[id]/page.tsx`
- `frontend/src/app/(student)/language-learning/practice/history/page.tsx`
- `frontend/src/app/(student)/language-learning/practice/page.tsx`
- `frontend/src/app/(student)/language-learning/progress/page.tsx`
- `frontend/src/app/(student)/language-learning/reviews/page.tsx`
- `frontend/src/app/(student)/language-learning/teachers/[id]/page.tsx`
- `frontend/src/app/(student)/language-learning/teachers/page.tsx`
- `frontend/src/app/(student)/language-learning/vocabulary/page.tsx`
- `frontend/src/app/(student)/language-learning/week/[kind]/page.tsx`
- `frontend/src/app/(student)/learn/[courseSlug]/[lessonId]/page.tsx`
- `frontend/src/app/(student)/onboarding/page.tsx`
- `frontend/src/app/(student)/portfolio/edit/page.tsx`
- `frontend/src/app/(student)/portfolio/page.tsx`
- `frontend/src/app/(student)/quiz/[courseId]/page.tsx`
- `frontend/src/app/(student)/resume/edit/page.tsx`
- `frontend/src/app/(student)/resume/page.tsx`
- `frontend/src/app/(student)/resumes/[resumeId]/edit/page.tsx`
- `frontend/src/app/(student)/resumes/[resumeId]/page.tsx`
- `frontend/src/app/(student)/resumes/new/page.tsx`
- `frontend/src/app/(student)/resumes/page.tsx`
- `frontend/src/app/(student)/saved-jobs/page.tsx`
- `frontend/src/app/(student)/staff/invitations/page.tsx`
- `frontend/src/app/payment/cancelled/page.tsx`
- `frontend/src/app/payment/success/page.tsx`
- `frontend/src/app/review/english-teacher-ratings/page.tsx`
- `frontend/src/app/settings/notifications/page.tsx`
- `frontend/src/app/settings/privacy/page.tsx`
- `frontend/src/app/subscribe/page.tsx`
### frontend/src/app: route.ts (0)
### backend: admin.py (17)
- `backend/apps/ai_platform/admin.py`
- `backend/apps/analytics/admin.py`
- `backend/apps/assessments/admin.py`
- `backend/apps/audit/admin.py`
- `backend/apps/careers/admin.py`
- `backend/apps/certificates/admin.py`
- `backend/apps/courses/admin.py`
- `backend/apps/geo/admin.py`
- `backend/apps/jobs/admin.py`
- `backend/apps/notifications/admin.py`
- `backend/apps/organizations/admin.py`
- `backend/apps/payments/admin.py`
- `backend/apps/profiles/admin.py`
- `backend/apps/tracks/admin.py`
- `backend/apps/trust/admin.py`
- `backend/apps/users/admin.py`
- `backend/apps/verification/admin.py`
### backend: *task*.py (2)
- `backend/apps/organizations/tasks.py`
- `backend/apps/profiles/tasks.py`
### backend: *consumer*.py (0)
### backend: *routing*.py (0)
### backend: *serializer*.py (10)
- `backend/apps/ai_platform/serializers.py`
- `backend/apps/assessments/serializers.py`
- `backend/apps/careers/serializers.py`
- `backend/apps/courses/serializers.py`
- `backend/apps/geo/serializers.py`
- `backend/apps/organizations/serializers.py`
- `backend/apps/profiles/serializers.py`
- `backend/apps/tracks/serializers.py`
- `backend/apps/users/serializers.py`
- `backend/apps/verification/serializers.py`
### backend: *websocket*.py (0)
### backend/tasks: *.py (5)
- `backend/tasks/__init__.py`
- `backend/tasks/celery.py`
- `backend/tasks/certificates.py`
- `backend/tasks/email.py`
- `backend/tasks/video.py`
### frontend/classroom: *.mjs (4)
- `frontend/classroom/assets.mjs`
- `frontend/classroom/document-schema.mjs`
- `frontend/classroom/sync.mjs`
- `frontend/classroom/validate-update.mjs`
### tools/classroom: *.mjs (7)
- `tools/classroom/boundary.mjs`
- `tools/classroom/check-media-idle.mjs`
- `tools/classroom/media-origins.mjs`
- `tools/classroom/media-origins.test.mjs`
- `tools/classroom/origin.mjs`
- `tools/classroom/presenter.mjs`
- `tools/classroom/presenter.test.mjs`
### backend/apps: *service*.py (13)
- `backend/apps/ai_platform/services.py`
- `backend/apps/analytics/services.py`
- `backend/apps/assessments/services.py`
- `backend/apps/careers/services.py`
- `backend/apps/certificates/services.py`
- `backend/apps/courses/services.py`
- `backend/apps/jobs/services.py`
- `backend/apps/organizations/services.py`
- `backend/apps/payments/services.py`
- `backend/apps/profiles/services.py`
- `backend/apps/trust/services.py`
- `backend/apps/users/services.py`
- `backend/apps/verification/services.py`
### backend/services: *.py (7)
- `backend/services/__init__.py`
- `backend/services/aws/__init__.py`
- `backend/services/aws/mediaconvert.py`
- `backend/services/email/__init__.py`
- `backend/services/email.py`
- `backend/services/openai_client/__init__.py`
- `backend/services/openai_client/client.py`
