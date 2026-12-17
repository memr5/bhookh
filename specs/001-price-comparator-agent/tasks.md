---
description: "Actionable, dependency-ordered task list for bhookh Phase 1 implementation"
---

# Tasks: Cross-Platform Food Price Comparator Agent (`bhookh` Phase 1)

**Input**: Design documents from `/specs/001-price-comparator-agent/`
**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/cli-contract.md](./contracts/cli-contract.md), [contracts/mcp-safety-contract.md](./contracts/mcp-safety-contract.md), [quickstart.md](./quickstart.md)

**Organization**: Tasks are sequenced with **Milestone 1 (`bhookh auth` setup workflow)** in Phase 2 (Foundational) so live Swiggy and Zomato MCP authentication works end-to-end before Phase 3+ User Story implementation (Milestone 2: LangGraph Price Comparator CLI).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies on incomplete tasks)
- **[Story]**: User story label (`[US1]`, `[US2]`, `[US3]`, `[US4]`) for story phases only
- Exact file paths included in every task description

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize Python package layout, dependencies, CLI entrypoint, and environment configuration.

- [X] T001 Create package and test directory structure (`src/bhookh/{auth,mcp,models,agent,cli}/`, `tests/{unit,contract,integration}/`) with `__init__.py` files per `plan.md`
- [X] T002 Add runtime dependencies (`mcp`, `httpx`, `pydantic>=2`, `typer`, `rich`, `langgraph`, `langchain`, `langchain-mcp-adapters`, `langchain-google-genai`), build system (`hatchling` or `uv_build`), and `[project.scripts]` entrypoint `bhookh = "bhookh.cli.app:app"` in `pyproject.toml`, then sync lockfile via `uv sync --all-extras`
- [X] T003 [P] Implement environment and default endpoint configuration (`BHOOKH_CONFIG_DIR`, `XDG_CONFIG_HOME`, `BHOOKH_MODEL`, `BHOOKH_SWIGGY_MCP_URL`, `BHOOKH_ZOMATO_MCP_URL`, `BHOOKH_ZOMATO_REDIRECT_URI`) in `src/bhookh/config.py` per `contracts/cli-contract.md`

---

## Phase 2: Foundational — Milestone 1: `bhookh auth` Setup Workflow & MCP Safety Layer

**Purpose**: Deliver the complete Swiggy Food & Zomato OAuth 2.1 + PKCE authentication workflow (`bhookh auth`) and the deterministic MCP read-only safety policy.

**⚠️ CRITICAL**: No user story (Milestone 2) work can begin until this phase is complete. At the end of Phase 2, `bhookh auth` is independently runnable and testable against live Swiggy and Zomato MCP servers.

- [X] T004 Create auth domain models (`Platform`, `PlatformEndpointConfig`, `StoredPlatformAuth`, `TokenStoreFile`, `AuthStatus`, `PlatformAuthReport`) in `src/bhookh/auth/models.py`, enforcing all field types and constraints defined in `data-model.md` (`Platform`, `PlatformEndpointConfig.platform`, `PlatformEndpointConfig.mcp_url`, `PlatformEndpointConfig.default_scopes`, `PlatformEndpointConfig.redirect_uri_override`, `PlatformEndpointConfig.allow_loopback_callback`, `StoredPlatformAuth.platform`, `StoredPlatformAuth.tokens`, `StoredPlatformAuth.client_info`, `StoredPlatformAuth.obtained_at`, `StoredPlatformAuth.redirect_uri_used`, `TokenStoreFile.version`, `TokenStoreFile.platforms`, `AuthStatus`, `PlatformAuthReport.platform`, `PlatformAuthReport.status`, `PlatformAuthReport.saved_addresses_count`, `PlatformAuthReport.expires_at`, `PlatformAuthReport.detail`)
- [X] T005 [P] Implement `FileTokenStorage` (`mcp.client.auth.TokenStorage`) with `0o700` directory creation, `0o600` temp-file + atomic `os.replace` persistence in `~/.config/bhookh/tokens.json`, and token-redaction invariants in `src/bhookh/auth/storage.py` per `contracts/mcp-safety-contract.md`
- [X] T006 [P] Implement local loopback HTTP callback server (`http://127.0.0.1:<port>/callback`) and manual redirect URL paste parser (`code`, `state`, `iss`) for Zomato whitelisted-URI fallback in `src/bhookh/auth/callback.py`
- [X] T007 Implement `OAuthClientProvider` factory (RFC 8414/9728 discovery, RFC 7591 DCR, PKCE `S256`) with clickable OSC-8 terminal authorization link output and optional `webbrowser.open` in `src/bhookh/auth/provider.py` (depends on T004, T005, T006)
- [X] T008 Implement `AuthService` (`login`, `status`, `refresh`, `logout`, Swiggy `/auth/logout` revocation, Zomato redirect-URI rejection detection with fallback guidance, and live read-only MCP address verification via `streamable_http_client`) in `src/bhookh/auth/service.py` (depends on T007)
- [X] T009 [P] Implement deny-first MCP tool safety filter `is_tool_allowed(platform, tool_name)` blocking all order placement, checkout, payment/UPI, and address-mutation tools while allowing discovery and cart-composition tools in `src/bhookh/mcp/policy.py` per `contracts/mcp-safety-contract.md`
- [X] T010 Implement per-platform Streamable HTTP MCP client and filtered LangChain tool loader using `OAuthClientProvider` and `is_tool_allowed` in `src/bhookh/mcp/client.py` (depends on T007, T009)
- [X] T011 [P] Implement Rich terminal renderers for clickable OAuth links and `PlatformAuthReport` verification/status tables in `src/bhookh/cli/render.py`
- [X] T012 Implement `bhookh auth` Typer subcommands (`login`, `status`, `refresh`, `logout` with `--no-browser`, `--redirect-uri`, `--manual`, `--port`, `--skip-verify`, `--offline`, `--json`) in `src/bhookh/cli/auth_cmd.py` per `contracts/cli-contract.md` (depends on T008, T011)
- [X] T013 Wire root `bhookh` Typer app and register the `auth` command group in `src/bhookh/cli/app.py` (depends on T012)
- [X] T014 [P] Add unit tests for `0600` atomic token storage, callback server/manual URL parsing, and deterministic MCP tool-blocking policy in `tests/unit/test_token_storage.py`, `tests/unit/test_callback_server.py`, and `tests/unit/test_mcp_policy.py`
- [X] T015 [P] Add CLI contract tests for `bhookh auth login|status|refresh|logout` exit codes, clickable link output, and JSON status output in `tests/contract/test_auth_cli.py`

**Checkpoint (Milestone 1 Ready)**: `uv run bhookh auth login`, `bhookh auth status`, `bhookh auth refresh`, and `bhookh auth logout` work end-to-end for Swiggy Food and Zomato, and `uv run pytest tests/unit tests/contract/test_auth_cli.py` passes.

---

## Phase 3: User Story 1 - Compare a Specific Dish or Restaurant Across Platforms (Priority: P1) 🎯 MVP

**Goal**: Accept a specific dish/restaurant natural-language query, query Swiggy and Zomato concurrently via their filtered MCP tools, match the equivalent restaurant and item (including portion/variant), compute true landed cost via live cart + best eligible coupon (leaving items in cart for manual checkout), and render a side-by-side comparison with savings, ETA, rating, and disclaimer.

**Independent Test**: Run `bhookh compare "Chicken Biryani from Meghana Foods"` (and integration tests with mocked MCP responses) and verify a complete side-by-side landed-cost breakdown, cheaper platform + ₹ savings, ETA/rating, disclaimer, and 0% order placement (including read-only refusal when asked to order).

- [X] T016 [P] [US1] Create comparison domain models (`QueryIntent`, `RequestedItem`, `QueryConstraints`, `FoodQuery`, `DeliveryLocation`, `CouponApplied`, `LandedCostBreakdown`, `PlatformQuoteStatus`, `MatchedItemLine`, `PlatformQuote`, `RestaurantComparison`, `ComparisonResult`) in `src/bhookh/models/comparison.py`, enforcing all field types and constraints defined in `data-model.md` (`QueryIntent`, `RequestedItem.name`, `RequestedItem.quantity`, `RequestedItem.variant_hint`, `QueryConstraints.max_budget_inr`, `QueryConstraints.dietary`, `QueryConstraints.cuisine`, `QueryConstraints.fast_delivery`, `FoodQuery.intent`, `FoodQuery.restaurant_name`, `FoodQuery.items`, `FoodQuery.constraints`, `FoodQuery.address_hint`, `DeliveryLocation.platform`, `DeliveryLocation.is_default`, `CouponApplied.discount_inr`, `CouponApplied.description`, `LandedCostBreakdown.item_subtotal_inr`, `LandedCostBreakdown.packaging_fee_inr`, `LandedCostBreakdown.delivery_fee_inr`, `LandedCostBreakdown.surge_fee_inr`, `LandedCostBreakdown.platform_fee_inr`, `LandedCostBreakdown.taxes_gst_inr`, `LandedCostBreakdown.coupon`, `LandedCostBreakdown.final_payable_inr`, `LandedCostBreakdown.nearby_threshold_offer`, `PlatformQuoteStatus`, `MatchedItemLine.quantity`, `MatchedItemLine.unit_price_inr`, `MatchedItemLine.variant`, `MatchedItemLine.is_veg`, `MatchedItemLine.available`, `MatchedItemLine.variant_mismatch_note`, `PlatformQuote.platform`, `PlatformQuote.status`, `PlatformQuote.rating`, `PlatformQuote.distance_km`, `PlatformQuote.eta_minutes`, `PlatformQuote.cost`, `PlatformQuote.status_reason`, `RestaurantComparison.cheaper_platform`, `RestaurantComparison.savings_inr`, `RestaurantComparison.variant_mismatch_warnings`, `ComparisonResult.resolved_address_label`, `ComparisonResult.clarification_needed`, `ComparisonResult.clarification_question`, `ComparisonResult.read_only_refusal`, `ComparisonResult.disclaimer`)
- [X] T017 [P] [US1] Create LangGraph `ComparatorState` schema in `src/bhookh/agent/state.py`, citing and matching `data-model.md` (`ComparatorState.parsed_query`, `ComparatorState.swiggy_quote`, `ComparatorState.zomato_quote`, `ComparatorState.result`)
- [X] T018 [US1] Implement `parse_query_node` (structured `FoodQuery` extraction via `init_chat_model` + `QueryIntent.ORDER_ATTEMPT` short-circuit for FR-010), `swiggy_node` and `zomato_node` (tool-calling platform workers using filtered MCP cart/coupon tools leaving items in cart), and `synthesize_node` (cross-platform restaurant/item matching, variant-mismatch flagging, savings calculation, and live estimate disclaimer) in `src/bhookh/agent/nodes.py` (depends on T010, T016, T017)
- [X] T019 [US1] Assemble and compile the parallel fan-out/fan-in LangGraph `StateGraph` (`parse_query` → conditional order-refusal shortcut or parallel `swiggy_node` + `zomato_node` → `synthesize_node`) in `src/bhookh/agent/graph.py` (depends on T018)
- [X] T020 [US1] Extend Rich renderer with side-by-side `ComparisonResult` table (itemized landed cost, applied coupon, final payable ₹, cheaper platform & savings, ETA/rating, variant-mismatch warnings, read-only refusal panel, and point-in-time disclaimer) in `src/bhookh/cli/render.py` (depends on T016)
- [X] T021 [US1] Implement `bhookh compare QUERY` command (`--address`, `--model`, `--json`) in `src/bhookh/cli/compare_cmd.py` and register it in `src/bhookh/cli/app.py` per `contracts/cli-contract.md` (depends on T019, T020)
- [X] T022 [P] [US1] Add unit tests for `LandedCostBreakdown` validation, savings math, and variant-mismatch flags in `tests/unit/test_comparison_models.py`
- [X] T023 [P] [US1] Add integration and CLI contract tests for US1 specific-dish comparison, read-only refusal (`ORDER_ATTEMPT`), and `--json` output in `tests/integration/test_comparator_graph.py` and `tests/contract/test_compare_cli.py`

**Checkpoint (US1 MVP Ready)**: Specific dish/restaurant comparisons and read-only enforcement work end-to-end and pass all tests independently.

---

## Phase 4: User Story 2 - Discover and Compare from a Natural-Language Craving (Priority: P2)

**Goal**: Interpret open-ended cravings with dietary, cuisine, budget, or ETA constraints, discover and rank top matching options across Swiggy and Zomato, pair cross-platform matches alongside clearly labeled single-platform options, and support interactive clarifying questions in `bhookh chat`.

**Independent Test**: Run `bhookh compare "spicy Hyderabadi biryani under 350"` and verify ranked cross-platform matches respecting budget/dietary constraints based on true landed cost (not just base menu price), clear single-platform labels, and clarifying-question handling in `bhookh chat`.

- [X] T024 [US2] Extend `parse_query_node`, `swiggy_node`, and `zomato_node` to support `QueryIntent.CRAVING_DISCOVERY`, populating `ComparatorState.swiggy_candidates` and `ComparatorState.zomato_candidates` filtered by `QueryConstraints` (dietary, cuisine, budget, fast delivery) in `src/bhookh/agent/nodes.py`
- [X] T025 [US2] Extend `synthesize_node` to pair cross-platform candidate restaurants/dishes, rank options by true landed cost and constraints, label single-platform-only options clearly, and set `ComparisonResult.clarification_needed` / `ComparisonResult.clarification_question` on ambiguous queries (FR-012) in `src/bhookh/agent/nodes.py`
- [X] T026 [US2] Update `render_comparison_result` to render ranked multi-option craving comparisons, single-platform badges, and clarification prompts in `src/bhookh/cli/render.py`
- [X] T027 [US2] Implement interactive `bhookh chat` REPL (`--address`, `--model`, `/auth`, `/exit`, multi-turn clarification follow-ups) in `src/bhookh/cli/compare_cmd.py` and register `chat` in `src/bhookh/cli/app.py` per `contracts/cli-contract.md`
- [X] T028 [P] [US2] Add integration tests for craving discovery, budget/dietary filtering, single-platform labeling, and ambiguous-query clarification in `tests/integration/test_comparator_graph.py`

**Checkpoint (US1 + US2 Ready)**: Both specific-dish lookups and open-ended craving discovery + interactive chat work independently.

---

## Phase 5: User Story 3 - Compare a Multi-Item Meal Order (Priority: P3)

**Goal**: Support multi-item meal comparisons with quantities from a single restaurant, calculating combined item subtotals, order-level fees/taxes, and minimum-order coupon thresholds, while explicitly highlighting any item out of stock on one platform.

**Independent Test**: Run `bhookh compare "1 Butter Chicken, 2 Garlic Naan, 1 Gulab Jamun from Punjab Grill"` and verify all quantities, combined order-level fees/coupons, and explicit stockout highlighting when one item is missing on one platform.

- [X] T029 [US3] Extend `parse_query_node`, `swiggy_node`, and `zomato_node` to handle `QueryIntent.MULTI_ITEM_MEAL`, adding all requested items and quantities into a single restaurant cart to evaluate combined order-level fees/GST and minimum-order coupons, and recording unavailable items in `PlatformQuote.missing_items` in `src/bhookh/agent/nodes.py`
- [X] T030 [US3] Extend `synthesize_node` and `render_comparison_result` to display itemized multi-item line breakdowns, prevent misleading winner summaries when one platform is missing items, and prominently highlight `PlatformQuote.missing_items` in `src/bhookh/agent/nodes.py` and `src/bhookh/cli/render.py`
- [X] T031 [P] [US3] Add integration tests for multi-item meal order totals, minimum-order coupon thresholds, and partial-item stockout highlighting in `tests/integration/test_comparator_graph.py`

**Checkpoint (US1–US3 Ready)**: Multi-item meal comparisons accurately reflect order-level fees/coupons and missing-item warnings.

---

## Phase 6: User Story 4 - Manage Delivery Location and Partial Platform Availability (Priority: P4)

**Goal**: Resolve saved delivery addresses (default or explicit label like Home/Work via query or CLI `--address` / `/address`), prompt when no saved address exists, and guarantee graceful partial-availability degradation when one platform is unauthenticated, closed, unserviceable, or unreachable.

**Independent Test**: (a) Run `bhookh compare --address Work "Burgers from Truffles"` and verify address resolution; (b) log out of Zomato or simulate a Swiggy timeout/closure and verify the healthy platform's complete landed-cost breakdown is returned alongside a clear explanation and re-auth hint.

- [X] T032 [US4] Implement saved delivery address resolution (`DeliveryLocation` matching by `--address` flag, `FoodQuery.address_hint`, or platform default, plus zero-address prompt handling) in `src/bhookh/agent/nodes.py`
- [X] T033 [US4] Harden per-platform fault isolation in `swiggy_node`, `zomato_node`, and `synthesize_node` so `401`/expired sessions (`AUTH_REQUIRED`), closures (`CLOSED`), exclusivity (`NOT_LISTED`), stockouts (`OUT_OF_STOCK`), and network errors (`PLATFORM_ERROR`) never abort the sibling platform and always emit `ComparisonResult.partial_availability_notices` in `src/bhookh/agent/nodes.py` per `contracts/mcp-safety-contract.md`
- [X] T034 [US4] Add `/address <label>` session switching in `bhookh chat` and partial-availability notice panels in `src/bhookh/cli/compare_cmd.py` and `src/bhookh/cli/render.py`
- [X] T035 [P] [US4] Add integration and CLI contract tests for alternate address resolution, zero-address prompting, expired-session degradation, and single-platform exclusivity in `tests/integration/test_comparator_graph.py` and `tests/contract/test_compare_cli.py`

**Checkpoint (All User Stories Ready)**: All 4 user stories from `spec.md` are independently functional and verified.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Documentation, code quality gates, and end-to-end validation.

- [X] T036 [P] Document installation, `bhookh auth` setup (Swiggy + Zomato OAuth), environment variables, and `bhookh compare` / `bhookh chat` usage in `README.md`
- [X] T037 Run full quality gates (`uv run pytest`, `uv run ruff check src tests`, `uv run ty check`, `uv run pydoclint src`) and fix any lint, typing, docstring, or security findings across `src/bhookh/` and `tests/`
- [X] T038 Execute `specs/001-price-comparator-agent/quickstart.md` Milestone 1 (`bhookh auth`) and Milestone 2 (`bhookh compare`) validation scenarios end-to-end

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: No dependencies — starts immediately.
- **Phase 2 (Foundational — Milestone 1: `bhookh auth` + MCP Safety)**: Depends on Phase 1 — **BLOCKS** all Milestone 2 User Stories.
- **Phase 3 (US1 — P1 MVP)**: Depends on Phase 2 completion.
- **Phase 4 (US2 — P2)**, **Phase 5 (US3 — P3)**, **Phase 6 (US4 — P4)**: Depend on Phase 2 and build cleanly on Phase 3's core `nodes.py`/`render.py`/`compare_cmd.py` scaffolding; execute in priority order (`US1 → US2 → US3 → US4`) or split across parallel branches once Phase 3 completes.
- **Phase 7 (Polish)**: Depends on all desired user stories being complete.

### Parallel Opportunities

- **Phase 2 (Milestone 1)**:
  ```text
  # After T004 (auth/models.py):
  Parallel batch 1: T005 (storage.py), T006 (callback.py), T009 (mcp/policy.py), T011 (cli/render.py)
  # After T013 (cli/app.py):
  Parallel batch 2: T014 (unit tests), T015 (auth CLI contract tests)
  ```
- **Phase 3 (US1)**:
  ```text
  Parallel batch 1: T016 (models/comparison.py), T017 (agent/state.py)
  Parallel batch 2: T022 (unit tests), T023 (integration + contract tests)
  ```
- **Phases 4–6**: Each story's test task (`T028`, `T031`, `T035`) can be written in parallel with its renderer/CLI polish once node signatures are set.

---

## Implementation Strategy

### Milestone 1 First (`bhookh auth` Only)
1. Complete **Phase 1 (Setup)** (`T001–T003`).
2. Complete **Phase 2 (Foundational — `bhookh auth` + MCP Safety)** (`T004–T015`).
3. **STOP & VALIDATE**: Run `quickstart.md` Milestone 1 (`bhookh auth login swiggy`, `bhookh auth login zomato`, `bhookh auth status`, `refresh`, `logout`) against live MCP servers.

### Milestone 2 Incremental Delivery (Price Comparator Agent)
1. Complete **Phase 3 (US1 — Specific Dish Comparison)** (`T016–T023`) → **STOP & VALIDATE** MVP.
2. Add **Phase 4 (US2 — Craving Discovery & `bhookh chat`)** (`T024–T028`).
3. Add **Phase 5 (US3 — Multi-Item Meal)** (`T029–T031`).
4. Add **Phase 6 (US4 — Delivery Location & Partial Availability)** (`T032–T035`).
5. Finish **Phase 7 (Polish & Quality Gates)** (`T036–T038`).


---

## Phase 8: Convergence

- [X] T039 Implement shared `src/bhookh/mcp/addresses.py` (`AddressFetchResult`, `fetch_saved_addresses`, `parse_locations_from_tool_result`) with `CallToolResult.structuredContent`-first extraction, JSON and numbered plain-text fallbacks, Swiggy (`addressTag`/`addressCategory`/`addressLine`/`resolution.defaultAddressId`) and Zomato (`result.addresses`/`location_name`/`label`) field normalization, and Swiggy `pagination.hasMore` multi-page fetching (cap `MAX_ADDRESS_PAGES = 20`, deduplicated by `address_id`) per `plan: src/bhookh/mcp/addresses.py` and `contracts/mcp-safety-contract.md Section 5` (missing)
- [X] T040 Refactor `src/bhookh/agent/nodes.py` (`_fetch_saved_locations` / `_parse_locations_from_tool_result`) to delegate to `fetch_saved_addresses` from `src/bhookh/mcp/addresses.py` so Swiggy `structuredContent`, Zomato `result.addresses`, and multi-page saved addresses resolve accurately during comparisons per `US1/AC1`, `FR-002`, and `FR-003` (contradicts)
- [X] T041 Refactor `src/bhookh/auth/service.py` (`_verify_session_addresses` / `_extract_addresses_from_tool_result`) to delegate to `fetch_saved_addresses` from `src/bhookh/mcp/addresses.py` so `bhookh auth login` and `bhookh auth status` report all saved addresses and labels across pages instead of collapsing plain-text Swiggy responses to `1` per `FR-003`, `US4/AC1`, and `quickstart.md Scenario 1.1` (partial)
- [X] T042 Add unit tests in `tests/unit/test_mcp_addresses.py` covering Swiggy `structuredContent` parsing, Swiggy multi-page `pagination.hasMore` loop and deduplication, Zomato `result.addresses` envelope and `location_name` mapping, legacy JSON `TextContent`, and numbered plain-text fallback per `plan: tests/unit/test_mcp_addresses.py` (missing)


---

## Phase 9: Convergence

- [X] T043 Extend domain models in `src/bhookh/models/comparison.py` (`DeliveryLocation.building_or_society`, `DeliveryLocation.display_name`, `ComparisonResult.resolved_addresses`) and `src/bhookh/auth/models.py` (`PlatformAuthReport.addresses`) per `data-model.md` (missing)
- [X] T044 Implement deterministic building/society extraction (`extract_building_or_society`), `display_name` population during address parsing, and unambiguous selection with ambiguity detection (`AddressSelectionResult`, `resolve_delivery_location`) in `src/bhookh/mcp/addresses.py` per `contracts/mcp-safety-contract.md Section 5`, `research.md Section 8`, `FR-003`, and `FR-012` (missing)
- [X] T045 Update `src/bhookh/auth/service.py` (`_verify_session_addresses`, `login`, `_status_one`) to populate disambiguated `address_labels` (`display_name`) and structured `addresses` (`list[DeliveryLocation]`) on `PlatformAuthReport` per `data-model.md Section 1`, `contracts/cli-contract.md`, and `quickstart.md Scenario 1.3` (partial)
- [X] T046 Update LangGraph state, nodes, and renderer in `src/bhookh/agent/state.py`, `src/bhookh/agent/nodes.py`, and `src/bhookh/cli/render.py` to track per-platform `resolved_addresses`, use `resolve_delivery_location` with `display_name`, surface address-ambiguity clarifications (`clarification_needed` / `clarification_question`), and display per-platform resolved addresses in the comparison header per `data-model.md Section 3`, `FR-003`, `FR-012`, and `quickstart.md Scenario 2.4` (partial)
- [X] T047 Implement the read-only `bhookh addresses [PLATFORM]` CLI command (`--json`, Rich table `Platform | Label | Building / Society | Full Address | Default | ID`, usage tip, exit codes) in `src/bhookh/cli/auth_cmd.py`, `src/bhookh/cli/app.py`, and `src/bhookh/cli/render.py`, and enhance `/address` (no args) in `bhookh chat` (`src/bhookh/cli/compare_cmd.py`) to list saved addresses with `Label — Building/Society` per `contracts/cli-contract.md` and `quickstart.md Scenario 1.3` (missing)
- [X] T048 Add unit, contract, and integration tests for building/society extraction, `resolve_delivery_location` precedence and ambiguity detection, `bhookh addresses` CLI (table/JSON/partial availability/exit codes), disambiguated `bhookh auth status`, address-ambiguity clarification, and per-platform `resolved_addresses` rendering in `tests/unit/test_mcp_addresses.py`, `tests/contract/test_auth_cli.py`, `tests/contract/test_compare_cli.py`, and `tests/integration/test_comparator_graph.py` per `plan.md` and `quickstart.md` (partial)


---

## Phase 10: Convergence

- [X] T049 Implement non-mutating `sanitize_tool_json_schema(schema: dict[str, Any]) -> dict[str, Any]` (normalizing non-string `enum` values while preserving numeric `"type"`, setting `"minimum"`/`"maximum"` for numeric non-bool enums, appending `(Allowed values: ...)` to `"description"` when absent, and stripping required-only `anyOf`/`oneOf` blocks) and apply it to filtered tools in `load_filtered_platform_tools` in `src/bhookh/mcp/client.py` per `contracts/mcp-safety-contract.md Section 6`, `research.md Section 9`, `plan: src/bhookh/mcp/client.py`, and `FR-002` (missing)
- [X] T050 Implement recursive `BaseExceptionGroup` leaf unwrapping (`_unwrap_exception_leaves`) in `_classify_platform_exception` (and catch `BaseExceptionGroup` safely in `platform_node` if needed) in `src/bhookh/agent/nodes.py` so `AuthRequiredError`, HTTP `401`, and root-cause exceptions inside nested `anyio` TaskGroups are accurately classified and surfaced instead of opaque `"unhandled errors in a TaskGroup"` strings per `contracts/mcp-safety-contract.md Section 4`, `research.md Section 9`, `US4/AC3`, and `FR-011` (partial)
- [X] T051 Update `_PLATFORM_WORKER_SYSTEM_PROMPT` in `src/bhookh/agent/nodes.py` to explicitly instruct platform workers to pass the pre-resolved `selected_address.address_id` directly as `addressId` (Swiggy) / `address_id` (Zomato) on search, menu, and cart tool calls instead of redundantly calling `get_addresses` per `research.md Section 9` and `FR-002`/`FR-003` (partial)
- [X] T052 Add unit and regression tests in `tests/unit/test_mcp_client.py` and `tests/integration/test_comparator_graph.py` verifying `sanitize_tool_json_schema` (non-string enums, numeric `minimum`/`maximum`, description annotation, required-only `anyOf`/`oneOf` stripping, non-mutation), `load_filtered_platform_tools` sanitization, `langchain_google_genai._function_utils.convert_to_genai_function_declarations` compatibility on Swiggy `search_menu` / `search_restaurants` / `update_food_cart` schemas, and recursive `BaseExceptionGroup` unwrapping in `_classify_platform_exception` / `platform_node` per `plan: tests/unit/test_mcp_client.py`, `contracts/mcp-safety-contract.md Sections 4 & 6`, and `quickstart.md Scenario 2.1` (missing)
