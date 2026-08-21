# AI Recruiting Copilot guardrails

## Scope

- Build the AI recruitment capability as the independent `ai_recruitment` app.
- Prefer links to Horilla recruitment models over changes to Horilla core models.
- Keep deterministic, auditable scoring separate from generative explanations.

## Safety and privacy

- Never automate BOSS Zhipin login, scraping, messaging, CAPTCHA handling, cookie
  extraction, fingerprint spoofing, or private APIs.
- Keep the final hiring decision with a human reviewer.
- Redact direct identifiers before any resume text is sent to an AI provider.
- Never persist or log API keys, raw prompts, or unredacted resume text.
- Booking tokens must be random, expiring, single-use, and stored only as hashes.

## Verification

- Run `python -m unittest discover ai_recruitment/tests` for the isolated core.
- Run `python manage.py check` and the Django test suite when dependencies and a
  test database are available.
- Add a migration for every model change.
