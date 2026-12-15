from django.urls import path
from rest_framework.permissions import IsAuthenticated

from . import academics, english_offers as offers, english_study as study
from .learning_languages import Languages, ManageLanguages, LanguagePlan
from .teacher_ratings import PublicReviews

urlpatterns = [
    path("languages/", Languages.as_view()),
    path("manage/", ManageLanguages.as_view()),
    path("<slug:code>/plan/", LanguagePlan.as_view()),
    path("<slug:code>/study/academic/desk/", academics.Desk.as_view()),
    path("<slug:code>/study/academic/desk/<uuid:pk>/", academics.Desk.as_view()),
    path("<slug:code>/study/academic/desk/<uuid:pk>/editions/<int:number>/", academics.Edition.as_view()),
    path("<slug:code>/study/academic/options/", academics.Options.as_view()),
    path("<slug:code>/study/academic/library/", academics.Library.as_view()),
    path("<slug:code>/study/academic/library/<uuid:pk>/", academics.Library.as_view()),
    path("<slug:code>/study/academic/library/<uuid:pk>/file/", academics.Attachment.as_view()),
    path("<slug:code>/study/practice/<uuid:resource>/start/", study.Practice.as_view(http_method_names=["get","post"])),
    path("<slug:code>/study/attempts/", study.Practice.as_view(http_method_names=["get"])),
    path("<slug:code>/study/attempts/<uuid:pk>/", study.Practice.as_view(http_method_names=["get","put"])),
    path("<slug:code>/options/", offers.Options.as_view()),
    path("<slug:code>/teachers/", offers.Teachers.as_view()),
    path("<slug:code>/teachers/<uuid:pk>/", offers.Teachers.as_view()),
    path("<slug:code>/teachers/<uuid:pk>/reviews/", PublicReviews.as_view()),
    path("<slug:code>/teaching-offer/", offers.OwnOffer.as_view(permission_classes=[IsAuthenticated])),
    path("<slug:code>/teaching-offer/publish/", offers.PublishOffer.as_view(permission_classes=[IsAuthenticated])),
    path("<slug:code>/reviews/offers/", offers.ReviewOffer.as_view(http_method_names=["get"], permission_classes=[IsAuthenticated])),
    path("<slug:code>/reviews/offers/<uuid:pk>/", offers.ReviewOffer.as_view(http_method_names=["post"], permission_classes=[IsAuthenticated])),
]
