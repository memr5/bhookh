"""Offline contract tests for the streamlined Phase 1 UI & Bowl Smile brand identity."""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parents[2] / "src" / "bhookh" / "web" / "static"


def _read_static(name: str) -> str:
    return (STATIC_DIR / name).read_text(encoding="utf-8")


def _png_dimensions(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} is not a valid PNG"
    ihdr_len = struct.unpack(">I", data[8:12])[0]
    assert ihdr_len == 13
    assert data[12:16] == b"IHDR"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def test_phase1_html_omits_welcome_page_and_filter_bar() -> None:
    html = _read_static("index.html")
    for forbidden_id in (
        'id="welcome-state"',
        'id="chip-veg"',
        'id="chip-budget"',
        'id="chip-fast"',
        'id="budget-panel"',
    ):
        assert forbidden_id not in html, f"Phase 1 must omit {forbidden_id}"


def test_phase1_html_includes_bowl_smile_brand_and_required_structure() -> None:
    html = _read_static("index.html")
    assert 'rel="icon"' in html
    assert "data:image/svg+xml" in html
    assert 'media="(prefers-color-scheme: light)"' in html
    assert 'media="(prefers-color-scheme: dark)"' in html
    assert 'class="site-header"' in html
    assert "bowl-smile" in html

    for required_id in (
        'id="offline-banner"',
        'id="address-trigger"',
        'id="search-form"',
        'id="query-input"',
        'id="query-clear"',
        'id="search-submit"',
        'id="zero-auth-notice"',
        'id="recent-section"',
        'id="address-mismatch-banner"',
        'id="sort-bar"',
        'id="progress-section"',
        'id="cancel-compare"',
        'id="skeleton-section"',
        'id="results-section"',
        'id="verdict-dock"',
        'id="toast-region"',
        'id="sr-announcer"',
        'id="bill-sheet"',
        'id="address-sheet"',
    ):
        assert required_id in html, f"Missing required element {required_id}"


def test_manifest_and_bowl_smile_png_icons() -> None:
    manifest = json.loads(_read_static("manifest.webmanifest"))
    assert manifest["name"] == "Bhookh"
    assert manifest["short_name"] == "Bhookh"
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/"
    assert manifest["theme_color"].upper() == "#FAF6F0"
    assert manifest["background_color"].upper() == "#FAF6F0"

    assert _png_dimensions(STATIC_DIR / "icons" / "icon-192.png") == (192, 192)
    assert _png_dimensions(STATIC_DIR / "icons" / "icon-512.png") == (512, 512)
    assert _png_dimensions(STATIC_DIR / "icons" / "apple-touch-icon.png") == (180, 180)


def test_service_worker_bumps_cache_and_keeps_api_network_only() -> None:
    sw = _read_static("sw.js")
    assert 'CACHE_NAME = "bhookh-shell-v6"' in sw
    assert "bhookh-shell-v5" not in sw
    assert "bhookh-shell-v4" not in sw
    assert "bhookh-shell-v3" not in sw
    assert "bhookh-shell-v2" not in sw
    assert "bhookh-shell-v1" not in sw
    assert 'url.pathname.startsWith("/api/")' in sw


def test_app_js_exports_format_inr_and_enforces_security_contracts() -> None:
    js = _read_static("app.js")
    assert re.search(r"export\s+function\s+formatINR\s*\(", js)
    assert "innerHTML" not in js
    assert "outerHTML" not in js
    assert "document.write" not in js
    assert "OFFICIAL_HOSTS" not in js
    assert "safeCartUrl" in js


def _extract_js_function_body(js: str, name: str) -> str:
    """Extract the body of a top-level JS function by brace matching."""
    match = re.search(rf"(?:export\s+)?function\s+{re.escape(name)}\s*\([^)]*\)\s*\{{", js)
    assert match is not None, f"Function {name}() not found in app.js"
    start = match.end() - 1
    depth = 0
    for idx in range(start, len(js)):
        if js[idx] == "{":
            depth += 1
        elif js[idx] == "}":
            depth -= 1
            if depth == 0:
                return js[start : idx + 1]
    msg = f"Unclosed brace for function {name}()"
    raise AssertionError(msg)


def _eval_safe_cart_url_py(raw: object) -> str | None:
    """Mirror simplified https://-only safeCartUrl() rule from app.js."""
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    return cleaned if cleaned.startswith("https://") else None


def test_safe_cart_url_https_prefix_only_contract() -> None:
    js = _read_static("app.js")
    fn_body = _extract_js_function_body(js, "safeCartUrl")

    # Enforce the single https://-prefix rule only
    assert ".trim()" in fn_body
    assert 'startsWith("https://")' in fn_body

    # Explicitly verify removed checks are absent from safeCartUrl()
    for forbidden in (
        "OFFICIAL_HOSTS",
        "new URL(",
        "hostname",
        "endsWith",
        "schemeMatch",
        r"/\s/",
        "swiggy:",
        "zomato:",
    ):
        assert forbidden not in fn_body, f"safeCartUrl() must not contain {forbidden!r}"

    # Verify contract vectors (arbitrary https:// allowed; non-https:// rejected)
    vectors: list[tuple[object, str | None]] = [
        ("https://www.swiggy.com/checkout", "https://www.swiggy.com/checkout"),
        ("  https://partner.example.com/cart?id=1  ", "https://partner.example.com/cart?id=1"),
        ("https://swiggy.onelink.me/abc123?pid=web", "https://swiggy.onelink.me/abc123?pid=web"),
        ("https://arbitrary-host.example/foo bar", "https://arbitrary-host.example/foo bar"),
        (None, None),
        (123, None),
        ("", None),
        ("   ", None),
        ("http://www.swiggy.com/checkout", None),
        ("HTTPS://www.swiggy.com/checkout", None),
        ("swiggy://cart?id=123", None),
        ("zomato://cart?id=123", None),
        ("javascript:alert(1)", None),
        ("data:text/html,<script>alert(1)</script>", None),
    ]
    for raw, expected in vectors:
        assert _eval_safe_cart_url_py(raw) == expected, f"Unexpected result for {raw!r}"


def test_single_clickable_cart_button_and_checkout_surface_consistency() -> None:
    js = _read_static("app.js")

    # All four checkout surfaces must route through safeCartUrl() and check availability
    card_body = _extract_js_function_body(js, "renderPlatformQuote")
    receipt_body = _extract_js_function_body(js, "openReceipt")
    dock_body = _extract_js_function_body(js, "updateVerdictDock")
    share_body = _extract_js_function_body(js, "buildShareSummary")

    for name, body in (
        ("renderPlatformQuote", card_body),
        ("openReceipt", receipt_body),
        ("updateVerdictDock", dock_body),
        ("buildShareSummary", share_body),
    ):
        assert "safeCartUrl(" in body, f"{name}() must validate cart_url via safeCartUrl()"
        assert 'status === "available"' in body or 'status !== "available"' in body, (
            f"{name}() must guard cart_url on status availability"
        )

    # Single clickable button contract on comparison card (no copy-link button or raw URL text)
    assert "Open ${displayName} cart" in card_body
    assert 'target: "_blank"' in card_body
    assert 'rel: "noopener noreferrer"' in card_body
    assert "Copy link" not in card_body
    assert "copy-link" not in card_body
    assert "Cart link unavailable" in card_body
    assert '"Unavailable"' in card_body
    # Partial-cart warning preserved alongside valid link
    assert "q.missing_items?.length" in card_body
    assert card_body.index("q.missing_items?.length") < card_body.index("safeCartUrl(")

    # Receipt drawer footer contract
    assert "Open ${label}" in receipt_body
    assert "${label} unavailable" in receipt_body

    # Sticky verdict dock contract (clears stale href when link unavailable)
    assert "Open ${winName}" in dock_body
    assert 'removeAttribute("href")' in dock_body


def test_app_js_supports_live_race_receipt_sorting_and_accounts() -> None:
    html = _read_static("index.html")
    js = _read_static("app.js")
    combined = html + "\n" + js
    # US1 sorting & share
    for sort_label in ("Biggest savings", "Lowest total", "Fastest ETA"):
        assert sort_label in html
    assert "Share" in js

    # US2 order-independent Live Race terminal status labels
    for status_label in (
        "Cart ready",
        "Not listed",
        "Closed now",
        "Out of stock",
        "Sign in needed",
        "Temp error",
    ):
        assert status_label in js

    # US3 Itemized Receipt reconciliation rows
    for row_label in (
        "Items",
        "Packaging",
        "Delivery",
        "Surge / Rain",
        "GST & platform fee",
        "Other charges",
        "Coupon",
        "Discount / Waiver",
        "Rounding",
        "Unexplained adjustment",
        "To pay",
    ):
        assert row_label in js

    for field in (
        "other_charges_inr",
        "other_discount_inr",
        "other_discount_label",
        "rounding_adjustment_inr",
        "reconciliation_diff_inr",
    ):
        assert field in js

    # US4 Delivery & Accounts status check ("Align both" removed in 014-address-identity)
    assert "Align both" not in js
    assert "Check status" in combined


def test_address_identity_html_contract() -> None:
    """Verify #address-sheet and #clarification-card markup for 014-address-identity."""
    html = _read_static("index.html")

    # Removed broken "Align both" card and single shared default button
    assert 'id="sheet-align-card"' not in html
    assert 'id="use-default-address"' not in html

    # Done footer button so users can pair Swiggy & Zomato in one sheet visit
    assert 'id="address-sheet-done"' in html
    assert 'data-close-sheet="address-sheet"' in html

    # Custom address form helper text mentions badges
    assert "badge" in html.lower()
    assert "shantiniketan-4k" in html

    # Interactive ambiguity candidate picker mount inside #clarification-card
    assert 'id="clarification-candidates"' in html


def test_address_identity_js_storage_and_selection_contract() -> None:
    """Verify v2 storage, strict address_id matching, mutually clear modes, and API payload."""
    js = _read_static("app.js")

    # Clean-break v2 storage key (no v1 key)
    assert '"bhookh.selected_addresses.v2"' in js
    assert "bhookh.selected_address.v1" not in js
    assert "sheet-align-card" not in js

    # Per-platform radio groups and strict address_id matching
    status_body = _extract_js_function_body(js, "renderStatus")
    assert 'role: "radiogroup"' in status_body
    assert 'role: "radio"' in status_body
    assert '"aria-checked"' in status_body
    assert "a.address_id" in status_body
    assert "has_native_id === false" in status_body or "has_native_id !== false" in status_body
    assert "address-badge" in status_body
    # Clicking a saved address or platform default must NOT close the sheet and must restore radio focus
    assert "closeDialogs()" not in status_body
    assert "activeRadio.focus()" in status_body

    # Submitting custom selector clears explicit swiggy/zomato IDs and sets hint
    init_body = _extract_js_function_body(js, "init")
    assert "swiggy: null" in init_body
    assert "zomato: null" in init_body
    assert "hint:" in init_body

    # Header pill lookup strictly by (platform, address_id)
    header_body = _extract_js_function_body(js, "updateHeaderAddress")
    assert "Custom:" in header_body
    assert "Platform default" in header_body
    assert "Swiggy:" in header_body
    assert "Zomato:" in header_body

    # POST /api/compare payload uses addresses {swiggy, zomato} + address_hint and runKey includes state.addresses
    compare_body = _extract_js_function_body(js, "runComparison")
    assert "JSON.stringify(state.addresses)" in compare_body
    assert "addresses:" in compare_body
    assert "address_hint:" in compare_body
    assert "\n        address:" not in compare_body


def test_address_identity_results_warnings_and_ambiguity_picker_contract() -> None:
    """Verify two-platform resolved bar, surfaced warnings, mismatch suppression, and ambiguity picker."""
    js = _read_static("app.js")

    # Clean break: resolved_address_label is removed
    assert "resolved_address_label" not in js

    # Two-platform resolved bar with badges, default marker, and inline warnings
    results_body = _extract_js_function_body(js, "renderResults")
    assert "resolved_addresses" in results_body
    assert "ambiguous_addresses" in results_body

    resolved_body = _extract_js_function_body(js, "renderResolvedAddressBar")
    assert "used_default" in resolved_body
    assert "warning" in resolved_body
    assert "badge" in resolved_body

    # Mismatch banner suppressed when both platforms have explicit IDs
    mismatch_body = _extract_js_function_body(js, "detectAddressMismatch")
    assert "state.addresses.swiggy && state.addresses.zomato" in mismatch_body

    # Interactive ambiguity candidate picker inside #clarification-card
    picker_body = _extract_js_function_body(js, "renderAmbiguousCandidates")
    assert "clarification-candidates" in picker_body
    assert "address_id" in picker_body
    assert "hint: null" in picker_body
    assert "has_native_id" in picker_body
    assert "runComparison(" in picker_body


def test_address_identity_css_contract() -> None:
    """Verify styles for badge pills, radio groups, resolution warnings, and ambiguity cards."""
    css = _read_static("styles.css")
    assert ".align-card" not in css
    for selector in (
        ".address-badge",
        ".address-platform-group",
        ".address-option.is-disabled",
        ".resolved-address-warning",
        ".clarification-candidates",
        ".ambiguity-candidate-btn",
    ):
        assert selector in css, f"Missing CSS selector {selector}"


def test_styles_css_themes_accessibility_and_toast_z_index() -> None:
    css = _read_static("styles.css")
    assert "prefers-color-scheme: dark" in css
    assert "prefers-reduced-motion: reduce" in css
    assert "prefers-reduced-transparency: reduce" in css
    assert "forced-colors: active" in css
    assert "--brand-bowl" in css
    assert "--brand-steam" in css

    # Toast region must stack strictly above modal dialogs
    dialog_match = re.search(r"\.dialog-sheet[^{]*\{[^}]*z-index\s*:\s*(\d+)", css)
    toast_match = re.search(r"\.toast-region[^{]*\{[^}]*z-index\s*:\s*(\d+)", css)
    assert dialog_match is not None, "Missing .dialog-sheet z-index"
    assert toast_match is not None, "Missing .toast-region z-index"
    assert int(toast_match.group(1)) > int(dialog_match.group(1))


def test_observability_feedback_bar_html_and_css_contract() -> None:
    """Verify hidden-by-default accessible #feedback-bar directly above #disclaimer-box."""
    html = _read_static("index.html")
    css = _read_static("styles.css")

    assert 'id="feedback-bar"' in html
    assert 'id="feedback-thumb-up"' in html
    assert 'id="feedback-thumb-down"' in html
    assert 'id="feedback-comment"' in html
    assert 'maxlength="500"' in html
    assert 'id="feedback-submit"' in html
    assert 'id="feedback-status"' in html

    # #feedback-bar MUST start hidden and sit after #results-section and directly above #disclaimer-box
    feedback_idx = html.index('id="feedback-bar"')
    results_idx = html.index('id="results-section"')
    disclaimer_idx = html.index('id="disclaimer-box"')
    assert results_idx < feedback_idx < disclaimer_idx
    feedback_tag = html[html.rfind("<", 0, feedback_idx) : html.find(">", feedback_idx) + 1]
    assert "hidden" in feedback_tag

    for selector in (
        ".feedback-bar",
        ".feedback-thumb",
        ".feedback-thumb.is-selected",
        ".feedback-status",
    ):
        assert selector in css, f"Missing CSS selector {selector}"


def test_observability_tab_session_id_and_feedback_state_machine_js_contract() -> None:
    """Verify per-tab sessionStorage UUID and feedback UI state machine in app.js."""
    js = _read_static("app.js")

    assert '"bhookh_tab_session_id"' in js
    assert "sessionStorage" in js
    assert "crypto.randomUUID" in js

    compare_body = _extract_js_function_body(js, "runComparison")
    assert "session_id:" in compare_body

    assert "lastTraceId" in js
    assert "feedbackSubmittedFor" in js
    assert '"/api/feedback"' in js
    assert "Thanks for your feedback!" in js
