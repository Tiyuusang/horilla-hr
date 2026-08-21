from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from ai_recruitment.models import AIJobProfile, InterviewSlot, ResumeAnalysis
from ai_recruitment.services.scoring import validate_criteria

DEFAULT_CRITERIA = [
    {
        "key": "relevant_experience",
        "label": "相关工作经验",
        "weight": 30,
        "required": True,
        "keywords": ["外贸", "B2B", "客户开发"],
        "min_years": 2,
    },
    {
        "key": "language",
        "label": "英语能力",
        "weight": 20,
        "required": False,
        "keywords": ["CET-6", "六级", "商务英语"],
    },
    {
        "key": "industry",
        "label": "行业经验",
        "weight": 20,
        "required": False,
        "keywords": ["工业品", "机械", "制造业"],
    },
    {
        "key": "market",
        "label": "目标市场经验",
        "weight": 15,
        "required": False,
        "keywords": ["东南亚", "越南", "泰国"],
    },
    {
        "key": "results",
        "label": "可量化业绩",
        "weight": 15,
        "required": False,
        "keywords": ["销售额", "增长", "成交", "回款"],
    },
]


class AIJobProfileForm(forms.ModelForm):
    class Meta:
        model = AIJobProfile
        fields = ("recruitment", "name", "jd_text", "criteria", "is_active")
        widgets = {
            "jd_text": forms.Textarea(attrs={"rows": 10}),
            "criteria": forms.Textarea(attrs={"rows": 22, "spellcheck": "false"}),
        }

    def clean_criteria(self):
        criteria = self.cleaned_data["criteria"]
        try:
            return validate_criteria(criteria)
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages) from exc


class InterviewSlotForm(forms.ModelForm):
    class Meta:
        model = InterviewSlot
        fields = ("recruitment", "interviewer", "starts_at", "duration_minutes")
        widgets = {"starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"})}

    def clean_starts_at(self):
        value = self.cleaned_data["starts_at"]
        if value <= timezone.now():
            raise forms.ValidationError("请选择未来时间。")
        return value


class AnalysisReviewForm(forms.ModelForm):
    class Meta:
        model = ResumeAnalysis
        fields = ("human_decision", "review_note")
        widgets = {"review_note": forms.Textarea(attrs={"rows": 4})}
