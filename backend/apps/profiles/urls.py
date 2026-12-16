from django.urls import path

app_name = "profiles"

from .language import learner_language

urlpatterns = [path("me/languages/<str:code>/", learner_language, name="learner-language")]
