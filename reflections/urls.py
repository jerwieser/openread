from django.urls import path

from reflections import views

app_name = "reflections"

urlpatterns = [
    path("new/", views.edit, name="create"),
    path("search/", views.search, name="search"),
    path("<slug:slug>/", views.detail, name="detail"),
    path("<slug:slug>/edit/", views.edit, name="edit"),
    path("<slug:slug>/delete/", views.delete, name="delete"),
]
