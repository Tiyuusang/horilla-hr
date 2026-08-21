import unittest

from django.core.exceptions import ValidationError

from ai_recruitment.services.scoring import score_resume, validate_criteria

CRITERIA = [
    {
        "key": "experience",
        "label": "外贸经验",
        "weight": 60,
        "required": True,
        "keywords": ["外贸", "客户开发"],
        "min_years": 2,
    },
    {
        "key": "language",
        "label": "英语能力",
        "weight": 40,
        "required": False,
        "keywords": ["CET-6", "商务英语"],
    },
]


class ScoringTests(unittest.TestCase):
    def test_full_match_scores_100(self):
        result = score_resume("3年外贸客户开发经验，CET-6，商务英语熟练", CRITERIA)
        self.assertEqual(result.score, 100)
        self.assertEqual(result.recommendation, "strong")

    def test_required_miss_caps_score(self):
        result = score_resume("CET-6，商务英语熟练", CRITERIA)
        self.assertLessEqual(result.score, 59)
        self.assertIn("外贸经验", result.missing_required)
        self.assertEqual(result.recommendation, "no")

    def test_partial_match_is_explainable(self):
        result = score_resume("4年外贸经历，CET-6", CRITERIA)
        self.assertEqual(len(result.criteria), 2)
        self.assertTrue(result.criteria[0].evidence)
        self.assertTrue(result.interview_questions)

    def test_weights_must_total_100(self):
        invalid = [dict(CRITERIA[0], weight=50), CRITERIA[1]]
        with self.assertRaises(ValidationError):
            validate_criteria(invalid)

    def test_duplicate_keys_are_rejected(self):
        invalid = [CRITERIA[0], dict(CRITERIA[1], key="experience")]
        with self.assertRaises(ValidationError):
            validate_criteria(invalid)


if __name__ == "__main__":
    unittest.main()
