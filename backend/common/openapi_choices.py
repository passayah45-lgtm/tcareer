"""Stable schema vocabulary. Load project choices only during schema generation."""
from functools import partial


def _model_choices(label, field):
    from django.apps import apps
    return apps.get_model(label)._meta.get_field(field).flatchoices


def _input_choices(path, field):
    from django.utils.module_loading import import_string
    source = import_string(path)().fields[field]
    return list(getattr(source, "child", source).choices.items())


ENUM_NAMES = {
    "EnglishResourceLevelEnum": partial(_model_choices, "profiles.EnglishResource", "level"),
    "VerificationSubjectEnum": partial(_model_choices, "verification.VerificationAction", "target_type"),
    "DelegatedStaffRoleEnum": partial(_input_choices, "apps.users.staff_views.Invite", "delegation"),
    "LearningSkillEnum": partial(_input_choices, "apps.profiles.english_plan.PlanWrite", "priorities"),
    "PlacementSkillEnum": partial(_input_choices, "apps.assessments.english_placement.Item", "skill"),
    "KnowledgeCollectionTypeEnum": "apps.ai_platform.models.KnowledgeCollectionType",
    "AIAuditExportExportTypeEnum": partial(_model_choices, "ai_platform.AIAuditExport", "export_type"),
    "AIAuditExportFileFormatEnum": partial(_model_choices, "ai_platform.AIAuditExport", "file_format"),
    "AIAuditExportStatusEnum": partial(_model_choices, "ai_platform.AIAuditExport", "status"),
    "AIAuditExportCreateRequestExportTypeEnum": partial(_input_choices, "apps.ai_platform.serializers.AIAuditExportCreateSerializer", "export_type"),
    "AIAuditExportCreateRequestFileFormatEnum": partial(_input_choices, "apps.ai_platform.serializers.AIAuditExportCreateSerializer", "file_format"),
    "AICareerGoalStatusEnum": partial(_model_choices, "ai_platform.AICareerGoal", "status"),
    "AICareerSkillGapRequestComparisonTypeEnum": partial(_input_choices, "apps.ai_platform.serializers.AICareerSkillGapRequestSerializer", "comparison_type"),
    "AIChangeHistoryChangeTypeEnum": partial(_model_choices, "ai_platform.AIChangeHistory", "change_type"),
    "AIChangeHistoryApprovalStateEnum": partial(_model_choices, "ai_platform.AIChangeHistory", "approval_state"),
    "AIComparisonCreateRequestComparisonTypeEnum": partial(_input_choices, "apps.ai_platform.serializers.AIComparisonCreateSerializer", "comparison_type"),
    "AIComparisonReportComparisonTypeEnum": partial(_model_choices, "ai_platform.AIComparisonReport", "comparison_type"),
    "AIEvaluationDatasetStatusEnum": partial(_model_choices, "ai_platform.AIEvaluationDataset", "status"),
    "AIEvaluationReviewStatusEnum": partial(_model_choices, "ai_platform.AIEvaluationReview", "status"),
    "AIEvaluationReviewActionRequestStatusEnum": partial(_input_choices, "apps.ai_platform.serializers.AIEvaluationReviewActionSerializer", "status"),
    "AIEvaluationRunStatusEnum": partial(_model_choices, "ai_platform.AIEvaluationRun", "status"),
    "AIFeedbackRatingEnum": partial(_model_choices, "ai_platform.AIFeedback", "rating"),
    "AIFeedbackCreateRequestRatingEnum": partial(_input_choices, "apps.ai_platform.serializers.AIFeedbackCreateSerializer", "rating"),
    "AIGeneratedQuizDifficultyEnum": partial(_model_choices, "ai_platform.AIGeneratedQuiz", "difficulty"),
    "AIInterviewTemplateDifficultyEnum": partial(_model_choices, "ai_platform.AIInterviewTemplate", "difficulty"),
    "AIInterviewSessionStatusEnum": partial(_model_choices, "ai_platform.AIInterviewSession", "status"),
    "AIModerationResultStageEnum": partial(_model_choices, "ai_platform.AIModerationResult", "stage"),
    "AIRecruiterReportReportTypeEnum": partial(_model_choices, "ai_platform.AIRecruiterReport", "report_type"),
    "AIRedTeamResultRiskSeverityEnum": partial(_model_choices, "ai_platform.AIRedTeamResult", "risk_severity"),
    "AIReleaseGateActionRequestActionEnum": partial(_input_choices, "apps.ai_platform.serializers.AIReleaseGateActionSerializer", "action"),
    "AIReleaseGateCreateRequestChangeTypeEnum": partial(_input_choices, "apps.ai_platform.serializers.AIReleaseGateCreateSerializer", "change_type"),
    "AIRequestStatusEnum": partial(_model_choices, "ai_platform.AIRequest", "status"),
    "LessonChangeActionEnum": partial(_input_choices, "apps.profiles.lesson_management.Action", "action"),
    "JobApplicationStageEnum": partial(_model_choices, "jobs.JobApplication", "stage"),
    "BulkImportJobStatusEnum": partial(_model_choices, "organizations.BulkImportJob", "status"),
    "CareerTrackDifficultyEnum": partial(_model_choices, "tracks.CareerTrack", "difficulty"),
    "CohortStatusEnum": partial(_model_choices, "organizations.Cohort", "status"),
    "CohortMemberRoleEnum": partial(_model_choices, "organizations.CohortMember", "role"),
    "CourseStatusEnum": partial(_model_choices, "courses.Course", "status"),
    "ResourceLibraryItemReviewStatusEnum": partial(_model_choices, "courses.ResourceLibraryItem", "review_status"),
    "CourseProjectReviewDecisionDecisionEnum": partial(_model_choices, "courses.CourseProjectReviewDecision", "decision"),
    "DataExportJobStatusEnum": partial(_model_choices, "organizations.DataExportJob", "status"),
    "DataExportRequestExportTypeEnum": partial(_input_choices, "apps.organizations.serializers.DataExportSerializer", "export_type"),
    "ProgrammeDecisionActionEnum": partial(_input_choices, "apps.certificates.language_views.DecisionInput", "action"),
    "ExtensionResponseDecisionEnum": partial(_input_choices, "apps.profiles.lesson_extensions.Decision", "decision"),
    "OrganizationTeamStatusEnum": partial(_model_choices, "organizations.OrganizationTeam", "status"),
    "EnrollmentStatusEnum": partial(_model_choices, "courses.Enrollment", "status"),
    "EnterpriseReportJobReportTypeEnum": partial(_model_choices, "organizations.EnterpriseReportJob", "report_type"),
    "EnterpriseReportJobStatusEnum": partial(_model_choices, "organizations.EnterpriseReportJob", "status"),
    "OrganizationInvitationRoleEnum": partial(_model_choices, "organizations.OrganizationInvitation", "role"),
    "InterviewStatusEnum": partial(_model_choices, "jobs.Interview", "status"),
    "JobListingExperienceLevelEnum": partial(_model_choices, "jobs.JobListing", "experience_level"),
    "KnowledgeDocumentVisibilityEnum": partial(_model_choices, "ai_platform.KnowledgeDocument", "visibility"),
    "CredentialDecisionActionEnum": partial(_input_choices, "apps.certificates.language_views.Mark", "action"),
    "OrganizationStatusEnum": partial(_model_choices, "organizations.Organization", "status"),
    "OrganizationLifecycleRequestActionEnum": partial(_input_choices, "apps.organizations.serializers.OrganizationLifecycleSerializer", "action"),
    "OrganizationMembershipStatusEnum": partial(_model_choices, "organizations.OrganizationMembership", "status"),
    "AICareerGoalUpdateRequestStatusEnum": partial(_input_choices, "apps.ai_platform.serializers.AICareerGoalUpdateSerializer", "status"),
    "PortfolioProjectMediaVisibilityEnum": partial(_model_choices, "careers.PortfolioProjectMedia", "visibility"),
    "PortfolioExperienceLevelEnum": partial(_model_choices, "careers.Portfolio", "experience_level"),
    "QuizQuestionReviewStatusEnum": partial(_model_choices, "assessments.QuizQuestion", "review_status"),
    "PortfolioAIReviewReviewTypeEnum": partial(_model_choices, "careers.PortfolioAIReview", "review_type"),
    "RegisterRequestRoleEnum": partial(_input_choices, "apps.users.serializers.RegisterSerializer", "role"),
    "ResourceLibraryItemVisibilityEnum": partial(_model_choices, "courses.ResourceLibraryItem", "visibility"),
    "ResourceUploadRequestVisibilityEnum": partial(_input_choices, "apps.courses.serializers.ResourceUploadRequestSerializer", "visibility"),
    "ResumeAIReviewReviewTypeEnum": partial(_model_choices, "careers.ResumeAIReview", "review_type"),
    "StructuredQuestionReviewActionRequestDecisionEnum": partial(_input_choices, "apps.assessments.serializers.StructuredQuestionReviewActionSerializer", "decision"),
    "UserRoleEnum": partial(_model_choices, "users.User", "role"),
}
