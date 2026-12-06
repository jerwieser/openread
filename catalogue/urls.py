from django.urls import path

from catalogue import views

app_name = "catalogue"

urlpatterns = [
    path("open-library/", views.open_library, name="open_library"),
    path("open-library/add/", views.open_library_add, name="open_library_add"),
    path("books/<slug:slug>/", views.book, name="book"),
    path("books/<slug:slug>/quick/", views.quick, name="quick"),
    path("authors/<slug:slug>/", views.author, name="author"),
]
