# Data Model: Swiggy Structured Content Normalization

**Feature**: `009-fix-swiggy-addon-handling` | **Date**: 2026-12-21

Internal Pydantic v2 boundary models in `src/bhookh/mcp/client.py` (`extra="ignore"`, `populate_by_name=True`).

## Entities

### `_AddonGroupConstraint`

| Field | Type | Default | Source Alias | Notes |
|-------|------|---------|--------------|-------|
| `group_id` | `str` | required | `groupId` | Identifier passed as `group_id` in `update_food_cart` |
| `group_name` | `str` | required | `groupName` | Display name (e.g., `"Choice Of Bread 15cm"`) |
| `min_addons` | `int \| None` | `None` | `minAddons` | `>= 1` indicates `[REQUIRED]` |
| `max_addons` | `int \| None` | `None` | `maxAddons` | `None` formatted as `unlimited` |

### `_MenuItemCustomization`

| Field | Type | Default | Source Alias | Notes |
|-------|------|---------|--------------|-------|
| `menu_item_id` | `str` | required | `menu_item_id` | Menu item ID |
| `name` | `str` | `""` | `name` | Display name |
| `in_stock` | `int \| None` | `None` | `inStock` | `1` = in stock; `0` = out of stock |
| `addons` | `list[_AddonGroupConstraint]` | `[]` | `addons` | Customization groups |

### `_CartErrorPayload`

| Field | Type | Default | Source Alias | Notes |
|-------|------|---------|--------------|-------|
| `status_code` | `int \| None` | `None` | `statusCode` | `0` = success; non-zero = failure |
| `successful` | `bool \| None` | `None` | `successful` | `False` = failure |
| `error_codes` | `list[str]` | `[]` | `errorCodes` | Non-empty = failure (e.g., `["INVALID_ADDON"]`) |
| `status_message` | `str \| None` | `None` | `statusMessage` | Diagnostic message |
| `title_message` | `str \| None` | `None` | `titleMessage` | User-facing error title |

**`is_failure`**: `successful is False or (status_code is not None and status_code != 0) or bool(error_codes)`.

## Existing Models (Unchanged)

No changes to `src/bhookh/models/comparison.py`.
