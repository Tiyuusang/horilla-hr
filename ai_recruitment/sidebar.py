from django.urls import reverse
from django.utils.translation import gettext_lazy as _

MENU = _("AI Recruitment")
IMG_SRC = "images/ui/recruitment.svg"
ACCESSIBILITY = "ai_recruitment.sidebar.menu_accessibility"

SUBMENUS = [
    {"menu": _("AI candidate review"), "redirect": reverse("ai-recruitment-dashboard")},
    {"menu": _("Scoring profiles"), "redirect": reverse("ai-job-profile")},
    {"menu": _("Interview slots"), "redirect": reverse("ai-slot-create")},
]


def menu_accessibility(request, _menu="", user_perms=(), *args, **kwargs):
    return request.user.has_perm("recruitment.view_candidate")
