from django.contrib import admin

from ai_recruitment.models import (
    AIJobProfile,
    AIRequestLog,
    BookingLink,
    InterviewSlot,
    ResumeAnalysis,
)


@admin.register(AIJobProfile)
class AIJobProfileAdmin(admin.ModelAdmin):
    list_display = ("name", "recruitment", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "recruitment__title")


@admin.register(ResumeAnalysis)
class ResumeAnalysisAdmin(admin.ModelAdmin):
    list_display = ("candidate", "score", "recommendation", "status", "analyzed_at")
    list_filter = ("status", "recommendation", "human_decision")
    readonly_fields = ("document_sha256", "redacted_text")


admin.site.register(AIRequestLog)
admin.site.register(InterviewSlot)
admin.site.register(BookingLink)
