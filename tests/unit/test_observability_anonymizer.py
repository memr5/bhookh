"""Unit tests for the privacy-by-default LangSmith anonymizer and ``redact_text``."""

from __future__ import annotations

import json
from typing import Any

import pytest

from bhookh.observability.anonymizer import create_bhookh_anonymizer, redact_text


def test_pre_rule_redacts_extended_google_aiza_key_completely() -> None:
    long_key = "AIza" + "SyD1234567890abcdefghijklmnopqrstuvwxYZ9999"
    result = redact_text(f"Using key {long_key} for Gemini")
    assert "AIza" not in result
    assert "YZ9999" not in result
    assert "[SECRET_DETECTED]" in result


def test_pre_rule_redacts_escaped_and_plain_json_oauth_secrets_while_preserving_tokens_and_coupons() -> (
    None
):
    inner = json.dumps(
        {
            "access_token": "eyJhbGciOiJSUzI1NiJ9.payload.sig",
            "refresh_token": "rt_secret_refresh_998877",
            "client_secret": "cs_very_secret_value",
            "authorization_code": "ac_secret_code_1122",
            "auth_code": "auth_code_3344",
            "api_key": "custom_api_key_5566",
            "auth_token": "at_secret_7788",
            "password": "my-secret-password",
            "code": "FLAT150",
            "token_usage": 512,
            "input_tokens": 300,
            "output_tokens": 212,
        }
    )
    # Double-encode to simulate MCP tool payload serialized inside a JSON string
    nested = json.dumps({"tool_output": inner})
    scrubbed = redact_text(nested)

    for leaked in (
        "rt_secret_refresh_998877",
        "cs_very_secret_value",
        "ac_secret_code_1122",
        "auth_code_3344",
        "custom_api_key_5566",
        "at_secret_7788",
        "my-secret-password",
    ):
        assert leaked not in scrubbed

    # Coupon code and token usage metrics MUST remain intact
    assert "FLAT150" in scrubbed
    assert "token_usage" in scrubbed
    assert "input_tokens" in scrubbed
    assert "output_tokens" in scrubbed


def test_pre_rule_redacts_oauth_redirect_url_code_param_only() -> None:
    text = (
        "Callback URL: https://127.0.0.1:8765/callback?code=oauth_secret_abc123&state=xyz "
        "and secondary https://example.com/auth?foo=1&code=oauth_secret_def456#frag "
        'plus coupon {"code": "SWIGGYIT", "discount_inr": "120.00"}'
    )
    scrubbed = redact_text(text)

    assert "oauth_secret_abc123" not in scrubbed
    assert "oauth_secret_def456" not in scrubbed
    assert "SWIGGYIT" in scrubbed
    assert "120.00" in scrubbed


def test_default_secret_rules_redact_langsmith_openai_bearer_and_jwt() -> None:
    fake_ls_key = "lsv2_pt_" + "0" * 32 + "_" + "0" * 10
    fake_openai_key = "sk-proj-" + "0" * 40
    text = (
        f"LANGSMITH_API_KEY={fake_ls_key} "
        "Authorization: Bearer tok_super_secret_bearer_token "
        f"x-api-key: {fake_openai_key} "
    )
    scrubbed = redact_text(text)

    assert fake_ls_key not in scrubbed
    assert "tok_super_secret_bearer_token" not in scrubbed
    assert fake_openai_key not in scrubbed


def test_email_redaction_preserves_urls_without_at() -> None:
    text = "Contact priya.sharma@example.co.in or visit https://mcp.swiggy.com/food"
    scrubbed = redact_text(text)

    assert "priya.sharma@example.co.in" not in scrubbed
    assert "[EMAIL_REDACTED]" in scrubbed
    assert "https://mcp.swiggy.com/food" in scrubbed


def test_indian_phone_redaction_preserves_bare_ten_digit_platform_ids() -> None:
    payload = (
        "Call +91 9876543210 or +91-98765-43210 or 09876543210 or 98765 43210 or 98765-43210. "
        'JSON: {"phone": "9876543210", "mobile": "8765432109", '
        '"menu_item_id": "9876543210", "restaurant_id": "8765432109", "address_id": "7654321098"}'
    )
    scrubbed = redact_text(payload)

    assert "+91 9876543210" not in scrubbed
    assert "+91-98765-43210" not in scrubbed
    assert "09876543210" not in scrubbed
    assert "98765 43210" not in scrubbed
    assert "98765-43210" not in scrubbed
    assert '"phone": "[PHONE_REDACTED]"' in scrubbed
    assert '"mobile": "[PHONE_REDACTED]"' in scrubbed
    # Bare 10-digit platform IDs MUST remain intact
    assert '"menu_item_id": "9876543210"' in scrubbed
    assert '"restaurant_id": "8765432109"' in scrubbed
    assert '"address_id": "7654321098"' in scrubbed


def test_structured_address_and_display_name_suffix_redaction_preserves_labels() -> None:
    plain_json = json.dumps(
        {
            "label": "Home",
            "addressTag": "Work",
            "display_name": "Home — Prestige Shantiniketan",
            "formatted_address": "Flat 402, Prestige Shantiniketan, Whitefield, Bengaluru 560048",
            "building_or_society": "Prestige Shantiniketan",
            "addressLine": "Tower 3, 12th Main",
            "house_no": "402B",
        }
    )
    escaped_json = json.dumps({"nested": plain_json})

    for sample in (plain_json, escaped_json):
        scrubbed = redact_text(sample)
        assert "Prestige Shantiniketan" not in scrubbed
        assert "Whitefield" not in scrubbed
        assert "402B" not in scrubbed
        assert "Home" in scrubbed
        assert "Work" in scrubbed
        assert "[ADDRESS_REDACTED]" in scrubbed


def test_free_text_unit_and_street_redaction_preserves_restaurant_and_dish_names() -> None:
    text = (
        "Deliver to Flat 402, Tower B-3, 3rd Floor, 12th Main, 4th Cross. "
        "Order from House of Biryani, Flat White Cafe, Plot Twist Burger: "
        "2x Roomali Roti, 500ml Coke, ETA 25-30 mins."
    )
    scrubbed = redact_text(text)

    assert "Flat 402" not in scrubbed
    assert "Tower B-3" not in scrubbed
    assert "3rd Floor" not in scrubbed
    assert "12th Main" not in scrubbed
    assert "4th Cross" not in scrubbed
    assert "[ADDRESS_UNIT_REDACTED]" in scrubbed
    assert "[ADDRESS_STREET_REDACTED]" in scrubbed

    assert "House of Biryani" in scrubbed
    assert "Flat White Cafe" in scrubbed
    assert "Plot Twist Burger" in scrubbed
    assert "Roomali Roti" in scrubbed
    assert "25-30 mins" in scrubbed
    assert "500ml" in scrubbed


def test_indian_pin_and_gps_redaction_preserves_ids_ratings_and_prices() -> None:
    text = (
        "Bengaluru, 560038; PIN 110001; Karnataka - 560048. "
        '{"restaurant_id": "426730", "lat": 12.9715987, "lng": 77.5945627, '
        '"latitude": "12.9716", "longitude": "77.5946", '
        '"rating": 4.5, "distance_km": 2.3, "price": "₹365.50", "total": "₹1,245.00"}'
    )
    scrubbed = redact_text(text)

    assert "560038" not in scrubbed
    assert "110001" not in scrubbed
    assert "560048" not in scrubbed
    assert "12.9715987" not in scrubbed
    assert "77.5945627" not in scrubbed
    assert "12.9716" not in scrubbed
    assert "77.5946" not in scrubbed
    assert "[PIN_REDACTED]" in scrubbed
    assert "[COORD_REDACTED]" in scrubbed

    assert '"restaurant_id": "426730"' in scrubbed
    assert '"rating": 4.5' in scrubbed
    assert '"distance_km": 2.3' in scrubbed
    assert "₹365.50" in scrubbed
    assert "₹1,245.00" in scrubbed


def test_anonymizer_traverses_deeply_nested_structures_up_to_depth_24() -> None:
    anonymizer = create_bhookh_anonymizer()

    # Build a 20-level nested dict/list payload (well beyond default max_depth=10)
    fake_google_key = "AIza" + "SyD1234567890abcdefghijklmnopqrstuvwxYZ99"
    leaf: Any = {"note": f"Email ravi@example.com phone +91 9876543210 key {fake_google_key}"}
    payload: Any = leaf
    for idx in range(18):
        payload = [payload] if idx % 2 == 0 else {f"level_{idx}": payload}

    scrubbed = anonymizer(payload)
    serialized = json.dumps(scrubbed)

    assert "ravi@example.com" not in serialized
    assert "9876543210" not in serialized
    assert fake_google_key[:17] not in serialized
    assert "[EMAIL_REDACTED]" in serialized
    assert "[PHONE_REDACTED]" in serialized
    assert "[SECRET_DETECTED]" in serialized


def test_mixed_payload_privacy_matrix_redacts_all_sensitive_and_preserves_domain_data() -> None:
    """T020: Simultaneous redaction + domain preservation on realistic mixed MCP payload."""
    anonymizer = create_bhookh_anonymizer()

    nested_mcp_json = json.dumps(
        {
            "restaurant_id": "426730",
            "menu_item_id": "9876543210",
            "restaurant_name": "House of Biryani",
            "dishes": ["Hyderabadi Chicken Dum Biryani", "Roomali Roti", "Flat White Cafe Latte"],
            "coupon": {"code": "FLAT150", "discount_inr": "150.00"},
            "final_payable_inr": "365.50",
            "eta_minutes": "25-30 mins",
            "rating": 4.4,
            "distance_km": 2.3,
            "address": {
                "label": "Home",
                "display_name": "Home — Brigade Metropolis",
                "building_or_society": "Brigade Metropolis",
                "formatted_address": "Flat 704, Tower 2, 12th Main, Mahadevapura, Bengaluru, 560048",
                "lat": 12.9912345,
                "lng": 77.7012345,
            },
            "customer_contact": {"phone": "9876543210", "email": "aarav.mehta@example.com"},
            "auth": {
                "access_token": "tok_swiggy_live_access_999",
                "refresh_token": "rt_swiggy_live_refresh_888",
                "redirect": "https://127.0.0.1:8765/cb?code=oauth_code_777&state=ok",
            },
        }
    )

    # Construct synthetic secret-shaped fixtures dynamically to avoid triggering secret scanners.
    fake_ls_key = "lsv2_pt_" + "abcdef1234567890" * 2 + "_" + "1234567890"
    fake_google_key = "AIza" + "SyA1234567890abcdefghijklmnopqrstuvwx99999"

    run_payload = {
        "messages": [
            {
                "role": "tool",
                "content": nested_mcp_json,
                "headers": {"Authorization": "Bearer live_bearer_secret_111"},
            }
        ],
        "error": f"Auth failed with key {fake_ls_key} and {fake_google_key}",
        "metadata": {
            "address_label": "Home",
            "savings_inr": "42.50",
        },
    }

    scrubbed = anonymizer(run_payload)
    serialized = json.dumps(scrubbed)

    # All sensitive PII and secrets MUST be absent
    for sensitive in (
        "Brigade Metropolis",
        "Flat 704",
        "Tower 2",
        "12th Main",
        "560048",
        "12.9912345",
        "77.7012345",
        "aarav.mehta@example.com",
        "tok_swiggy_live_access_999",
        "rt_swiggy_live_refresh_888",
        "oauth_code_777",
        "live_bearer_secret_111",
        fake_ls_key[:24],
        fake_google_key[:17],
    ):
        assert sensitive not in serialized, f"Sensitive token leaked: {sensitive}"

    # All non-PII domain debugging fields MUST be preserved
    for preserved in (
        "426730",
        "9876543210",  # bare menu_item_id preserved (phone context redacted)
        "House of Biryani",
        "Hyderabadi Chicken Dum Biryani",
        "Roomali Roti",
        "Flat White Cafe Latte",
        "FLAT150",
        "365.50",
        "25-30 mins",
        "4.4",
        "2.3",
        "Home",
        "42.50",
    ):
        assert preserved in serialized, f"Non-PII domain field corrupted: {preserved}"


@pytest.mark.parametrize("sample", ["", "₹250.00 बिरयानी 🍛", "plain text with no secrets"])
def test_redact_text_handles_unicode_deterministically(sample: str) -> None:
    assert redact_text(sample) == sample


def test_anonymizer_redacts_python_dict_payloads_with_key_awareness_and_numeric_coords() -> None:
    """Round 1 P1: Key-aware redaction on Python dicts (not only serialized JSON strings)."""
    anonymizer = create_bhookh_anonymizer()
    payload: dict[str, Any] = {
        "display_name": "Home — Prestige Shantiniketan",
        "work_display": {"display_name": "Work - Embassy TechVillage"},
        "pure_display": {"display_name": "Home"},
        "label": "Home",
        "formatted_address": "Flat 402, Prestige Shantiniketan, Whitefield, Bengaluru 560048",
        "building_or_society": "Prestige Shantiniketan",
        "phone": "9876543210",
        "mobile_number": "8765432109",
        "email": "priya@example.com",
        "access_token": "tok_swiggy_live_access_999",
        "refresh_token": "rt_swiggy_live_refresh_888",
        "lat": 12.9715987,
        "lng": 77.5945627,
        "latitude": "12.9716",
        "coupon": {"code": "FLAT150", "discount_inr": "150.00"},
        "restaurant_name": "Meghana Foods",
        "final_payable_inr": "365.50",
        "nested_tuple": ({"password": "my-dict-password"},),
    }

    scrubbed = anonymizer(payload)

    assert scrubbed["display_name"] == "Home — [ADDRESS_REDACTED]"
    assert scrubbed["work_display"]["display_name"] == "Work - [ADDRESS_REDACTED]"
    assert scrubbed["pure_display"]["display_name"] == "Home"
    assert scrubbed["label"] == "Home"
    assert scrubbed["formatted_address"] == "[ADDRESS_REDACTED]"
    assert scrubbed["building_or_society"] == "[ADDRESS_REDACTED]"
    assert scrubbed["phone"] == "[PHONE_REDACTED]"
    assert scrubbed["mobile_number"] == "[PHONE_REDACTED]"
    assert scrubbed["email"] == "[EMAIL_REDACTED]"
    assert scrubbed["access_token"] == "[SECRET_DETECTED]"
    assert scrubbed["refresh_token"] == "[SECRET_DETECTED]"
    assert scrubbed["lat"] == "[COORD_REDACTED]"
    assert scrubbed["lng"] == "[COORD_REDACTED]"
    assert scrubbed["latitude"] == "[COORD_REDACTED]"
    assert scrubbed["coupon"]["code"] == "FLAT150"
    assert scrubbed["restaurant_name"] == "Meghana Foods"
    assert scrubbed["final_payable_inr"] == "365.50"
    assert scrubbed["nested_tuple"][0]["password"] == "[SECRET_DETECTED]"


def test_pre_rule_redacts_backslash_escaped_secret_values() -> None:
    """Round 1 P3: Backslash-escaped secret values like tok\\/12345 must be redacted."""
    sample = r'{"auth_code": "tok\/12345", "code": "FLAT150"}'
    scrubbed = redact_text(sample)

    assert "12345" not in scrubbed
    assert "tok" not in scrubbed
    assert "[SECRET_DETECTED]" in scrubbed
    assert "FLAT150" in scrubbed


def test_anonymizer_redacts_strings_inside_tuples() -> None:
    """Round 2 P2: Tuple-wrapped messages and nested dicts inside tuples must be scrubbed."""
    anonymizer = create_bhookh_anonymizer()
    payload: dict[str, Any] = {
        "messages": [("user", "Email me at user@example.com")],
        "nested_tuple": ({"note": "Call +91 9876543210 or mail foo@bar.com"},),
    }

    scrubbed = anonymizer(payload)

    assert scrubbed["messages"] == [("user", "Email me at [EMAIL_REDACTED]")]
    assert scrubbed["nested_tuple"] == ({"note": "Call [PHONE_REDACTED] or mail [EMAIL_REDACTED]"},)
