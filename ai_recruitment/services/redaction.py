import re
from dataclasses import dataclass


@dataclass(frozen=True)
class RedactionResult:
    text: str
    counts: dict


_PATTERNS = (
    (
        "email",
        re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+(?![\w.-])", re.I),
        "[EMAIL REDACTED]",
    ),
    (
        "mobile",
        re.compile(r"(?<!\d)(?:\+?86[ -]?)?1[3-9]\d{9}(?!\d)"),
        "[PHONE REDACTED]",
    ),
    (
        "telephone",
        re.compile(
            r"(?i)(?:联系电话|固定电话|电话|tel(?:ephone)?)\s*[:：]?\s*"
            r"(?:0\d{2,3}[ -]?)?\d{7,8}(?:-\d{1,6})?"
        ),
        "[PHONE REDACTED]",
    ),
    (
        "prc_id",
        re.compile(
            r"(?<!\d)(?:\d{6}(?:18|19|20)\d{2}(?:0[1-9]|1[0-2])"
            r"(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]|\d{15})(?!\d)"
        ),
        "[ID REDACTED]",
    ),
    (
        "wechat",
        re.compile(
            r"(?:微信|WeChat)\s*(?:号|ID)?\s*[:：]?\s*[A-Za-z][\w-]{5,19}", re.I
        ),
        "[WECHAT REDACTED]",
    ),
    (
        "qq",
        re.compile(r"\bQQ\s*[:：]?\s*[1-9]\d{4,11}\b", re.I),
        "[QQ REDACTED]",
    ),
    (
        "name_label",
        re.compile(r"(?im)^(\s*(?:姓名|名字|name)\s*[:：]\s*)[^\n|,，;；]{1,40}$"),
        r"\1[CANDIDATE REDACTED]",
    ),
    (
        "address_label",
        re.compile(
            r"(?im)^(\s*(?:详细地址|家庭住址|现居地址|address)\s*[:：]\s*).{2,120}$"
        ),
        r"\1[ADDRESS REDACTED]",
    ),
)


def redact_text(text):
    """Remove direct identifiers while preserving job-relevant evidence."""
    value = (text or "").replace("\x00", "")
    counts = {}
    for label, pattern, replacement in _PATTERNS:
        value, count = pattern.subn(replacement, value)
        if count:
            counts[label] = count
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value).strip()
    return RedactionResult(text=value, counts=counts)
