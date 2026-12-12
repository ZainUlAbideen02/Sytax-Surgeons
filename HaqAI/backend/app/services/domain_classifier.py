from __future__ import annotations

import re

from app.schemas import DomainClassification

_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")
_LATIN_SCRIPT = re.compile(r"[A-Za-z]")
_PASHTO_MARKERS = set("ټځڅډړږښګڼېۍۀ")

_CATEGORY_TERMS: dict[str, tuple[str, ...]] = {
    "scholarship": (
        "scholarship", "stipend", "student grant", "university grant", "تعلیمی وظیف", "وظیفہ", "وظائف", "اسکالرشپ", "بورسیه", "تحصیل",
    ),
    "financial_assistance": (
        "financial assistance", "cash assistance", "cash transfer", "subsidy", "relief payment", "bisp", "8171", "ehsaas", "kafalat", "امداد", "مالی امداد", "سبسڈی", "کفالت", "احساس", "بینظیر",
    ),
    "public_sector_jobs": (
        "government job", "public sector job", "recruitment", "vacancy", "vacancies", "job notice", "سرکاری نوکری", "ملازمت", "بھرتی", "آسامی",
    ),
    "education_training": (
        "training programme", "training program", "vocational training", "skills programme", "skills program", "admission notice", "تعلیمی پروگرام", "تربیتی پروگرام", "ہنر", "داخلہ",
    ),
    "agriculture_assistance": (
        "farmer subsidy", "agriculture scheme", "kisan card", "farmer card", "fertilizer subsidy", "کسان", "زرعی امداد", "کسان کارڈ", "کھاد سبسڈی",
    ),
    "healthcare_programme": (
        "health card", "health programme", "health program", "vaccination campaign", "public hospital", "صحت کارڈ", "صحت پروگرام", "ویکسین مہم", "سرکاری ہسپتال",
    ),
    "social_welfare": (
        "social welfare", "welfare programme", "welfare program", "orphan support", "disability benefit", "widow support", "سماجی بہبود", "فلاحی", "معذوری الاؤنس", "یتیم", "بیوہ امداد",
    ),
    "citizen_service": (
        "citizen service", "public service", "appointment", "registration centre", "registration center", "identity card", "شناختی کارڈ", "اپائنٹمنٹ", "رجسٹریشن", "عوامی سہولت",
    ),
    "government_announcement": (
        "government announcement", "official notification", "public notice", "department notification", "govt scheme", "government scheme", "سرکاری اعلان", "سرکاری اطلاع", "محکمہ", "حکومتی اسکیم", "سرکاری اسکیم",
    ),
}

_CLEARLY_UNRELATED = re.compile(
    r"\b(?:write (?:me )?a poem|poetry|joke|tell me a joke|recipe|birthday wish|"
    r"coding question|write code|debug (?:this|my)|python code|javascript code|"
    r"general knowledge|capital of (?:france|japan|canada|australia)|what is the weather|"
    r"how are you|let us chat|movie review|song lyrics)\b|"
    r"(?:شاعری لکھ|لطیفہ سن|کھانا پکانے کی ترکیب|مجھے کوڈ|موسم کیسا|آپ کیسے ہیں)",
    re.IGNORECASE,
)
_UNRELATED_CREATION_INTENT = re.compile(
    r"\b(?:write|draft|compose|create|generate|make)\b.{0,80}\b(?:poem|poetry|joke|song|lyrics|story|essay|speech|movie review|homework|assignment|code|script)\b|"
    r"\b(?:solve|answer)\b.{0,50}\b(?:homework|assignment|coding problem)\b",
    re.IGNORECASE,
)
_PUBLIC_CONTEXT_TERMS = (
    "apply", "application", "eligible", "eligibility", "register", "registration", "notice", "notification",
    "received", "sms", "message", "announcement", "department", "portal", "deadline", "stipend", "grant",
    "benefit", "domicile", "admission", "selected", "selection", "required documents", "how can i apply",
    "university", "universities", "student", "students", "job", "jobs", "vacancy", "vacancies", "career",
    "سرکاری", "درخواست", "اہلیت", "رجسٹریشن", "اعلان", "اطلاع", "محکمہ", "داخلہ", "وظیفہ", "امداد",
    "آخری تاریخ", "دستاویزات", "پیغام", "موصول", "فائدہ", "وظائف",
)
_STRONG_PROGRAM_IDENTIFIERS = (
    "bisp", "8171", "ehsaas", "kafalat", "benazir income support", "hec", "peef", "kpef", "pitb",
    "nadra", "kisan card", "sehat card", "احساس کفالت", "بینظیر انکم سپورٹ", "کسان کارڈ", "صحت کارڈ",
)


def _contains_term(text: str, term: str) -> bool:
    if re.search(r"[A-Za-z]", term):
        return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", text, re.IGNORECASE))
    return term in text


def detect_language(text: str) -> str:
    arabic = len(_ARABIC_SCRIPT.findall(text))
    latin = len(_LATIN_SCRIPT.findall(text))
    if arabic and latin and min(arabic, latin) / max(arabic + latin, 1) >= 0.2:
        return "mixed"
    if arabic:
        return "ps" if any(char in _PASHTO_MARKERS for char in text) else "ur"
    return "en"


def classify_content(text: str) -> DomainClassification:
    """Conservative, explainable routing before any external AI or web request."""
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    language = detect_language(cleaned)
    normalized = cleaned.casefold()
    matches = {
        category: [term for term in terms if _contains_term(normalized, term.casefold())]
        for category, terms in _CATEGORY_TERMS.items()
    }
    matched_categories = [category for category, terms in matches.items() if terms]
    public_context = [term for term in _PUBLIC_CONTEXT_TERMS if _contains_term(normalized, term.casefold())]
    strong_identifiers = [term for term in _STRONG_PROGRAM_IDENTIFIERS if _contains_term(normalized, term.casefold())]

    # Explicit general writing/coding requests stay out of Dastak even if they
    # mention a scholarship or agency as their subject.
    has_notice_context = any(term in public_context for term in ("notice", "notification", "received", "sms", "message", "announcement", "portal", "deadline", "درخواست", "اعلان", "اطلاع", "پیغام", "موصول"))
    if _UNRELATED_CREATION_INTENT.search(cleaned) and not has_notice_context:
        return DomainClassification(
            is_supported=False,
            detected_category="unrelated",
            detected_language=language,
            confidence=0.97,
            rejection_reason="The request asks for general writing or coding rather than help with a public-service notice or application.",
        )

    # A specific public programme identifier is meaningful evidence. Generic
    # words such as “scholarship” require supporting service or notice context.
    if matched_categories and (strong_identifiers or public_context or len({term for values in matches.values() for term in values}) >= 2):
        confidence = min(0.98, 0.72 + 0.04 * len(public_context) + 0.08 * bool(strong_identifiers))
        return DomainClassification(
            is_supported=True,
            detected_category=matched_categories[0] if len(matched_categories) == 1 else "multiple_citizen_services",
            detected_language=language,
            confidence=confidence,
            requires_clarification=False,
        )

    generic_notice = any(_contains_term(normalized, term) for term in ("scheme", "programme", "program", "اسکیم", "پروگرام"))
    notice_context = any(term in public_context for term in ("notice", "notification", "received", "sms", "message", "announcement", "پیغام", "موصول", "اعلان", "اطلاع"))
    if generic_notice and notice_context:
        return DomainClassification(
            is_supported=True,
            detected_category="government_announcement",
            detected_language=language,
            confidence=0.68,
            requires_clarification=False,
        )

    if _CLEARLY_UNRELATED.search(cleaned) and not has_notice_context:
        return DomainClassification(
            is_supported=False,
            detected_category="unrelated",
            detected_language=language,
            confidence=0.97,
            rejection_reason="The submitted request is outside Dastak's Pakistani citizen-assistance topics.",
        )

    word_count = len(cleaned.split())
    if not cleaned or word_count < 5 or matched_categories or public_context:
        return DomainClassification(
            is_supported=False,
            detected_category="ambiguous",
            detected_language=language,
            confidence=0.42,
            rejection_reason=None,
            requires_clarification=True,
        )

    return DomainClassification(
        is_supported=False,
        detected_category="unrelated",
        detected_language=language,
        confidence=0.83,
        rejection_reason="The submitted content does not appear to describe a supported public-service or citizen-assistance topic.",
    )
