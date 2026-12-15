from django.urls import path
from . import views
from . import language_views as language

app_name = "certificates"

urlpatterns = [
    path("language/", language.Catalogue.as_view()),
    path("language/desk/", language.Desk.as_view()),
    path("language/decision/<uuid:pk>/", language.Decision.as_view()),
    path("language/start/<uuid:pk>/", language.Start.as_view()),
    path("language/submit/<uuid:pk>/", language.Submit.as_view()),
    path("language/outcome/<uuid:pk>/", language.Outcome.as_view()),
    path("language/pdf/<uuid:pk>/", language.Download.as_view()),
    path("", views.my_certificates, name="my-certificates"),
    path("verify/<str:cert_number>/", views.verify_certificate, name="verify"),
]
