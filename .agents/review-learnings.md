# bhookh Review Learnings (Compound Engineering Log)

A living, high-signal log of non-obvious defects and architectural lessons caught
during development and code reviews. Both implementers and pre-commit specialist
reviewers read this file so the same mistake is never repeated twice.

> **Curation Rule**: Keep entries concise (2–3 lines each). Only add recurring,
> non-obvious project pitfalls — never duplicate generic Python style or rules
> already enforced by `ruff` / `ty` / `pydoclint`.

---

## Core Invariants & Past Pitfalls

### 1. Monetary Math Must Always Use `Decimal` and Reconcile Across Layers
- **Context**: Cost breakdowns flow from MCP tool payloads -> `models/comparison.py` -> `cli/render.py` & `web/models.py` -> `web/static/app.js`.
- **Rule**: Never convert prices, fees, taxes, or discounts to `float`. Verify that itemized components reconcile cleanly with the displayed final payable total across model, CLI, and web UI.

### 2. Unwrap MCP `TaskGroup` / `ExceptionGroup` Errors at the Boundary
- **Context**: `anyio` / `mcp` Streamable HTTP clients wrap transport failures (including HTTP `429` rate limits) inside `ExceptionGroup` / `TaskGroup` errors.
- **Rule**: Unwrap exception groups cleanly in `src/bhookh/mcp/errors.py` so callers and users get actionable diagnostics without swallowing unexpected exceptions.

### 3. Surface Platform-Specific MCP Constraints (e.g., Swiggy Addons) Explicitly
- **Context**: Swiggy MCP responses can reject cart mutations due to required addon/variant selections or return partial cart states.
- **Rule**: Surface addon rules and cart errors explicitly via MCP interceptors/overrides rather than silently falling back or fabricating cart totals.

### 4. Isolate Tests From Developer `.env` and Local Token Stores
- **Context**: `bhookh` auto-loads `.env` from CWD and reads tokens from `~/.config/bhookh/tokens.json`.
- **Rule**: All automated tests must remain strictly offline-safe and isolated from local `.env` and token files (use fixtures / `tmp_path`, unless explicitly marked `use_real_dotenv`).

### 5. Construct Synthetic Secret-Shaped Fixtures Dynamically in Tests (2026-12-28)
- **Context**: Redaction tests in `tests/unit/test_observability_anonymizer.py` and `tests/unit/test_web_streaming.py` test scrubbing of provider-formatted tokens (`lsv2_pt_*`, `AIza*`, `sk-*`).
- **Rule**: Never hardcode single string literals matching real provider token regexes (e.g., `lsv2_pt_<32 hex>_<10 hex>`, `AIza...`); assemble synthetic test tokens via string concatenation (e.g., `"lsv2_pt_" + "0" * 32 + "_" + "0" * 10`) so GitHub Secret Scanning does not raise false-positive alerts.

---

## Entry Template
```markdown
### <Short Rule Title> (YYYY-MM-DD)
- **Context**: <Where this pitfall occurs>
- **Rule**: <Concrete rule to enforce in future implementations & reviews>
```
