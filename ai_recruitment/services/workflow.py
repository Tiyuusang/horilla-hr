import hashlib
import json
import time

from django.conf import settings
from django.utils import timezone

from ai_recruitment.models import AIRequestLog, ResumeAnalysis
from ai_recruitment.services.deepseek import AIProviderError, DeepSeekClient
from ai_recruitment.services.redaction import redact_text
from ai_recruitment.services.resume_parser import parse_resume
from ai_recruitment.services.scoring import score_resume


def _prompt(profile, redacted_resume, rule_result):
    return json.dumps(
        {
            "task": "Explain an auditable resume-to-job match and draft interview support.",
            "rules": [
                "Use only evidence in the redacted resume.",
                "Do not change the deterministic score or recommendation.",
                "Do not infer protected or sensitive traits.",
                "Invitation must require an HR click/copy; do not claim it was sent.",
            ],
            "output_schema": {
                "summary": "string",
                "strengths": ["string"],
                "risks": ["string"],
                "interview_questions": ["string"],
                "invitation_text": "string",
            },
            "job_description": profile.jd_text[:20_000],
            "deterministic_result": rule_result.to_dict(),
            "redacted_resume": redacted_resume[:100_000],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _default_invitation(profile):
    role = profile.recruitment.title or "该岗位"
    return (
        f"您好，我们已查看您的经历，认为与“{role}”有进一步沟通的价值。"
        "如您愿意，请通过下方时间选择链接预约合适的面试时间。"
    )


def _string_list(value, limit):
    if not isinstance(value, list):
        return []
    return [str(item)[:500] for item in value if isinstance(item, (str, int, float))][
        :limit
    ]


def analyze_candidate(candidate, profile):
    if candidate.recruitment_id_id != profile.recruitment_id:
        raise ValueError("The candidate and scoring profile belong to different jobs.")
    if not candidate.resume:
        raise ValueError("The candidate has no resume file.")

    with candidate.resume.open("rb") as stream:
        parsed = parse_resume(stream, candidate.resume.name)
    redacted = redact_text(parsed.text)
    rule_result = score_resume(redacted.text, profile.criteria)
    rationale = rule_result.to_dict()

    analysis, _ = ResumeAnalysis.objects.update_or_create(
        candidate=candidate,
        job_profile=profile,
        document_sha256=parsed.sha256,
        defaults={
            "status": ResumeAnalysis.Status.PROCESSING,
            "redacted_text": redacted.text,
            "redaction_summary": redacted.counts,
            "score": rule_result.score,
            "recommendation": rule_result.recommendation,
            "rationale": rationale,
            "interview_questions": rule_result.interview_questions,
            "provider": "rules",
            "model_name": "",
            "error_message": "",
        },
    )

    prompt = _prompt(profile, redacted.text, rule_result)
    request_hash = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    api_key = settings.AI_RECRUITMENT_API_KEY
    if api_key:
        started = time.monotonic()
        try:
            client = DeepSeekClient(
                api_key=api_key,
                base_url=settings.AI_RECRUITMENT_API_BASE,
                model=settings.AI_RECRUITMENT_MODEL,
                timeout=settings.AI_RECRUITMENT_TIMEOUT_SECONDS,
            )
            ai_response = client.analyze(prompt)
            data = ai_response.data
            rationale["ai_summary"] = str(data.get("summary", ""))[:2_000]
            rationale["strengths"] = _string_list(data.get("strengths"), 8)
            rationale["risks"] = _string_list(data.get("risks"), 8)
            questions = _string_list(data.get("interview_questions"), 8)
            if questions:
                analysis.interview_questions = questions
            analysis.invitation_text = str(data.get("invitation_text", ""))[:3_000]
            analysis.provider = settings.AI_RECRUITMENT_PROVIDER
            analysis.model_name = settings.AI_RECRUITMENT_MODEL
            AIRequestLog.objects.create(
                analysis=analysis,
                operation="resume_explanation",
                provider=settings.AI_RECRUITMENT_PROVIDER,
                model_name=settings.AI_RECRUITMENT_MODEL,
                request_sha256=request_hash,
                status_code=ai_response.status_code,
                duration_ms=ai_response.duration_ms,
                succeeded=True,
            )
        except AIProviderError as exc:
            analysis.error_message = str(exc)
            AIRequestLog.objects.create(
                analysis=analysis,
                operation="resume_explanation",
                provider=settings.AI_RECRUITMENT_PROVIDER,
                model_name=settings.AI_RECRUITMENT_MODEL,
                request_sha256=request_hash,
                duration_ms=round((time.monotonic() - started) * 1000),
                succeeded=False,
                error_type=type(exc).__name__,
            )
    if not analysis.invitation_text:
        analysis.invitation_text = _default_invitation(profile)
    analysis.rationale = rationale
    analysis.status = ResumeAnalysis.Status.COMPLETED
    analysis.analyzed_at = timezone.now()
    analysis.save()
    return analysis
