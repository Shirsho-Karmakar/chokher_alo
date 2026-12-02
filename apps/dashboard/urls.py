from django.urls import path
from . import views

app_name = "dashboard"
urlpatterns = [
    path("", views.overview, name="overview"),
    path("prescriptions/", views.prescriptions, name="prescriptions"),
    path("prescriptions/<int:pk>/", views.prescription_review, name="prescription"),
    path("prescriptions/<int:pk>/file/", views.prescription_file, name="prescription_file"),
    path("prescriptions/<int:pk>/delete/", views.prescription_delete, name="prescription_delete"),
    path("orders/", views.orders, name="orders"),
    path("orders/<str:number>/", views.order_detail, name="order"),
    path("wholesale/", views.wholesale_accounts, name="wholesale"),
    path("wholesale/<int:pk>/verify/", views.wholesale_verify, name="wholesale_verify"),
    path("wholesale/<int:pk>/unverify/", views.wholesale_verify, {"unverify": True}, name="wholesale_unverify"),
    path("sections/<slug:section>/", views.section, name="section"),
    path("manage/<slug:resource>/", views.records, name="records"),
    path("manage/<slug:resource>/new/", views.record_edit, name="create"),
    path("manage/<slug:resource>/<int:pk>/", views.record_edit, name="edit"),
    path("activity/", views.activity, name="activity"),
]
