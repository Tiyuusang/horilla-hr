import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods, require_POST

from ai_recruitment.forms import (
    DEFAULT_CRITERIA,
    AIJobProfileForm,
    AnalysisReviewForm,
    InterviewSlotForm,
)
from ai_recruitment.models import (
    AIJobProfile,
    BookingLink,
    InterviewSlot,
    ResumeAnalysis,
)
from ai_recruitment.services.booking import book_interview, get_booking_link
from ai_recruitment.services.workflow import analyze_candidate
from recruitment.models import Candidate


@login_required
@permission_required("recruitment.view_candidate", raise_exception=True)
def dashboard(request):
    analyses = ResumeAnalysis.objects.select_related(
        "candidate", "job_profile", "candidate__recruitment_id"
    )[:100]
    candidates = Candidate.objects.select_related("recruitment_id", "stage_id").filter(
        canceled=False
    )[:100]
    profile_recruitment_ids = set(
        AIJobProfile.objects.filter(is_active=True).values_list(
            "recruitment_id", flat=True
        )
    )
    return render(
        request,
        "ai_recruitment/dashboard.html",
        {
            "analyses": analyses,
            "candidates": candidates,
            "profile_recruitment_ids": profile_recruitment_ids,
        },
    )


@login_required
@permission_required("recruitment.change_recruitment", raise_exception=True)
@require_http_methods(["GET", "POST"])
def job_profile(request):
    profile = None
    profile_id = request.GET.get("profile")
    if profile_id:
        profile = get_object_or_404(AIJobProfile, pk=profile_id)
    initial = {"criteria": DEFAULT_CRITERIA}
    form = AIJobProfileForm(request.POST or None, instance=profile, initial=initial)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(request, f"评分方案“{saved.name}”已保存。")
        return redirect("ai-job-profile")
    profiles = AIJobProfile.objects.select_related("recruitment")[:100]
    return render(
        request,
        "ai_recruitment/job_profile_form.html",
        {
            "form": form,
            "profiles": profiles,
            "criteria_example": json.dumps(
                DEFAULT_CRITERIA, ensure_ascii=False, indent=2
            ),
        },
    )


@login_required
@permission_required("recruitment.change_candidate", raise_exception=True)
@require_POST
def analyze_candidate_view(request, candidate_id):
    candidate = get_object_or_404(Candidate, pk=candidate_id)
    profile = (
        AIJobProfile.objects.filter(
            recruitment=candidate.recruitment_id, is_active=True
        )
        .order_by("-created_at")
        .first()
    )
    if not profile:
        messages.error(request, "请先为该岗位创建启用的 AI 评分方案。")
        return redirect("ai-recruitment-dashboard")
    try:
        analysis = analyze_candidate(candidate, profile)
    except (ValueError, OSError) as exc:
        messages.error(request, f"简历分析失败：{exc}")
    else:
        messages.success(request, f"{candidate} 分析完成：{analysis.score} 分。")
    return redirect("ai-recruitment-dashboard")


@login_required
@permission_required("recruitment.change_candidate", raise_exception=True)
@require_http_methods(["GET", "POST"])
def review_analysis(request, analysis_id):
    analysis = get_object_or_404(ResumeAnalysis, pk=analysis_id)
    form = AnalysisReviewForm(request.POST or None, instance=analysis)
    if request.method == "POST" and form.is_valid():
        reviewed = form.save(commit=False)
        reviewed.reviewed_by = request.user
        reviewed.reviewed_at = timezone.now()
        reviewed.save()
        messages.success(request, "人工复核结论已保存；AI 不会代替最终招聘决定。")
        return redirect("ai-recruitment-dashboard")
    return render(
        request,
        "ai_recruitment/review_form.html",
        {"analysis": analysis, "form": form},
    )


@login_required
@permission_required("recruitment.add_interviewschedule", raise_exception=True)
@require_http_methods(["GET", "POST"])
def slot_create(request):
    form = InterviewSlotForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "可预约面试时间已添加。")
        return redirect("ai-slot-create")
    slots = InterviewSlot.objects.select_related(
        "recruitment", "interviewer", "booked_candidate"
    ).filter(starts_at__gt=timezone.now())[:100]
    return render(
        request,
        "ai_recruitment/slot_form.html",
        {"form": form, "slots": slots},
    )


@login_required
@permission_required("recruitment.change_candidate", raise_exception=True)
@require_POST
@never_cache
def create_booking_link_view(request, candidate_id):
    candidate = get_object_or_404(Candidate, pk=candidate_id)
    if not InterviewSlot.objects.filter(
        recruitment=candidate.recruitment_id,
        starts_at__gt=timezone.now(),
        booked_candidate__isnull=True,
    ).exists():
        messages.error(request, "请先为该岗位添加至少一个可预约时间。")
        return redirect("ai-recruitment-dashboard")
    analysis = candidate.ai_analyses.filter(status="completed").first()
    invitation = analysis.invitation_text if analysis else ""
    link, token = BookingLink.issue(candidate, invitation_text=invitation)
    booking_url = request.build_absolute_uri(
        reverse("ai-public-booking", kwargs={"token": token})
    )
    response = render(
        request,
        "ai_recruitment/link_created.html",
        {
            "candidate": candidate,
            "link": link,
            "booking_url": booking_url,
            "invitation": invitation,
        },
    )
    response["Referrer-Policy"] = "no-referrer"
    return response


@csrf_protect
@require_http_methods(["GET", "POST"])
@never_cache
def public_booking(request, token):
    try:
        link = get_booking_link(token)
    except ValidationError as exc:
        raise Http404(str(exc)) from exc
    available_slots = InterviewSlot._base_manager.select_related("interviewer").filter(
        recruitment=link.candidate.recruitment_id,
        starts_at__gt=timezone.now(),
        booked_candidate__isnull=True,
    )
    if request.method == "POST":
        try:
            schedule = book_interview(token, request.POST.get("slot_id"))
        except (ValidationError, ValueError, TypeError) as exc:
            response = render(
                request,
                "ai_recruitment/public_booking.html",
                {"link": link, "slots": available_slots, "error": str(exc)},
                status=409,
            )
            response["Referrer-Policy"] = "no-referrer"
            return response
        response = render(
            request,
            "ai_recruitment/booking_success.html",
            {"schedule": schedule, "candidate": link.candidate},
        )
        response["Referrer-Policy"] = "no-referrer"
        return response
    response = render(
        request,
        "ai_recruitment/public_booking.html",
        {"link": link, "slots": available_slots},
    )
    response["Referrer-Policy"] = "no-referrer"
    return response
