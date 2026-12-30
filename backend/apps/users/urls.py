from django.db import transaction
from django.urls import path
from . import learner_account, views
from .held_api import EnrollmentView

app_name = "users"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("token/refresh/", views.TokenRefreshWithUserView.as_view(), name="token-refresh"),
    path("logout/", views.logout, name="logout"),
    path("google/", views.google_auth, name="google-auth"),
    path("me/", views.me, name="me"),
    path("me/security-enrollment/", transaction.non_atomic_requests(EnrollmentView.as_view()),
         name="held-enrollment"),
    path("me/update/", views.update_profile, name="update-profile"),
    path("me/learner/", learner_account.MyProfile.as_view(), name="learner-profile"),
    path("me/photo/", learner_account.MyPhoto.as_view(), name="learner-photo"),
    path("me/email-change/", learner_account.ChangeEmail.as_view(), name="learner-email-change"),
    path("privacy/", views.privacy_settings, name="privacy-settings"),
    path("change-password/", views.change_password, name="change-password"),
    path("forgot-password/", views.forgot_password, name="forgot-password"),
    path("reset-password/", views.reset_password, name="reset-password"),
    path("verify-email/", views.verify_email, name="verify-email"),
    path("resend-verification/", views.resend_verification, name="resend-verification"),
    path("profile/<slug:username>/", views.public_profile, name="public-profile"),
]
