# HTTP & SSE Interface Contract

**Feature**: `007-price-comparison-pwa`
**Base URL**: `http://127.0.0.1:8000` (default; configurable via `bhookh serve --host --port`)
**Cache Policy**: All `/api/*` responses include `Cache-Control: no-store`.
**Security**: Zero OAuth tokens, refresh tokens, client secrets, or LLM API keys are ever returned in any response body, header, or SSE frame.

## Endpoints

### 1. `GET /api/health`

Lightweight liveness probe. Performs zero MCP or LLM calls.

**Response `200 OK`**:
```json
{
  "status": "ok"
}
```

---

### 2. `GET /api/status`

Returns connection status and saved delivery addresses for Swiggy Food and Zomato from the in-memory `SessionStatusCache`. Performs a single live fetch lazily on the first call if the cache is empty; subsequent calls return the cached snapshot (`cached: true`) with zero upstream MCP calls.

**Response `200 OK`**:
```json
{
  "platforms": [
    {
      "platform": "swiggy",
      "display_name": "Swiggy Food",
      "status": "connected",
      "expires_at": "2026-12-20T12:00:00Z",
      "saved_addresses_count": 2,
      "addresses": [
        {
          "platform": "swiggy",
          "address_id": "addr-1",
          "label": "Home",
          "formatted_address": "Prestige Shantiniketan, Whitefield",
          "building_or_society": "Prestige Shantiniketan",
          "display_name": "Home — Prestige Shantiniketan",
          "is_default": true
        }
      ],
      "detail": "Verified via `get_addresses`.",
      "login_command": null
    },
    {
      "platform": "zomato",
      "display_name": "Zomato",
      "status": "not_configured",
      "expires_at": null,
      "saved_addresses_count": null,
      "addresses": [],
      "detail": "Not authenticated yet.",
      "login_command": "bhookh auth login zomato"
    }
  ],
  "any_connected": true,
  "cached": true,
  "last_refreshed_at": "2026-12-20T10:00:00Z",
  "refresh_warning": null
}
```

---

### 3. `POST /api/status/refresh`

Forces a live refresh of Swiggy Food and Zomato auth status and saved delivery addresses, updating `SessionStatusCache`.

- No request body required.
- If a platform returns a rate-limit or network error, the response still succeeds (`200 OK`) with that platform's diagnostic message in `detail` and/or `refresh_warning` populated.

**Response `200 OK`**: Same `StatusResponse` schema as `GET /api/status`, with `cached: false`.

---

### 4. `POST /api/compare`

Executes a read-only cross-platform price comparison and streams real-time progress events as Server-Sent Events (`text/event-stream`).

**Request body (`application/json`)**:
```json
{
  "query": "Chicken Biryani from Meghana Foods",
  "address": "Home",
  "prior_context": null,
  "filters": {
    "dietary": "any",
    "max_budget_inr": null,
    "fast_delivery": false
  }
}
```

**Validation errors (`422 Unprocessable Entity`)**:
- Missing/empty/whitespace-only `query`.
- Invalid `filters.dietary` value.
- Non-positive `filters.max_budget_inr`.

**Success response (`200 OK`, `Content-Type: text/event-stream`)**:

Each SSE frame uses standard `event:` + `data:` format where `data:` is a JSON-encoded `CompareProgressEvent`.

Example stream (happy path):

```text
event: progress
data: {"event":"progress","stage":"parsing","message":"Understanding your craving and filters…","platform":null,"platform_status":null,"result":null,"retryable":true}

event: progress
data: {"event":"progress","stage":"checking_swiggy","message":"Checking Swiggy Food prices and coupons…","platform":"swiggy","platform_status":null,"result":null,"retryable":true}

event: progress
data: {"event":"progress","stage":"checking_zomato","message":"Checking Zomato prices and coupons…","platform":"zomato","platform_status":null,"result":null,"retryable":true}

event: progress
data: {"event":"progress","stage":"synthesizing","message":"Comparing landed totals and variant matches…","platform":null,"platform_status":null,"result":null,"retryable":true}

event: result
data: {"event":"result","stage":"completed","message":"Comparison ready.","platform":null,"platform_status":null,"result":{...ComparisonResult JSON with exact Decimal strings...},"retryable":false}
```

Example stream (`ORDER_ATTEMPT` short-circuit):
- Emits `parsing` → `synthesizing` → `result` (with `result.read_only_refusal` populated; skips `checking_swiggy` / `checking_zomato`).

Example stream (runtime failure):
```text
event: error
data: {"event":"error","stage":"error","message":"Comparison failed: <sanitized message>","platform":null,"platform_status":null,"result":null,"retryable":true}
```

---

### 5. Static PWA Assets

| Route | Content-Type | Cache-Control |
|---|---|---|
| `GET /` | `text/html; charset=utf-8` | `no-cache` |
| `GET /styles.css` | `text/css; charset=utf-8` | `public, max-age=3600` |
| `GET /app.js` | `text/javascript; charset=utf-8` | `public, max-age=3600` |
| `GET /manifest.webmanifest` | `application/manifest+json` | `public, max-age=3600` |
| `GET /sw.js` | `text/javascript; charset=utf-8` | `no-cache` |
| `GET /icons/*` | `image/png` | `public, max-age=86400` |
