from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    path("account/", views.settings, name="settings"),
    path("account/sign-in/<slug:provider>/", views.provider_unavailable, name="provider_unavailable"),
    path("account/delete/", views.delete_account, name="delete"),
    path("readers/<slug:handle>/", views.profile, name="profile"),
]
