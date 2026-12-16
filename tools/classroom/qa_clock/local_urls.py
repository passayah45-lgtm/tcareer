"""Routes installed only by the disposable loopback QA settings."""
from django.urls import path
from config.urls import urlpatterns as platform
from .simulation import Simulations
urlpatterns = [path("api/v1/english/local-commerce/", Simulations.as_view()), *platform]

