from django.apps import AppConfig
from django.conf import settings


class AIRecruitmentConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "ai_recruitment"
    verbose_name = "AI Recruitment"

    def ready(self):
        """Register URLs using Horilla's extension-app convention."""
        from django.urls import include, path

        from horilla.urls import urlpatterns

        if "ai_recruitment" not in settings.APPS:
            settings.APPS.append("ai_recruitment")
        route = path("ai-recruitment/", include("ai_recruitment.urls"))
        if not any(str(item.pattern) == "ai-recruitment/" for item in urlpatterns):
            urlpatterns.append(route)
        super().ready()
