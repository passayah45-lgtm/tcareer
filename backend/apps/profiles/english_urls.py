from django.urls import path, re_path
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from common.english import EnglishView

from apps.assessments.english_placement import Attempts, FormReview, SubmitAttempt
from .english_offers import Options, OwnOffer, PublishOffer, ReviewOffer, Teachers, DisplayPreference
from .calendar_api import OwnerCalendar, OwnerPreview
from .public_calendar import PublicAvailability
from .classroom import Admission, LeaseAction, media_gate
from .lesson_extensions import ExtensionAction
from .notebook import NotebookGrant, SavedMaterials, notebook_store
from .teaching_workspace import WorkspaceAction
from .classroom_chat import LessonChat, ArchivedChat
from .lesson_files import LessonUploads, CancelUpload, SharedFile
from .classroom_interactions import Interactions
from .classroom_activities import Activities, ArchivedActivities
from .homework import HomeworkList, HomeworkDetail
from .homework_files import HomeworkUploads, RemoveUpload, HomeworkDownload
from .lesson_reports import FeedbackViewed, LessonReport, FactualReport
from .learning_progress import LearningProgress, LearningDashboard
from .english_study import Catalogue, Practice
from .self_practice import SelfPractice
from . import academics
from . import professional
from .english_plan import Plan
from .advanced_study import Development, Recall, WordCollection
from .study_week import WeekDetail
from .teacher_ratings import ManageReviews,PublicReviews
from .attendance import Attendance
from .preparation import LessonPreparation
from .english_chat import ChatAvailability, ChatStart, ChatInbox, ChatThread, ChatRead
from .trial_booking import BookingRequest
from .lesson_management import Lessons, LessonAction, CancellationInvestigation

class UnknownEnglishRoute(EnglishView):
    permission_classes = [AllowAny]

    # Keep malformed English resource links out of Django's developer 404 page.
    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        raise NotFound()


urlpatterns = [
    path("study/professions/",professional.Catalogue.as_view()),
    path("study/professions/manage/",professional.Manage.as_view()),
    path("study/professions/manage/<uuid:pk>/",professional.Manage.as_view(http_method_names=["post"])),
    path("study/professions/<uuid:pk>/",professional.Catalogue.as_view()),
    path("study/academic/desk/",academics.Desk.as_view()),
    path("study/academic/desk/<uuid:pk>/",academics.Desk.as_view()),
    path("study/academic/desk/<uuid:pk>/editions/<int:number>/",academics.Edition.as_view()),
    path("study/academic/options/",academics.Options.as_view()),
    path("study/academic/taxonomy/",academics.Taxonomy.as_view()),
    path("study/academic/library/",academics.Library.as_view()),
    path("study/academic/library/<uuid:pk>/",academics.Library.as_view()),
    path("study/academic/library/<uuid:pk>/teaching-source/",academics.TeachingSource.as_view()),
    path("study/academic/library/<uuid:pk>/file/",academics.Attachment.as_view()),
    path("study/reviews/",ManageReviews.as_view(http_method_names=["get"])),
    path("study/reviews/moderation/",ManageReviews.as_view(http_method_names=["get"]),{"queue":True}),
    path("study/reviews/booking/<uuid:booking>/",ManageReviews.as_view(http_method_names=["put"])),
    path("study/reviews/<uuid:pk>/",ManageReviews.as_view(http_method_names=["post"])),
    path("teachers/<uuid:pk>/reviews/",PublicReviews.as_view()),
    path("study/courses/",Catalogue.as_view(),{"mode":"courses"}),
    path("study/practice/",Catalogue.as_view(),{"mode":"practice"}),
    path("study/practice/<uuid:resource>/start/",Practice.as_view(http_method_names=["get","post"])),
    path("study/attempts/",Practice.as_view(http_method_names=["get"])),
    path("study/attempts/<uuid:pk>/",Practice.as_view(http_method_names=["get","put"])),
    path("study/attempts/<uuid:pk>/audio/",academics.AttemptAudio.as_view()),
    path("study/plan/",Plan.as_view()),
    path("study/development/",Development.as_view(http_method_names=["get"])),
    re_path(r"^study/development/(?P<action>targets|replace|personal|import|begin-recall|follow)/$",Development.as_view(http_method_names=["post"])),
    path("study/development/words/<uuid:pk>/recall/",Recall.as_view()),
    path("study/development/words/",WordCollection.as_view()),
    re_path(r"^study/development/week/(?P<kind>days|activities|reviews)/$",WeekDetail.as_view()),
    path("display-currency/", DisplayPreference.as_view()),
    path("progress/", LearningProgress.as_view()),
    path("dashboard/", LearningDashboard.as_view()),
    path("messages/availability/", ChatAvailability.as_view()),
    path("teachers/<uuid:pk>/conversation/", ChatStart.as_view()),
    path("messages/", ChatInbox.as_view()),
    path("messages/<uuid:pk>/", ChatThread.as_view()),
    path("messages/<uuid:pk>/read/", ChatRead.as_view()),
    path("lessons/", Lessons.as_view()),
    path("classroom/media-gate/", media_gate),
    path("classroom/document-store/", notebook_store),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/document/", NotebookGrant.as_view()),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/pages/", WorkspaceAction.as_view()),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/extensions/", ExtensionAction.as_view()),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/extensions/<uuid:proposal_id>/decision/", ExtensionAction.as_view()),
    path("lessons/<uuid:pk>/classroom/", Admission.as_view()),
    path("lessons/<uuid:pk>/preparation/", LessonPreparation.as_view()),
    path("lessons/<uuid:pk>/materials/", SavedMaterials.as_view()),
    path("lessons/<uuid:pk>/materials/<uuid:room_id>/chat/", ArchivedChat.as_view()),
    path("lessons/<uuid:pk>/materials/<uuid:room_id>/activities/", ArchivedActivities.as_view()),
    path("lessons/<uuid:pk>/feedback/", LessonReport.as_view()),
    path("lessons/<uuid:pk>/feedback/<uuid:revision>/viewed/", FeedbackViewed.as_view()),
    path("lessons/<uuid:pk>/factual-report/", FactualReport.as_view()),
    path("lessons/<uuid:pk>/homework/", HomeworkList.as_view()),
    path("lessons/<uuid:pk>/homework/<uuid:aid>/", HomeworkDetail.as_view()),
    path("lessons/<uuid:pk>/homework/<uuid:aid>/uploads/", HomeworkUploads.as_view()),
    path("lessons/<uuid:pk>/homework/<uuid:aid>/uploads/<uuid:key>/", RemoveUpload.as_view()),
    path("lessons/<uuid:pk>/homework/<uuid:aid>/files/<uuid:file_id>/", HomeworkDownload.as_view()),
    path("lessons/<uuid:pk>/attendance/", Attendance.as_view()),
    path("lessons/<uuid:pk>/materials/<uuid:room_id>/files/<uuid:file_id>/", SharedFile.as_view()),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/uploads/", LessonUploads.as_view()),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/uploads/<uuid:client_id>/", CancelUpload.as_view()),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/chat/", LessonChat.as_view()),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/interactions/", Interactions.as_view()),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/activities/", Activities.as_view()),
    path("lessons/<uuid:pk>/classroom/<uuid:lease_id>/<slug:operation>/", LeaseAction.as_view()),
    path("lessons/<uuid:pk>/", Lessons.as_view()),
    path("lessons/<uuid:pk>/actions/", LessonAction.as_view()),
    path("reviews/teacher-cancellations/<uuid:teacher_id>/", CancellationInvestigation.as_view()),
    path("trial-bookings/requests/<uuid:key>/", BookingRequest.as_view()),
    path("teaching-calendar/", OwnerCalendar.as_view()),
    path("teaching-calendar/preview/", OwnerPreview.as_view()),
    path("options/", Options.as_view()),
    path("teachers/", Teachers.as_view()),
    path("teachers/<uuid:pk>/", Teachers.as_view()),
    path("teachers/<uuid:pk>/availability/", PublicAvailability.as_view()),
    path("teaching-offer/", OwnOffer.as_view()),
    path("teaching-offer/publish/", PublishOffer.as_view()),
    path("reviews/offers/", ReviewOffer.as_view(http_method_names=["get", "options"])),
    path("reviews/offers/<uuid:pk>/", ReviewOffer.as_view(http_method_names=["post", "options"])),
    path("reviews/forms/", FormReview.as_view(http_method_names=["get", "post", "options"])),
    path("reviews/forms/<uuid:pk>/", FormReview.as_view()),
    path("self-practice/", SelfPractice.as_view()),
    path("placement/attempts/", Attempts.as_view()),
    path("placement/attempts/<uuid:pk>/", Attempts.as_view(http_method_names=["get", "options"])),
    path("placement/attempts/<uuid:pk>/submit/", SubmitAttempt.as_view()),
    re_path(r"^.*$", UnknownEnglishRoute.as_view()),
]
