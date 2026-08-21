import hashlib
import io
import unittest
import zipfile

from ai_recruitment.services.resume_parser import ResumeParseError, parse_resume


def make_docx(text):
    body = "".join(f"<w:p><w:r><w:t>{part}</w:t></w:r></w:p>" for part in text)
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", xml)
        archive.writestr("[Content_Types].xml", "<Types />")
    return output.getvalue()


class ResumeParserTests(unittest.TestCase):
    def test_extracts_docx_without_external_word_library(self):
        data = make_docx(
            [
                "外贸业务员",
                "三年客户开发经验，负责越南与泰国市场",
                "英语六级，能独立商务沟通",
            ]
        )
        result = parse_resume(data, "resume.docx")
        self.assertEqual(result.file_type, "docx")
        self.assertIn("客户开发", result.text)
        self.assertEqual(result.sha256, hashlib.sha256(data).hexdigest())

    def test_extracts_utf8_text(self):
        result = parse_resume(
            "外贸业务经验三年，负责东南亚客户开发、订单跟进与回款，年度销售额持续增长。".encode(),
            "resume.txt",
        )
        self.assertEqual(result.file_type, "txt")
        self.assertIn("东南亚", result.text)

    def test_rejects_unknown_format(self):
        with self.assertRaises(ResumeParseError):
            parse_resume(b"not a resume file with enough contents", "resume.exe")

    def test_rejects_too_short_text(self):
        with self.assertRaises(ResumeParseError):
            parse_resume(b"short", "resume.txt")


if __name__ == "__main__":
    unittest.main()
