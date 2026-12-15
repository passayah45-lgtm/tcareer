from django.urls import path
from .staff_views import Change,Invitations,Management,Workspaces

urlpatterns=[
    path("workspaces/",Workspaces.as_view(),name="account-workspaces"),path("management/<str:section>/",Management.as_view()),
    path("appointments/<uuid:pk>/",Change.as_view()),path("invitations/",Invitations.as_view()),
    path("invitations/<uuid:pk>/<str:action>/",Invitations.as_view()),
]
