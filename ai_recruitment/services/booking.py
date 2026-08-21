from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from ai_recruitment.models import BookingLink, InterviewSlot
from recruitment.models import InterviewSchedule


def get_booking_link(raw_token, for_update=False):
    # Public booking has no selected-company session. The unguessable token is
    # the lookup boundary, and the candidate's recruitment is checked again
    # before a slot can be booked.
    manager = BookingLink._base_manager.select_related("candidate__recruitment_id")
    if for_update:
        manager = manager.select_for_update()
    try:
        link = manager.get(token_hash=BookingLink.digest_token(raw_token))
    except BookingLink.DoesNotExist as exc:
        raise ValidationError("This booking link is invalid.") from exc
    if not link.is_valid:
        raise ValidationError("This booking link has expired or was already used.")
    return link


@transaction.atomic
def book_interview(raw_token, slot_id):
    link = get_booking_link(raw_token, for_update=True)
    try:
        slot = (
            InterviewSlot._base_manager.select_for_update()
            .select_related("interviewer", "recruitment")
            .get(pk=slot_id)
        )
    except InterviewSlot.DoesNotExist as exc:
        raise ValidationError("That interview time no longer exists.") from exc
    if slot.recruitment_id != link.candidate.recruitment_id_id:
        raise ValidationError("That interview time is not for this position.")
    if slot.is_booked or slot.starts_at <= timezone.now():
        raise ValidationError("That interview time is no longer available.")

    local_start = timezone.localtime(slot.starts_at)
    schedule = InterviewSchedule.objects.create(
        candidate_id=link.candidate,
        interview_date=local_start.date(),
        interview_time=local_start.time().replace(tzinfo=None),
        description="Candidate self-booked through AI Recruitment Copilot.",
    )
    schedule.employee_id.add(slot.interviewer)
    slot.booked_candidate = link.candidate
    slot.interview_schedule = schedule
    slot.save(update_fields=["booked_candidate", "interview_schedule"])
    link.used_at = timezone.now()
    link.save(update_fields=["used_at"])
    return schedule
