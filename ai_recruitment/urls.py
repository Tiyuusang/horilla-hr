from django.urls import path

from ai_recruitment import views

urlpatterns = [
    path("", views.dashboard, name="ai-recruitment-dashboard"),
    path("profiles/", views.job_profile, name="ai-job-profile"),
    path("slots/new/", views.slot_create, name="ai-slot-create"),
    path(
        "candidates/<int:candidate_id>/analyze/",
        views.analyze_candidate_view,
        name="ai-analyze-candidate",
    ),
    path(
        "analyses/<int:analysis_id>/review/",
        views.review_analysis,
        name="ai-review-analysis",
    ),
    path(
        "candidates/<int:candidate_id>/booking-link/",
        views.create_booking_link_view,
        name="ai-create-booking-link",
    ),
    path("book/<str:token>/", views.public_booking, name="ai-public-booking"),
]
