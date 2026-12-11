import re

# Pakistani CNIC: 12345-1234567-1 or 13 consecutive digits starting with valid region prefix (1-7)
_CNIC_HYPHEN_RE = re.compile(r"\b\d{5}-\d{7}-\d\b")
_CNIC_PLAIN_RE = re.compile(r"\b[1-7]\d{12}\b")

# Pakistani phone numbers: +92 3XX XXXXXXX, 0092..., 03XX-XXXXXXX, 03XXXXXXXXX
_PK_PHONE_RE = re.compile(r"(?:\+92|0092|0)[\s-]?3\d{2}[\s-]?\d{7}\b")

# Pakistani IBAN (PK + 2 digits + 4 bank code chars + 16 account digits) and long account numbers
_IBAN_RE = re.compile(r"\bPK\d{2}[A-Z0-9]{4}\d{16}\b", re.IGNORECASE)
_BANK_ACCT_RE = re.compile(r"\b\d{14,20}\b")

# Email addresses
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def mask_sensitive_pii(text: str) -> tuple[str, list[str]]:
    """
    Mask CNICs, phone numbers, IBAN/bank account numbers, and emails before sending
    text to external AI providers while preserving document structure and meaning.
    """
    if not text:
        return "", []

    redacted_categories: list[str] = []
    masked = text

    def _apply(pattern: re.Pattern[str], replacement: str, label: str, current: str) -> str:
        updated, count = pattern.subn(replacement, current)
        if count > 0 and label not in redacted_categories:
            redacted_categories.append(label)
        return updated

    masked = _apply(_CNIC_HYPHEN_RE, "[REDACTED_CNIC]", "cnic", masked)
    masked = _apply(_IBAN_RE, "[REDACTED_IBAN]", "iban", masked)
    masked = _apply(_PK_PHONE_RE, "[REDACTED_PHONE]", "phone", masked)
    masked = _apply(_CNIC_PLAIN_RE, "[REDACTED_CNIC]", "cnic", masked)
    masked = _apply(_BANK_ACCT_RE, "[REDACTED_ACCOUNT]", "bank_account", masked)
    masked = _apply(_EMAIL_RE, "[REDACTED_EMAIL]", "email", masked)

    return masked, redacted_categories


def safe_input_preview(text: str, max_len: int = 240) -> str:
    """Create a masked short preview safe for database metadata."""
    masked, _ = mask_sensitive_pii(text.strip())
    single_line = re.sub(r"\s+", " ", masked)
    if len(single_line) <= max_len:
        return single_line
    return single_line[: max_len - 3].rstrip() + "..."
