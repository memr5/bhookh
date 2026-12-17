"""Deterministic deny-first MCP tool safety policy for Phase 1 read-only enforcement."""

from __future__ import annotations

from fnmatch import fnmatch

from bhookh.auth.models import Platform

# Deny-first glob patterns applied to lowercased MCP tool names.
# Any match is unconditionally blocked from exposure to LLM agents.
BLOCKED_TOOL_PATTERNS: tuple[str, ...] = (
    # Order placement, checkout submission, payment, UPI, cancellation
    "place_food_order",
    "*place_order*",
    "*place_*order*",
    "*create_order*",
    "*submit_order*",
    "*confirm_order*",
    "*cancel_order*",
    "*checkout*",
    "*pay*",
    "*payment*",
    "*upi*",
    # Address creation/deletion/mutation
    "create_address",
    "delete_address",
    "*add_address*",
    "*remove_address*",
    "*update_address*",
    "*edit_address*",
    # Account / profile mutation
    "*logout*",
    "*delete_account*",
)

# Explicit allow patterns for Phase 1 discovery and cart-based landed-cost calculation.
ALLOWED_TOOL_PATTERNS: tuple[str, ...] = (
    # Discovery / read-only tools
    "*address*",
    "*search*",
    "*restaurant*",
    "*menu*",
    "*dish*",
    "*item*",
    "*coupon*",
    "*offer*",
    "*promo*",
    "*category*",
    "*cuisine*",
    "*detail*",
    "*info*",
    # Cart-composition tools needed for live GST, packaging, surge, and coupon calculation
    "*cart*",
)


def is_tool_allowed(platform: Platform, tool_name: str) -> bool:
    """Check whether an MCP tool is permitted under the Phase 1 read-only safety policy.

    Applies a deny-first check: any tool matching ``BLOCKED_TOOL_PATTERNS`` is
    unconditionally rejected before checking ``ALLOWED_TOOL_PATTERNS``.

    Args:
        platform: Platform that exposed the MCP tool (kept for platform-specific extensibility).
        tool_name: Raw MCP tool name reported by the server.

    Returns:
        ``True`` if the tool is safe to expose to the comparator agent, ``False`` otherwise.
    """
    _ = platform
    normalized = tool_name.strip().lower()
    if not normalized:
        return False

    for pattern in BLOCKED_TOOL_PATTERNS:
        if fnmatch(normalized, pattern):
            return False

    return any(fnmatch(normalized, pattern) for pattern in ALLOWED_TOOL_PATTERNS)
