import re
from dataclasses import asdict, dataclass

from django.core.exceptions import ValidationError


@dataclass(frozen=True)
class CriterionResult:
    key: str
    label: str
    weight: int
    awarded: int
    required: bool
    passed: bool
    matched_keywords: list
    missing_keywords: list
    evidence: list


@dataclass(frozen=True)
class ScoreResult:
    score: int
    recommendation: str
    missing_required: list
    criteria: list
    strengths: list
    risks: list
    interview_questions: list

    def to_dict(self):
        result = asdict(self)
        result["criteria"] = [asdict(item) for item in self.criteria]
        return result


def validate_criteria(criteria):
    if not isinstance(criteria, list) or not criteria:
        raise ValidationError("Scoring criteria must be a non-empty list.")
    seen = set()
    total = 0
    for index, item in enumerate(criteria, start=1):
        if not isinstance(item, dict):
            raise ValidationError(f"Criterion {index} must be an object.")
        key = str(item.get("key", "")).strip()
        label = str(item.get("label", "")).strip()
        if not key or not label or key in seen:
            raise ValidationError(f"Criterion {index} needs a unique key and label.")
        seen.add(key)
        weight = item.get("weight")
        if (
            not isinstance(weight, int)
            or isinstance(weight, bool)
            or weight < 1
            or weight > 100
        ):
            raise ValidationError(f"Criterion {index} has an invalid weight.")
        total += weight
        keywords = item.get("keywords", [])
        if not isinstance(keywords, list) or not all(
            isinstance(keyword, str) and keyword.strip() for keyword in keywords
        ):
            raise ValidationError(f"Criterion {index} has invalid keywords.")
        min_years = item.get("min_years")
        if min_years is not None and (
            not isinstance(min_years, (int, float)) or min_years < 0 or min_years > 60
        ):
            raise ValidationError(f"Criterion {index} has invalid min_years.")
        if not keywords and min_years is None:
            raise ValidationError(f"Criterion {index} needs keywords or min_years.")
    if total != 100:
        raise ValidationError(f"Criterion weights must total 100, not {total}.")
    return criteria


def _evidence_lines(text, keywords, limit=3):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    output = []
    for line in lines:
        lower = line.casefold()
        if any(keyword.casefold() in lower for keyword in keywords):
            output.append(line[:240])
            if len(output) >= limit:
                break
    return output


def _experience_years(text):
    values = []
    for match in re.finditer(r"(?<!\d)(\d{1,2}(?:\.\d)?)\s*(?:年|years?)", text, re.I):
        value = float(match.group(1))
        if value <= 60:
            values.append(value)
    return max(values, default=0.0)


def score_resume(text, criteria):
    validate_criteria(criteria)
    lower_text = text.casefold()
    years = _experience_years(text)
    results = []
    missing_required = []

    for item in criteria:
        keywords = [keyword.strip() for keyword in item.get("keywords", [])]
        matched = [keyword for keyword in keywords if keyword.casefold() in lower_text]
        missing = [keyword for keyword in keywords if keyword not in matched]
        keyword_ratio = len(matched) / len(keywords) if keywords else 1.0
        min_years = item.get("min_years")
        years_pass = min_years is None or years >= float(min_years)
        ratio = keyword_ratio if years_pass else min(keyword_ratio, 0.4)
        passed = ratio >= 0.5 and years_pass
        awarded = round(item["weight"] * ratio)
        required = bool(item.get("required", False))
        if required and not passed:
            missing_required.append(item["label"])
        evidence = _evidence_lines(text, matched)
        if min_years is not None:
            evidence.append(f"Detected stated experience: {years:g} years")
        results.append(
            CriterionResult(
                key=item["key"],
                label=item["label"],
                weight=item["weight"],
                awarded=awarded,
                required=required,
                passed=passed,
                matched_keywords=matched,
                missing_keywords=missing,
                evidence=evidence[:3],
            )
        )

    score = min(100, sum(item.awarded for item in results))
    if missing_required:
        score = min(score, 59)
    if score >= 80 and not missing_required:
        recommendation = "strong"
    elif score >= 60 and not missing_required:
        recommendation = "review"
    else:
        recommendation = "no"

    strengths = [
        f"{item.label}: {item.awarded}/{item.weight}" for item in results if item.passed
    ][:5]
    risks = [
        f"{item.label}: only {item.awarded}/{item.weight}; verify manually"
        for item in results
        if not item.passed
    ][:5]
    questions = [
        f"请举例说明您在“{item.label}”方面的实际经历和可量化结果。"
        for item in results
        if not item.passed or item.awarded < item.weight
    ][:6]
    return ScoreResult(
        score=score,
        recommendation=recommendation,
        missing_required=missing_required,
        criteria=results,
        strengths=strengths,
        risks=risks,
        interview_questions=questions,
    )
