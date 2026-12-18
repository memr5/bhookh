"""Shared MCP exception unwrapping and HTTP 429/401 classification helpers."""

from __future__ import annotations

from collections.abc import Sequence

import httpx

from bhookh.auth.models import Platform
from bhookh.auth.provider import AuthRequiredError

_PLATFORM_LABELS: dict[Platform, str] = {
    Platform.SWIGGY: "Swiggy Food",
    Platform.ZOMATO: "Zomato",
}


def unwrap_exception_leaves(exc: BaseException) -> list[BaseException]:
    """Recursively flatten a ``BaseExceptionGroup`` into its leaf exceptions.

    Args:
        exc: Raised exception or exception group.

    Returns:
        Flat list of leaf exceptions in traversal order.
    """
    if isinstance(exc, BaseExceptionGroup):
        leaves: list[BaseException] = []
        for sub in exc.exceptions:
            leaves.extend(unwrap_exception_leaves(sub))
        return leaves
    return [exc]


def is_rate_limit_error(leaves: Sequence[BaseException]) -> bool:
    """Check whether any leaf exception represents an HTTP 429 rate-limit error.

    Args:
        leaves: Unwrapped leaf exceptions.

    Returns:
        ``True`` if any leaf is an ``httpx.HTTPStatusError`` with status ``429``.
    """
    return any(
        isinstance(leaf, httpx.HTTPStatusError) and leaf.response.status_code == 429
        for leaf in leaves
    )


def is_unauthorized_error(leaves: Sequence[BaseException]) -> bool:
    """Check whether any leaf exception indicates an expired or unauthorized session.

    Args:
        leaves: Unwrapped leaf exceptions.

    Returns:
        ``True`` if any leaf is ``AuthRequiredError``, ``HTTPStatusError(401)``,
        or carries an explicit unauthorized/expired-token error message.
    """
    for leaf in leaves:
        if isinstance(leaf, AuthRequiredError):
            return True
        if isinstance(leaf, httpx.HTTPStatusError) and leaf.response.status_code == 401:
            return True
        # Protocol-level MCP auth errors sometimes arrive as generic RuntimeError strings.
        err_text = str(leaf).lower()
        if "401" in err_text or "unauthorized" in err_text or "token expired" in err_text:
            return True
    return False


def format_rate_limit_message(platform: Platform) -> str:
    """Build a user-facing message for an HTTP 429 rate-limit response from a platform MCP.

    Args:
        platform: Platform that returned HTTP 429.

    Returns:
        Actionable human-readable rate-limit message.
    """
    display = _PLATFORM_LABELS.get(platform, platform.value.title())
    return (
        f"Rate limited by {display} MCP (HTTP 429 Too Many Requests). "
        "Wait a minute and retry (or switch networks if on a shared VPN/IP)."
    )


def format_leaf_errors(leaves: Sequence[BaseException]) -> str:
    """Join deduplicated leaf exception messages into a concise summary string.

    Args:
        leaves: Unwrapped leaf exceptions.

    Returns:
        Semicolon-separated unique error descriptions.
    """
    return "; ".join(dict.fromkeys(str(leaf) or type(leaf).__name__ for leaf in leaves))
