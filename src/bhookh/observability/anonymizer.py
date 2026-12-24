"""Privacy-by-default regex anonymizer for LangSmith traces and feedback."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any, cast

from langsmith.anonymizer import DEFAULT_SECRET_RULES, StringNodeRule, create_anonymizer

RedactionRule = tuple[re.Pattern[str], str]

# Layer 1: Pre-rules fixing SDK edge cases and escaped nested MCP JSON secrets.
_PRE_RULES: tuple[RedactionRule, ...] = (
    # Greedy Google API key pattern before DEFAULT_SECRET_RULES's fixed 35-char suffix rule.
    (re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"), "[SECRET_DETECTED]"),
    # Plain and \"-escaped JSON secret fields; explicitly excludes bare "code" (coupon codes).
    (
        re.compile(
            r"(?i)"
            r'(\\*["\'](?:access_token|refresh_token|client_secret|authorization_code|'
            r'auth_code|api_key|auth_token|password)\\*["\']\s*:\s*\\*["\'])'
            r'((?:[^"\\]|\\[^"])+?)'
            r'(\\*["\'])'
        ),
        r"\1[SECRET_DETECTED]\3",
    ),
    # OAuth redirect URL query parameter ?code=... / &code=... without touching JSON "code".
    (re.compile(r"([?&]code=)([^&#\s\"'\\]+)"), r"\1[SECRET_DETECTED]"),
)

# Layer 3: bhookh-specific Indian PII and delivery address rules.
_PII_RULES: tuple[RedactionRule, ...] = (
    # Email addresses (preserves URLs without '@').
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL_REDACTED]"),
    # Indian phone numbers: +91 / 0-prefixed, formatted 5+5, and contextual keys.
    # Avoids corrupting bare 10-digit Swiggy/Zomato menu_item_id or restaurant_id values.
    (re.compile(r"(?<!\w)(?:\+91[\s-]?|0)[6-9]\d{4}[\s-]?\d{5}\b"), "[PHONE_REDACTED]"),
    (re.compile(r"(?<!\d)[6-9]\d{4}[\s-]\d{5}(?!\d)"), "[PHONE_REDACTED]"),
    (
        re.compile(
            r"(?i)"
            r'(\\*["\']?(?:phone|mobile|contact|tel|whatsapp|call)(?:_number|_no)?'
            r'\\*["\']?\s*[:=]\s*\\*["\']?)'
            r"(?:\+91[\s-]?)?[6-9]\d{9}"
            r'(\\*["\']?)'
        ),
        r"\1[PHONE_REDACTED]\2",
    ),
    # Structured address JSON keys (plain and \"-escaped), preserving short label/addressTag.
    (
        re.compile(
            r"(?i)"
            r'(\\*["\'](?:formatted_address|building_or_society|addressLine|address_line|'
            r"fullAddress|location_name|street_address|delivery_address|"
            r'house_no|flat_no|door_no)\\*["\']\s*:\s*\\*["\'])'
            r'((?:[^"\\]|\\[^"])*?)'
            r'(\\*["\'])'
        ),
        r"\1[ADDRESS_REDACTED]\3",
    ),
    # Compound display_name suffix after " — " (matches literal em-dash and JSON \u2014).
    (
        re.compile(
            r"(?i)"
            r'(\\*["\']display_name\\*["\']\s*:\s*\\*["\'][^"\\]*?\s(?:\u2014|\\+u2014)\s)'
            r'((?:[^"\\]|\\[^"])*?)'
            r'(\\*["\'])'
        ),
        r"\1[ADDRESS_REDACTED]\3",
    ),
    # Digit-anchored free-text unit/house/flat details (preserves "House of Biryani", "FLAT150", etc.).
    (
        re.compile(
            r"(?i)\b(?:flat|apt|apartment|house|h\.?\s*no\.?|door(?:\s*no\.?)?|"
            r"plot|unit|room|suite|wing|block|tower)"
            r"(?:\s+(?:no\.?|#|:|-)?\s*|\s*(?:no\.?|#|:|-)\s*)"
            r"[A-Za-z]?-?\d+[A-Za-z0-9/-]*\b"
        ),
        "[ADDRESS_UNIT_REDACTED]",
    ),
    # Free-text numbered street/floor/sector tokens (preserves ETAs and quantities).
    (
        re.compile(
            r"(?i)\b\d+(?:st|nd|rd|th)?\s+(?:floor|flr|main|cross|phase|sector|"
            r"block|stage|lane|road|rd|street|st|avenue|ave)\b"
        ),
        "[ADDRESS_STREET_REDACTED]",
    ),
    # Contextual Indian 6-digit PIN codes (preserves bare JSON restaurant_id and INR decimals).
    (
        re.compile(
            r"(?:(?<=PIN[\s:-])|(?<=pin[\s:-])|(?<=,\s)|(?<=-\s)|(?<=\s))[1-8]\d{5}\b(?!\.\d)"
        ),
        "[PIN_REDACTED]",
    ),
    # High-precision GPS coordinates (>= 3 fractional digits; preserves ratings/distances).
    (
        re.compile(
            r"(?i)"
            r'(\\*["\']?(?:lat|lng|lon|latitude|longitude)\\*["\']?\s*[:=]\s*\\*["\']?)'
            r"-?\d{1,3}\.\d{3,}"
            r'(\\*["\']?)'
        ),
        r"\1[COORD_REDACTED]\2",
    ),
)


def _compile_default_secret_rules() -> tuple[RedactionRule, ...]:
    """Compile LangSmith's built-in ``DEFAULT_SECRET_RULES`` into typed regex tuples.

    Returns:
        Tuple of ``(compiled_pattern, replacement_str)`` rules.
    """
    compiled: list[RedactionRule] = []
    for rule in DEFAULT_SECRET_RULES:
        raw_pattern = rule["pattern"]
        if isinstance(raw_pattern, str):
            pattern: re.Pattern[str] = re.compile(raw_pattern)
        else:
            pattern = cast(re.Pattern[str], raw_pattern)
        raw_replace = rule.get("replace")
        replacement = raw_replace if isinstance(raw_replace, str) else "[SECRET_DETECTED]"
        compiled.append((pattern, replacement))
    return tuple(compiled)


_COMPILED_DEFAULT_SECRET_RULES: tuple[RedactionRule, ...] = _compile_default_secret_rules()

_ALL_RULES: tuple[RedactionRule, ...] = (
    *_PRE_RULES,
    *_COMPILED_DEFAULT_SECRET_RULES,
    *_PII_RULES,
)

_STRING_NODE_RULES: list[StringNodeRule] = [
    {"pattern": pattern, "replace": replacement} for pattern, replacement in _ALL_RULES
]


_MAX_ANONYMIZER_DEPTH = 24

_SECRET_DICT_KEYS: frozenset[str] = frozenset(
    {
        "access_token",
        "refresh_token",
        "client_secret",
        "authorization_code",
        "auth_code",
        "api_key",
        "auth_token",
        "password",
    }
)
_ADDRESS_DICT_KEYS: frozenset[str] = frozenset(
    {
        "formatted_address",
        "building_or_society",
        "addressline",
        "address_line",
        "fulladdress",
        "location_name",
        "street_address",
        "delivery_address",
        "house_no",
        "flat_no",
        "door_no",
    }
)
_PHONE_DICT_KEYS: frozenset[str] = frozenset(
    {
        "phone",
        "mobile",
        "phone_number",
        "mobile_number",
        "contact_number",
        "tel",
        "whatsapp",
    }
)
_EMAIL_DICT_KEYS: frozenset[str] = frozenset({"email", "email_address"})
_COORD_DICT_KEYS: frozenset[str] = frozenset({"lat", "lng", "lon", "latitude", "longitude"})


def _is_non_empty_scalar(value: Any) -> bool:
    """Return True when ``value`` is a non-empty scalar eligible for key-based redaction.

    Args:
        value: Dictionary entry value to inspect.

    Returns:
        ``True`` if ``value`` is a non-blank string or non-``None`` primitive.
    """
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return not isinstance(value, (dict, list, tuple))


def _redact_display_name(value: Any) -> Any:
    """Scrub building/society suffixes from compound ``display_name`` values.

    Preserves short non-PII labels (e.g. ``"Home"`` or ``"Work"``) while replacing
    any suffix after ``" — "`` or ``" - "`` with ``"[ADDRESS_REDACTED]"``.

    Args:
        value: Raw ``display_name`` field value.

    Returns:
        Redacted ``display_name`` value.
    """
    if not isinstance(value, str):
        return value
    for separator in (" \u2014 ", " - "):
        if separator in value:
            prefix, _sep, _suffix = value.partition(separator)
            return f"{redact_text(prefix)}{separator}[ADDRESS_REDACTED]"
    return redact_text(value)


def _redact_dict_entry(key: Any, value: Any, depth: int) -> Any:
    """Apply key-aware redaction to one dictionary entry before string scrubbing.

    Args:
        key: Dictionary key.
        value: Dictionary value.
        depth: Current recursion depth.

    Returns:
        Redacted value for ``key``.
    """
    lower_key = key.lower() if isinstance(key, str) else ""
    if lower_key in _SECRET_DICT_KEYS and _is_non_empty_scalar(value):
        return "[SECRET_DETECTED]"
    if lower_key in _ADDRESS_DICT_KEYS and _is_non_empty_scalar(value):
        return "[ADDRESS_REDACTED]"
    if lower_key == "display_name":
        return _redact_display_name(value)
    if lower_key in _PHONE_DICT_KEYS and _is_non_empty_scalar(value):
        return "[PHONE_REDACTED]"
    if lower_key in _EMAIL_DICT_KEYS and _is_non_empty_scalar(value):
        return "[EMAIL_REDACTED]"
    if lower_key in _COORD_DICT_KEYS and (
        (isinstance(value, (int, float)) and not isinstance(value, bool))
        or (isinstance(value, str) and bool(value.strip()))
    ):
        return "[COORD_REDACTED]"
    return _redact_structure(value, depth + 1)


def _redact_structure(obj: Any, depth: int = 0) -> Any:
    """Recursively apply key-aware and string redaction to dicts, lists, and tuples.

    Args:
        obj: Arbitrary payload object.
        depth: Current recursion depth (bounded by ``_MAX_ANONYMIZER_DEPTH``).

    Returns:
        Structure with sensitive dict entries and leaf strings redacted.
    """
    if isinstance(obj, str):
        return redact_text(obj)
    if depth >= _MAX_ANONYMIZER_DEPTH:
        return obj
    if isinstance(obj, dict):
        return {k: _redact_dict_entry(k, v, depth) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_redact_structure(item, depth + 1) for item in obj]
    if isinstance(obj, tuple):
        return tuple(_redact_structure(item, depth + 1) for item in obj)
    return obj


def create_bhookh_anonymizer() -> Callable[[Any], Any]:
    """Build the deterministic LangSmith anonymizer configured for bhookh.

    Combines a bounded (``max_depth=24``) key-aware recursive dict/list/tuple walker
    with ``langsmith.anonymizer.create_anonymizer(..., max_depth=24)`` so both Python
    dict payloads (including numeric GPS coordinates) and serialized JSON strings are
    scrubbed before leaving the machine.

    Returns:
        Callable suitable for ``langsmith.Client(anonymizer=...)``.
    """
    string_anonymizer = create_anonymizer(_STRING_NODE_RULES, max_depth=_MAX_ANONYMIZER_DEPTH)

    def _anonymize(data: Any) -> Any:
        return string_anonymizer(_redact_structure(data, depth=0))

    return _anonymize


def redact_text(text: str) -> str:
    """Apply bhookh's ordered secret and Indian PII redaction rules to a single string.

    Args:
        text: Raw input text (e.g. a Web PWA feedback comment or diagnostic string).

    Returns:
        Redacted string with secrets and sensitive PII replaced by explicit placeholders.
    """
    result = text
    for pattern, replacement in _ALL_RULES:
        result = pattern.sub(replacement, result)
    return result
