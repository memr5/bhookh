# Contract: Web HTTP & SSE API

**Feature**: `014-address-identity` | **Date**: 2026-12-23

## 1. `GET /api/status` & `POST /api/status/refresh`

Each `PlatformStatusSummary.addresses[]` item serializes `DeliveryLocation` with the new `badge` and `has_native_id` fields:

```json
{
  "platform": "swiggy",
  "address_id": "987654321",
  "label": "Friends and Family",
  "formatted_address": "Flat 402, Prestige Shantiniketan, Whitefield, Bengaluru 560048",
  "building_or_society": "Prestige Shantiniketan",
  "display_name": "Friends and Family — Prestige Shantiniketan",
  "badge": "shantiniketan-4k",
  "has_native_id": true,
  "is_default": true
}
```

- Every address in a platform's list has a unique `badge` and unique `display_name`.
- No secrets, tokens, or internal MCP URLs are returned.

## 2. `POST /api/compare` (Clean Break)

### Request Body (`CompareRequest`)

```json
{
  "query": "Chicken Biryani from Meghana Foods",
  "addresses": {
    "swiggy": "987654321",
    "zomato": null
  },
  "address_hint": null,
  "prior_context": null,
  "filters": {
    "dietary": "any",
    "max_budget_inr": null,
    "fast_delivery": false
  }
}
```

- Legacy `address` field is removed (clean break).
- Blank strings in `addresses.swiggy`, `addresses.zomato`, or `address_hint` are normalized to `null`.
- Precedence per platform: `addresses.<platform>` > `address_hint` > in-query `parsed_query.address_hint` > platform default.

### SSE `result` Frame (`ComparisonResult`)

```json
{
  "event": "result",
  "stage": "completed",
  "message": "Comparison ready.",
  "retryable": false,
  "result": {
    "query": { "...": "..." },
    "resolved_addresses": {
      "swiggy": {
        "platform": "swiggy",
        "address_id": "987654321",
        "badge": "shantiniketan-4k",
        "label": "Friends and Family",
        "display_name": "Friends and Family — Prestige Shantiniketan",
        "formatted_address": "Flat 402, Prestige Shantiniketan, Whitefield, Bengaluru 560048",
        "used_default": false,
        "warning": null
      },
      "zomato": {
        "platform": "zomato",
        "address_id": "zm-55512",
        "badge": "belmondo-7m",
        "label": "Home",
        "display_name": "Home — Lodha Belmondo",
        "formatted_address": "Tower 3, Lodha Belmondo, Pune",
        "used_default": true,
        "warning": "Address 'Prestige Shantiniketan' not found; fell back to 'Home — Lodha Belmondo' (belmondo-7m)."
      }
    },
    "ambiguous_addresses": {},
    "comparisons": [],
    "clarification_needed": false,
    "clarification_question": null,
    "read_only_refusal": null,
    "partial_availability_notices": [],
    "disclaimer": "..."
  }
}
```

### SSE `result` Frame on Ambiguous Hint

When one or both platforms have 2+ matching addresses:
- `clarification_needed`: `true`
- `clarification_question`: Human-readable prompt listing matching badges and display names
- `ambiguous_addresses`: `{ "swiggy": [ DeliveryLocation, ... ] }` (structured candidates for interactive one-click UI recovery)
- `comparisons`: `[]`

### SSE `result` Frame on Stale Explicit ID

When `addresses.<platform>` no longer exists in that platform's saved addresses:
- That platform does NOT silently fall back to default.
- `clarification_needed`: `true`
- `clarification_question`: Includes `"Swiggy Food: Saved Swiggy Food address '<id>' no longer exists — please reselect."` (or Zomato equivalent).
