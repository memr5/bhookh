# Quickstart Validation Guide: Address Identity & Per-Platform Selection

**Feature**: `014-address-identity` | **Worktree**: `/home/meet.ranoliya/workspace/.bhookh/tmp/address-identity` | **Assigned Port**: `8001`

## 1. Automated Quality Gates (Mandatory)

Run all five quality gates inside the worktree:

```bash
cd /home/meet.ranoliya/workspace/.bhookh/tmp/address-identity
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check
uv run pydoclint src
```

## 2. Targeted Slice Verification

```bash
# Slice 1 & 2: Core, MCP, and Agent Graph
uv run pytest tests/unit/test_mcp_addresses.py tests/unit/test_comparison_models.py tests/integration/test_comparator_graph.py

# Slice 3: Web API & CLI Contracts
uv run pytest tests/unit/test_web_models.py tests/unit/test_web_streaming.py tests/contract/test_web_api.py tests/contract/test_auth_cli.py tests/contract/test_compare_cli.py

# Slice 4: Web PWA UI Contracts
uv run pytest tests/contract/test_web_ui.py
```

## 3. Manual CLI Validation

```bash
# Verify Badge column appears in saved addresses table
uv run bhookh addresses
uv run bhookh addresses --json

# Verify per-platform flags in help & invocation
uv run bhookh compare --help
uv run bhookh chat --help
```

## 4. Live Web PWA Validation (Assigned Port `8001`)

```bash
uv run bhookh serve --port 8001
```

Open `http://127.0.0.1:8001` and verify:
1. Open the Delivery & Accounts sheet (`#address-sheet`): Swiggy Food and Zomato show separate radio groups with `"Platform default"` + cards carrying deterministic badge pills (e.g., `shantiniketan-4k`).
2. Clicking one of multiple `"Friends and Family"` cards highlights only that single card and keeps the sheet open so you can also select Zomato before clicking **Done**.
3. Header pill displays concise per-platform badges (e.g., `Swiggy: shantiniketan-4k · Zomato: Default`).
4. Submitting the custom address selector box clears explicit per-platform IDs and shows `Custom: <hint>` in the header.
5. Comparison results bar shows both Swiggy and Zomato resolved addresses with badges and surfaces any platform fallback warning.
6. An ambiguous free-text hint renders clickable candidate cards in `#clarification-card`; clicking one selects its native `address_id` and immediately re-runs.
7. No `"Align both"` button exists, and selecting different-labeled explicit addresses on both platforms produces no false mismatch banner.
