"""Separate live and development preview routes for the announcement board."""
from django.urls import path
from assistant_ai.chat import chat

from . import student_board as views
from .student_notifications import inbox
from . import student_recommendations as recommendations


app_name = "student_announcements"

urlpatterns = [
    path("notifications/", inbox, name="notifications"),
    path("preview/notifications/", inbox, {"demo": True}, name="notifications_demo"),
    path("chat/", chat, name="chat"),
    path("preview/chat/", chat, {"demo": True}, name="chat_demo"),
    path("", views.notice_list, name="list"),
    path("saved/", views.notice_list, {"saved": True}, name="saved"),
    path("recommendations/", recommendations.for_you, name="recommendations"),
    path("recommendations/summary/", recommendations.summary, name="recommendation_summary"),
    path("<int:pk>/", views.notice_detail, name="detail"),
    path("<int:pk>/save/", views.change_bookmark, {"save": True}, name="save"),
    path("<int:pk>/remove/", views.change_bookmark, {"save": False}, name="remove"),
    path("preview/", views.notice_list, {"preview": True}, name="preview"),
    path("preview/recommendations/", recommendations.for_you,
         {"preview": True}, name="preview_recommendations"),
    path("preview/saved/", views.notice_list, {"preview": True, "saved": True}, name="preview_saved"),
    path("preview/<int:pk>/", views.notice_detail, {"preview": True}, name="preview_detail"),
    path("preview/<int:pk>/save/", views.change_bookmark,
         {"preview": True, "save": True}, name="preview_save"),
    path("preview/<int:pk>/remove/", views.change_bookmark,
         {"preview": True, "save": False}, name="preview_remove"),
]
