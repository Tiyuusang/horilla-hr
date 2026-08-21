# AI Recruitment Copilot

The `ai_recruitment` app adds explainable resume screening and interview
booking to Horilla's existing recruitment pipeline. It is designed as a
decision-support tool: a human reviewer always owns the final hiring decision.

## Setup

1. Install Horilla normally and apply migrations:

   ```bash
   python manage.py migrate
   ```

2. Optional: add DeepSeek configuration to `.env`. Without a key, fixed-rule
   scoring, redaction, review, invitation templates, and booking still work.

   ```dotenv
   DEEPSEEK_API_KEY=replace-with-a-secret-from-your-provider
   DEEPSEEK_API_BASE=https://api.deepseek.com
   DEEPSEEK_MODEL=deepseek-v4-flash
   AI_RECRUITMENT_TIMEOUT_SECONDS=30
   ```

3. Start Horilla and open **AI Recruitment** in the sidebar.
4. Create a scoring profile for a Horilla recruitment, add future interview
   slots, and analyze candidates whose resumes are already attached in Horilla.

Never commit `.env` or an API key. The app reads the key from process settings
and does not write it to the database or request audit logs.

## Scoring criteria

Criteria are JSON objects. Weights must total exactly 100:

```json
[
  {
    "key": "relevant_experience",
    "label": "相关工作经验",
    "weight": 60,
    "required": true,
    "keywords": ["外贸", "客户开发"],
    "min_years": 2
  },
  {
    "key": "english",
    "label": "英语能力",
    "weight": 40,
    "required": false,
    "keywords": ["CET-6", "六级", "商务英语"]
  }
]
```

The numeric score is calculated locally. When a required criterion is missed,
the total is capped at 59. The AI provider cannot change the score or the
recommendation; it only explains evidence and drafts supporting text.

## Privacy and audit behavior

- Email addresses, phone numbers, PRC ID numbers, labelled names and addresses,
  WeChat IDs, and QQ numbers are redacted before an AI call.
- The database keeps redacted resume text, a document SHA-256, scoring evidence,
  output, and human review status. It does not duplicate unredacted resume text.
- AI audit rows contain provider/model metadata, latency, status, error type, and
  a request digest. They do not contain prompts, resume text, or API keys.
- PDF parsing is limited to 10 MB and 60 pages. DOCX expansion and member counts
  are bounded to reduce archive-bomb risk.

Before production use, document the lawful basis for processing candidate data,
retention periods, deletion procedures, and the applicable local employment and
privacy requirements.

## Interview booking security

- Links use 256-bit random tokens; only a keyed SHA-256 digest is stored.
- Links expire after seven days and become invalid after one successful booking.
- Booking runs in a database transaction and locks both the link and selected
  slot, preventing two candidates from taking the same slot.
- A successful booking creates Horilla's native `InterviewSchedule` record.

## BOSS Zhipin boundary

This app does not automate BOSS Zhipin login, browsing, scraping, private APIs,
cookies, CAPTCHA, greetings, or message sending. The supported workflow is:

1. HR obtains a resume through a permitted platform workflow and attaches it to
   the Horilla candidate.
2. Horilla analyzes and ranks the resume.
3. HR reviews the result and copies an invitation or booking link.
4. HR personally sends it through the recruiting platform.

## Verification

```bash
python -m unittest discover ai_recruitment/tests -v
python manage.py test ai_recruitment.tests -v 1
python manage.py check
python manage.py makemigrations --check --dry-run
```
