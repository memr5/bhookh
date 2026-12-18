# Interface Contracts: Cart Links in Final Comparison

**Feature**: `005-comparison-cart-links`
**Date**: 2026-12-19

## 1. CLI Machine-Readable Output Contract (`bhookh compare --json`)

Each entry in `comparisons` includes `cart_url` under both `swiggy` and `zomato` quote objects.

### Schema Excerpt

```json
{
  "comparisons": [
    {
      "canonical_restaurant_name": "Meghana Foods",
      "branch_locality": "Koramangala",
      "swiggy": {
        "platform": "swiggy",
        "status": "available",
        "restaurant_name": "Meghana Foods",
        "cart_url": "https://www.swiggy.com/checkout",
        "cost": {
          "final_payable_inr": "348.00"
        }
      },
      "zomato": {
        "platform": "zomato",
        "status": "auth_required",
        "cart_url": null,
        "status_reason": "Run 'bhookh auth login zomato' to reconnect."
      }
    }
  ]
}
```

### Contract Guarantees

- `comparisons[i].swiggy.cart_url` and `comparisons[i].zomato.cart_url` are ALWAYS present keys in serialized JSON.
- Value is either a validated platform URL string or JSON `null`.
- Whenever `status != "available"`, `cart_url` is guaranteed to be `null`.
- Whenever `read_only_refusal` is non-null (`intent == "order_attempt"`), `comparisons` is `[]` and no cart links are emitted.

---

## 2. CLI Human-Readable Terminal Contract (`bhookh compare` & `bhookh chat`)

Directly below each restaurant's side-by-side Rich comparison table (after winner/savings and variant warnings), a **Cart Links** block is rendered for that restaurant.

### Rendering Rules per Platform

| Platform State | Rendered Output |
|----------------|-----------------|
| `status == AVAILABLE` and `cart_url` present (no missing items) | Clickable OSC-8 label (`Open Swiggy Food Cart` / `Open Zomato Cart`) + visible full raw URL |
| `status == AVAILABLE` and `cart_url` present (`missing_items` non-empty) | Clickable OSC-8 label + visible full raw URL + `(partial cart — some items unavailable)` note |
| `status == AVAILABLE` and `cart_url is None` | `No direct link returned — open the <Platform> app manually to check out.` |
| `status != AVAILABLE` | `Unavailable` (no URL displayed) |

### Example Terminal Layout (Illustrative)

```text
Cheaper on Swiggy Food: save ₹22.00

Cart Links (Manual Checkout)
• Swiggy Food: Open Swiggy Food Cart — https://www.swiggy.com/checkout
• Zomato: Open Zomato Cart — https://www.zomato.com/cart
```

When one platform is unavailable:

```text
Cart Links (Manual Checkout)
• Swiggy Food: Open Swiggy Food Cart — https://www.swiggy.com/checkout
• Zomato: Unavailable
```

When a platform is available without a direct link:

```text
Cart Links (Manual Checkout)
• Swiggy Food: No direct link returned — open the Swiggy Food app manually to check out.
• Zomato: Open Zomato Cart — https://www.zomato.com/cart
```

---

## 3. Platform Worker Prompt Contract (`src/bhookh/agent/nodes.py`)

The `_PLATFORM_WORKER_SYSTEM_PROMPT` instructs each platform worker to:

1. Extract any direct cart/checkout URL returned by the platform's MCP cart tools into `cart_url`.
2. Leave `cart_url` as `null` if no URL is returned by the MCP tools — never fabricate or guess URLs.
3. Never attempt to invoke blocked order-placement, checkout-submission, or payment tools.
