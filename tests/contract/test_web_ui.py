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
    assert 'CACHE_NAME = "bhookh-shell-v2"' in sw
    assert "bhookh-shell-v1" not in sw
    assert 'url.pathname.startsWith("/api/")' in sw


def test_app_js_exports_format_inr_and_enforces_security_contracts() -> None:
    js = _read_static("app.js")
    assert re.search(r"export\s+function\s+formatINR\s*\(", js)
    assert "innerHTML" not in js
    assert "outerHTML" not in js
    assert "document.write" not in js

    for domain in (
        "swiggy.com",
        "swiggy.onelink.me",
        "zomato.com",
        "zoma.to",
        "zomato.onelink.me",
    ):
        assert domain in js, f"Expected official cart host guard for {domain}"

    assert "safeCartUrl" in js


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

    # US4 Delivery & Accounts align action
    assert "Align both" in js
    assert "Check status" in combined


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
