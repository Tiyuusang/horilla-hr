import unittest

from ai_recruitment.services.redaction import redact_text


class RedactionTests(unittest.TestCase):
    def test_redacts_email_and_mobile(self):
        result = redact_text("邮箱 zhang@example.com 手机 +86 13800138000")
        self.assertNotIn("zhang@example.com", result.text)
        self.assertNotIn("13800138000", result.text)
        self.assertEqual(result.counts["email"], 1)
        self.assertEqual(result.counts["mobile"], 1)

    def test_redacts_prc_id(self):
        result = redact_text("身份证：11010519900101123X")
        self.assertIn("[ID REDACTED]", result.text)

    def test_redacts_name_and_address_labels(self):
        result = redact_text(
            "姓名：张三\n家庭住址：浙江省温州市鹿城区某路 1 号\n经验：外贸 3 年"
        )
        self.assertNotIn("张三", result.text)
        self.assertNotIn("某路", result.text)
        self.assertIn("外贸 3 年", result.text)

    def test_redacts_wechat_and_qq(self):
        result = redact_text("微信号: zhangsan_88\nQQ: 12345678")
        self.assertIn("[WECHAT REDACTED]", result.text)
        self.assertIn("[QQ REDACTED]", result.text)

    def test_preserves_sales_amounts(self):
        result = redact_text("年度销售额 10000000 元，增长 35%")
        self.assertIn("10000000", result.text)


if __name__ == "__main__":
    unittest.main()
