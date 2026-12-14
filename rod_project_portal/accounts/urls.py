from django.urls import path
from django.views.generic import RedirectView
from .views import (
    AppLogoutView,
    ServicesView,
    create_ticket,
    NotificationsView,
    AppLoginView,
    profile_update,
)

app_name = "accounts"
urlpatterns = [
    path("login/", AppLoginView.as_view(), name="login"),
    path("logout/", AppLogoutView.as_view(), name="logout"),
    # Главной страницы нет: корень портала ведёт сразу на звонки
    path("", RedirectView.as_view(pattern_name="calls:contacts", permanent=False), name="main"),
    path("profile/update/", profile_update, name="profile_update"),
    path("services/", ServicesView.as_view(), name="services"),
    path("create-ticket/", create_ticket, name="create_ticket"),
    path("notifications/", NotificationsView.as_view(), name="notifications"),
]