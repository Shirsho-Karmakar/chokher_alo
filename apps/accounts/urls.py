from django.urls import path

from . import views


app_name = "accounts"

urlpatterns = [
    path("phone/config/", views.phone_login_config, name="phone_login_config"),
    path("phone-email/start/", views.start_phone_email, name="phone_email_start"),
    path("phone-email/verify/", views.verify_phone_email, name="phone_email_verify"),
    path("phone-email/widget/", views.phone_email_widget, name="phone_email_widget"),
    path(
        "csrf/",
        views.csrf_cookie,
        name="csrf",
    ),
    path(
        "session/",
        views.session_status,
        name="session",
    ),
    path(
        "logout/",
        views.logout_view,
        name="logout",
    ),
    path(
        "phone/request/",
        views.request_retail_phone_otp,
        name="phone_otp_request",
    ),
    path(
        "phone/verify/",
        views.verify_retail_phone_otp,
        name="phone_otp_verify",
    ),
]
