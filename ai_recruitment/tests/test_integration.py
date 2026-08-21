import tempfile
import unittest
from datetime import timedelta

from django.conf import settings

if not settings.configured:
    raise unittest.SkipTest("Run Django integration tests through manage.py test.")

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.utils import timezone

from ai_recruitment.models import (
    AIJobProfile,
    BookingLink,
    InterviewSlot,
    ResumeAnalysis,
)
from ai_recruitment.services.booking import book_interview, get_booking_link
from ai_recruitment.services.workflow import analyze_candidate
from ai_recruitment.tests.test_resume_parser import make_docx
from base.models import Department, JobPosition
from employee.models import Employee
from recruitment.models import Candidate, Recruitment


class RecruitmentFixtureMixin:
    def make_recruitment_fixture(self, suffix=""):
        department = Department.objects.create(department=f"Sales{suffix}")
        position = JobPosition.objects.create(
            job_position=f"Export Sales{suffix}", department_id=department
        )
        recruitment = Recruitment.objects.create(
            title=f"Export Sales{suffix}",
            description="Develop B2B customers in Southeast Asia.",
            vacancy=2,
            job_position_id=position,
        )
        recruitment.open_positions.add(position)
        stage = recruitment.stage_set.get(stage_type="applied")
        candidate = Candidate.objects.create(
            name=f"Candidate{suffix}",
            email=f"candidate{suffix or 'one'}@example.com",
            mobile="13800138000",
            resume=f"recruitment/test/resume{suffix}.pdf",
            recruitment_id=recruitment,
            job_position_id=position,
            stage_id=stage,
        )
        return recruitment, stage, candidate


class BookingIntegrationTests(RecruitmentFixtureMixin, TestCase):
    def setUp(self):
        self.recruitment, _, self.candidate = self.make_recruitment_fixture()
        self.interviewer = Employee.objects.create(
            employee_first_name="Recruiter",
            email="recruiter@example.com",
            phone="13800138001",
        )
        self.slot = InterviewSlot.objects.create(
            recruitment=self.recruitment,
            interviewer=self.interviewer,
            starts_at=timezone.now() + timedelta(days=2),
            duration_minutes=45,
        )
        self.link, self.token = BookingLink.issue(self.candidate)

    def test_token_is_hashed_and_single_use(self):
        self.assertNotEqual(self.link.token_hash, self.token)
        schedule = book_interview(self.token, self.slot.pk)
        self.slot.refresh_from_db()
        self.link.refresh_from_db()
        self.assertEqual(self.slot.booked_candidate, self.candidate)
        self.assertEqual(self.slot.interview_schedule, schedule)
        self.assertTrue(schedule.employee_id.filter(pk=self.interviewer.pk).exists())
        self.assertIsNotNone(self.link.used_at)
        with self.assertRaises(ValidationError):
            book_interview(self.token, self.slot.pk)

    def test_expired_link_is_rejected(self):
        self.link.expires_at = timezone.now() - timedelta(seconds=1)
        self.link.save(update_fields=["expires_at"])
        with self.assertRaises(ValidationError):
            get_booking_link(self.token)

    def test_slot_for_another_job_is_rejected(self):
        other_recruitment, _, _ = self.make_recruitment_fixture("Two")
        other_slot = InterviewSlot.objects.create(
            recruitment=other_recruitment,
            interviewer=self.interviewer,
            starts_at=timezone.now() + timedelta(days=3),
            duration_minutes=30,
        )
        with self.assertRaises(ValidationError):
            book_interview(self.token, other_slot.pk)


class WorkflowIntegrationTests(RecruitmentFixtureMixin, TestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.settings_override = override_settings(
            MEDIA_ROOT=self.media_dir.name, AI_RECRUITMENT_API_KEY=""
        )
        self.settings_override.enable()
        self.recruitment, _, self.candidate = self.make_recruitment_fixture("AI")
        resume = make_docx(
            [
                "Name: Zhang San",
                "Email: zhang@example.com Phone: 13800138000",
                "3 years export sales and B2B customer development experience",
                "CET-6 business English and Southeast Asia market experience",
            ]
        )
        self.candidate.resume.save("resume.docx", ContentFile(resume), save=True)
        self.profile = AIJobProfile.objects.create(
            recruitment=self.recruitment,
            name="Export sales v1",
            jd_text="Need export sales, B2B customer development and business English.",
            criteria=[
                {
                    "key": "experience",
                    "label": "Export experience",
                    "weight": 60,
                    "required": True,
                    "keywords": ["export sales", "customer development"],
                    "min_years": 2,
                },
                {
                    "key": "english",
                    "label": "English",
                    "weight": 40,
                    "required": False,
                    "keywords": ["CET-6", "business English"],
                },
            ],
        )

    def tearDown(self):
        self.settings_override.disable()
        self.media_dir.cleanup()

    def test_analysis_redacts_before_persisting(self):
        analysis = analyze_candidate(self.candidate, self.profile)
        self.assertEqual(analysis.status, ResumeAnalysis.Status.COMPLETED)
        self.assertEqual(analysis.score, 100)
        self.assertEqual(analysis.provider, "rules")
        self.assertNotIn("zhang@example.com", analysis.redacted_text)
        self.assertNotIn("13800138000", analysis.redacted_text)
        self.assertNotIn("Zhang San", analysis.redacted_text)
        self.assertIn("[EMAIL REDACTED]", analysis.redacted_text)
        self.assertTrue(analysis.invitation_text)
