from django.urls import path

from suggestions import views

app_name = "suggestions"

urlpatterns = [
    path("suggest/", views.suggest, name="suggest"),
    path("review/", views.review, name="review"),
    path("review/<int:pk>/", views.decide, name="decide"),
]
