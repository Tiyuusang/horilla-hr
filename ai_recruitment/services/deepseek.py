import json
import re
import time
from dataclasses import dataclass
from urllib.parse import urlparse

import requests
from urllib3.util.retry import Retry


class AIProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class AIResponse:
    data: dict
    duration_ms: int
    status_code: int


def parse_json_object(value):
    text = (value or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise AIProviderError("The AI response did not contain a JSON object.")
    try:
        result = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise AIProviderError("The AI returned invalid JSON.") from exc
    if not isinstance(result, dict):
        raise AIProviderError("The AI response must be a JSON object.")
    return result


class DeepSeekClient:
    def __init__(self, api_key, base_url, model, timeout=30, session=None):
        if not api_key:
            raise AIProviderError("DeepSeek is not configured.")
        parsed = urlparse(base_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise AIProviderError("The AI API base must be an HTTPS URL.")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = max(5, min(int(timeout), 120))
        self.session = session or requests.Session()
        retry = Retry(
            total=2,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset({"POST"}),
        )
        self.session.mount("https://", requests.adapters.HTTPAdapter(max_retries=retry))

    def analyze(self, prompt):
        started = time.monotonic()
        try:
            response = self.session.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "thinking": {"type": "disabled"},
                    "temperature": 0.1,
                    "max_tokens": 4096,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are an HR decision-support assistant. Do not infer age, "
                                "gender, ethnicity, health, family status, or other protected "
                                "traits. Return valid JSON only."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise AIProviderError("The AI provider could not be reached.") from exc
        duration_ms = round((time.monotonic() - started) * 1000)
        if response.status_code >= 400:
            raise AIProviderError(
                f"The AI provider returned HTTP {response.status_code}."
            )
        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIProviderError(
                "The AI provider returned an unexpected response."
            ) from exc
        return AIResponse(
            data=parse_json_object(content),
            duration_ms=duration_ms,
            status_code=response.status_code,
        )
