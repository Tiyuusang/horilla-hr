import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from base.horilla_company_manager import HorillaCompanyManager
from employee.models import Employee
from horilla.models import HorillaModel
from horilla_auth.models import HorillaUser
from recruitment.models import Candidate, InterviewSchedule, Recruitment


class AIJobProfile(HorillaModel):
    """Versioned, explainable scoring rules for one recruitment."""

    recruitment = models.ForeignKey(
        Recruitment,
        on_delete=models.CASCADE,
        related_name="ai_job_profiles",
        verbose_name=_("Recruitment"),
    )
    name = models.CharField(max_length=120, verbose_name=_("Profile name"))
    jd_text = models.TextField(verbose_name=_("Job description"))
    criteria = models.JSONField(default=list, verbose_name=_("Scoring criteria"))
    prompt_version = models.CharField(max_length=30, default="v1")
    model_name = models.CharField(max_length=80, blank=True)

    objects = HorillaCompanyManager("recruitment__company_id")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["recruitment", "name"], name="uniq_ai_profile_name_per_job"
            )
        ]
        permissions = [("run_ai_analysis", "Can run AI resume analysis")]

    def __str__(self):
        return f"{self.recruitment}: {self.name}"

    def clean(self):
        from ai_recruitment.services.scoring import validate_criteria

        super().clean()
        validate_criteria(self.criteria)


class ResumeAnalysis(HorillaModel):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        PROCESSING = "processing", _("Processing")
        COMPLETED = "completed", _("Completed")
        FAILED = "failed", _("Failed")

    class Recommendation(models.TextChoices):
        STRONG = "strong", _("Strong recommendation")
        REVIEW = "review", _("Human review")
        NO = "no", _("Not recommended")

    class HumanDecision(models.TextChoices):
        UNREVIEWED = "unreviewed", _("Unreviewed")
        INTERVIEW = "interview", _("Invite to interview")
        TALENT_POOL = "talent_pool", _("Talent pool")
        REJECT = "reject", _("Reject")

    candidate = models.ForeignKey(
        Candidate, on_delete=models.CASCADE, related_name="ai_analyses"
    )
    job_profile = models.ForeignKey(
        AIJobProfile, on_delete=models.PROTECT, related_name="analyses"
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    document_sha256 = models.CharField(max_length=64)
    redacted_text = models.TextField(
        help_text=_("Direct identifiers removed before AI processing.")
    )
    redaction_summary = models.JSONField(default=dict)
    extracted_data = models.JSONField(default=dict)
    score = models.PositiveSmallIntegerField(default=0)
    recommendation = models.CharField(
        max_length=20, choices=Recommendation.choices, default=Recommendation.REVIEW
    )
    rationale = models.JSONField(default=dict)
    interview_questions = models.JSONField(default=list)
    invitation_text = models.TextField(blank=True)
    provider = models.CharField(max_length=40, default="rules")
    model_name = models.CharField(max_length=80, blank=True)
    error_message = models.TextField(blank=True)
    analyzed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        HorillaUser,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_resume_analyses",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    human_decision = models.CharField(
        max_length=20,
        choices=HumanDecision.choices,
        default=HumanDecision.UNREVIEWED,
    )
    review_note = models.TextField(blank=True)

    objects = HorillaCompanyManager("candidate__recruitment_id__company_id")

    class Meta:
        ordering = ["-analyzed_at", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["candidate", "job_profile", "document_sha256"],
                name="uniq_ai_analysis_per_resume_version",
            ),
            models.CheckConstraint(
                condition=models.Q(score__gte=0, score__lte=100),
                name="ai_analysis_score_0_100",
            ),
        ]

    def __str__(self):
        return f"{self.candidate} — {self.score}"


class AIRequestLog(HorillaModel):
    """Metadata-only audit log; prompts and resume text are intentionally omitted."""

    analysis = models.ForeignKey(
        ResumeAnalysis,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="request_logs",
    )
    operation = models.CharField(max_length=40)
    provider = models.CharField(max_length=40)
    model_name = models.CharField(max_length=80, blank=True)
    request_sha256 = models.CharField(max_length=64)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    succeeded = models.BooleanField(default=False)
    error_type = models.CharField(max_length=120, blank=True)

    objects = HorillaCompanyManager("analysis__candidate__recruitment_id__company_id")

    class Meta:
        ordering = ["-created_at"]


class InterviewSlot(HorillaModel):
    recruitment = models.ForeignKey(
        Recruitment, on_delete=models.CASCADE, related_name="ai_interview_slots"
    )
    interviewer = models.ForeignKey(
        Employee, on_delete=models.PROTECT, related_name="ai_interview_slots"
    )
    starts_at = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField(default=30)
    booked_candidate = models.ForeignKey(
        Candidate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_booked_slots",
    )
    interview_schedule = models.OneToOneField(
        InterviewSchedule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="ai_booking_slot",
    )

    objects = HorillaCompanyManager("recruitment__company_id")

    class Meta:
        ordering = ["starts_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["interviewer", "starts_at"],
                name="uniq_ai_interviewer_start",
            ),
            models.CheckConstraint(
                condition=models.Q(duration_minutes__gte=15, duration_minutes__lte=240),
                name="ai_slot_duration_15_240",
            ),
        ]

    @property
    def is_booked(self):
        return self.booked_candidate_id is not None

    def clean(self):
        super().clean()
        if self.duration_minutes < 15 or self.duration_minutes > 240:
            raise ValidationError({"duration_minutes": _("Use 15 to 240 minutes.")})
        if self.starts_at and self.starts_at <= timezone.now():
            raise ValidationError(
                {"starts_at": _("Interview slots must be future dates.")}
            )


class BookingLink(HorillaModel):
    """Single-use public link. Only a keyed token digest is stored."""

    candidate = models.ForeignKey(
        Candidate, on_delete=models.CASCADE, related_name="ai_booking_links"
    )
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    invitation_text = models.TextField(blank=True)

    objects = HorillaCompanyManager("candidate__recruitment_id__company_id")

    class Meta:
        ordering = ["-created_at"]

    @staticmethod
    def digest_token(raw_token):
        return hmac.new(
            settings.SECRET_KEY.encode("utf-8"),
            raw_token.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    @classmethod
    def issue(cls, candidate, invitation_text="", lifetime=timedelta(days=7)):
        raw_token = secrets.token_urlsafe(32)
        link = cls.objects.create(
            candidate=candidate,
            token_hash=cls.digest_token(raw_token),
            expires_at=timezone.now() + lifetime,
            invitation_text=invitation_text,
        )
        return link, raw_token

    @property
    def is_valid(self):
        return (
            self.is_active and self.used_at is None and self.expires_at > timezone.now()
        )
