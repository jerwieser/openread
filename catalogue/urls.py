from django.urls import path

from catalogue import views

app_name = "catalogue"

urlpatterns = [
    path("books/<slug:slug>/", views.book, name="book"),
    path("authors/<slug:slug>/", views.author, name="author"),
]
