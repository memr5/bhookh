"""Unit tests for shared MCP exception unwrapping and HTTP 429/401 classification helpers."""

from __future__ import annotations

import httpx

from bhookh.auth.models import Platform
from bhookh.auth.provider import AuthRequiredError
from bhookh.mcp.errors import (
    format_leaf_errors,
    format_rate_limit_message,
    is_rate_limit_error,
    is_unauthorized_error,
    unwrap_exception_leaves,
)


def _http_status_error(
    status_code: int, url: str = "https://mcp.swiggy.com/food"
) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", url)
    resp = httpx.Response(status_code, request=req)
    return httpx.HTTPStatusError(f"HTTP {status_code}", request=req, response=resp)


def test_unwrap_exception_leaves_flattens_nested_groups() -> None:
    leaf_a = ValueError("first")
    leaf_b = RuntimeError("second")
    nested = BaseExceptionGroup(
        "outer",
        [
            ExceptionGroup("inner", [leaf_a]),
            leaf_b,
        ],
    )
    assert unwrap_exception_leaves(nested) == [leaf_a, leaf_b]
    assert unwrap_exception_leaves(leaf_a) == [leaf_a]


def test_is_rate_limit_error_detects_429_only() -> None:
    assert is_rate_limit_error([_http_status_error(429)]) is True
    assert is_rate_limit_error([_http_status_error(401)]) is False
    assert is_rate_limit_error([_http_status_error(503)]) is False
    assert is_rate_limit_error([RuntimeError("429")]) is False


def test_is_unauthorized_error_detects_auth_required_401_and_markers() -> None:
    assert is_unauthorized_error([AuthRequiredError("missing token")]) is True
    assert is_unauthorized_error([_http_status_error(401)]) is True
    assert is_unauthorized_error([RuntimeError("Token expired on server")]) is True
    assert is_unauthorized_error([RuntimeError("HTTP 401 unauthorized")]) is True
    assert is_unauthorized_error([_http_status_error(429)]) is False
    assert is_unauthorized_error([RuntimeError("connection reset")]) is False


def test_format_rate_limit_message_and_leaf_errors() -> None:
    sw_msg = format_rate_limit_message(Platform.SWIGGY)
    assert "Swiggy Food" in sw_msg
    assert "429" in sw_msg
    assert "wait" in sw_msg.lower()

    zm_msg = format_rate_limit_message(Platform.ZOMATO)
    assert "Zomato" in zm_msg
    assert "429" in zm_msg

    leaves = [RuntimeError("timeout"), RuntimeError("timeout"), ValueError("")]
    formatted = format_leaf_errors(leaves)
    assert formatted == "timeout; ValueError"
