import unittest
from unittest.mock import Mock, patch

from ai_recruitment.services.deepseek import (
    AIProviderError,
    DeepSeekClient,
    parse_json_object,
)


class DeepSeekTests(unittest.TestCase):
    def test_parses_fenced_json(self):
        result = parse_json_object('```json\n{"summary":"ok","risks":[]}\n```')
        self.assertEqual(result["summary"], "ok")

    def test_parses_json_with_safe_wrapper_text(self):
        result = parse_json_object('Result follows: {"summary":"ok"} end')
        self.assertEqual(result, {"summary": "ok"})

    def test_rejects_non_json(self):
        with self.assertRaises(AIProviderError):
            parse_json_object("plain text")

    def test_requires_api_key(self):
        with self.assertRaises(AIProviderError):
            DeepSeekClient("", "https://api.deepseek.com", "deepseek-chat")

    def test_requires_https_endpoint(self):
        with self.assertRaises(AIProviderError):
            DeepSeekClient("secret", "http://example.com", "deepseek-chat")

    @patch("requests.Session.post")
    def test_uses_current_json_non_thinking_request(self, post):
        response = Mock(status_code=200)
        response.json.return_value = {
            "choices": [{"message": {"content": '{"summary":"ok"}'}}]
        }
        post.return_value = response

        client = DeepSeekClient(
            "secret", "https://api.deepseek.com", "deepseek-v4-flash"
        )
        result = client.analyze("Return a JSON object.")

        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["max_tokens"], 4096)
        self.assertEqual(result.data, {"summary": "ok"})


if __name__ == "__main__":
    unittest.main()
