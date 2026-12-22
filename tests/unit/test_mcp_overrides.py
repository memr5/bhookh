"""Unit tests for packaged MCP tool override config and validation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from bhookh.mcp.overrides import (
    PlatformToolOverrides,
    ToolOverridesConfig,
    _load_default_tool_overrides,
    _read_overrides_file,
    load_tool_overrides,
)


def test_load_tool_overrides_loads_and_caches_packaged_default() -> None:
    _load_default_tool_overrides.cache_clear()
    first = load_tool_overrides()
    second = load_tool_overrides()

    assert first is second
    assert isinstance(first, ToolOverridesConfig)
    assert set(first.swiggy.excluded_tools) == {
        "get_addresses",
        "get_food_order_details",
        "flush_food_cart",
    }
    assert set(first.zomato.excluded_tools) == {
        "get_saved_addresses_for_user",
        "get_order_tracking_info",
    }
    assert "search_menu" in first.swiggy.descriptions
    assert "apply_food_coupon" in first.swiggy.descriptions
    assert "create_cart" in first.zomato.descriptions


def test_load_tool_overrides_explicit_path_bypasses_cache(tmp_path: Path) -> None:
    path = tmp_path / "overrides.json"
    path.write_text(
        json.dumps(
            {
                "swiggy": {
                    "excluded_tools": [" get_addresses "],
                    "descriptions": {" search_menu ": "  Concise menu search.  "},
                },
                "zomato": {},
            }
        ),
        encoding="utf-8",
    )

    loaded = _read_overrides_file(path)
    loaded_again = _read_overrides_file(path)

    assert loaded is not loaded_again
    assert loaded.swiggy.excluded_tools == ("get_addresses",)
    assert loaded.swiggy.descriptions == {"search_menu": "Concise menu search."}
    assert loaded.zomato.excluded_tools == ()
    assert loaded.zomato.descriptions == {}


def test_tool_overrides_models_are_frozen() -> None:
    cfg = PlatformToolOverrides(excluded_tools=("get_addresses",), descriptions={"a": "b"})
    with pytest.raises(ValidationError):
        setattr(cfg, "excluded_tools", ())  # noqa: B010


def test_load_tool_overrides_rejects_extra_top_level_key(tmp_path: Path) -> None:
    path = tmp_path / "extra_top.json"
    path.write_text(
        json.dumps({"swiggy": {}, "zomato": {}, "uber_eats": {}}),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError):
        _read_overrides_file(path)


def test_load_tool_overrides_rejects_extra_platform_key_like_input_schema(tmp_path: Path) -> None:
    path = tmp_path / "extra_platform.json"
    path.write_text(
        json.dumps(
            {
                "swiggy": {
                    "excluded_tools": [],
                    "descriptions": {},
                    "inputSchema": {"type": "object"},
                },
                "zomato": {},
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError):
        _read_overrides_file(path)


@pytest.mark.parametrize(
    "payload",
    [
        {"swiggy": {"excluded_tools": ["   "]}, "zomato": {}},
        {"swiggy": {"excluded_tools": [""]}, "zomato": {}},
        {"swiggy": {"descriptions": {"   ": "valid desc"}}, "zomato": {}},
        {"swiggy": {"descriptions": {"search_menu": "   "}}, "zomato": {}},
    ],
)
def test_load_tool_overrides_rejects_blank_keys_or_values(
    tmp_path: Path, payload: dict[str, object]
) -> None:
    path = tmp_path / "blank.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValidationError):
        _read_overrides_file(path)


def test_load_tool_overrides_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        _read_overrides_file(tmp_path / "does_not_exist.json")


def test_load_tool_overrides_invalid_json_raises_value_error(tmp_path: Path) -> None:
    path = tmp_path / "invalid.json"
    path.write_text("{not valid json", encoding="utf-8")

    with pytest.raises(json.JSONDecodeError):
        _read_overrides_file(path)
