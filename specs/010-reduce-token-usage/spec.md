# Feature Specification: Reduce Token Usage

**Feature Branch**: `010-reduce-token-usage`

**Created**: 2026-12-22

**Status**: Draft

**Input**: User description: "I want to reduce token usage using the finalized options"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Trim Redundant Tool Guidance and Unused Capabilities (Priority: P1)

As a `bhookh` user comparing food prices across Swiggy Food and Zomato, I want the assistant to see only concise, relevant capability descriptions and only the capabilities needed for price comparison—without losing compatibility when external delivery platforms update their available actions or parameters.

**Why this priority**: Baseline benchmarking for `"I want BMT from Subway"` showed that verbose, chatbot-oriented tool descriptions and unused capabilities account for over half of all input tokens on every lookup step (~24,314 characters on Swiggy and ~10,703 characters on Zomato), and some upstream guidance directly conflicts with automated price comparison (for example, instructing the assistant to pause and ask the user to pick a restaurant or payment method).

**Independent Test**: Run a price lookup with mocked or live platform capabilities containing verbose descriptions, unused capabilities (address lookup, order tracking/details, cart clearing), and an unrecognized new capability. Verify that unused capabilities are hidden from the lookup worker, overridden descriptions are concise while preserving essential platform constraints, live parameter definitions remain intact, and the unrecognized capability falls back to its live server description.

**Acceptance Scenarios**:

1. **Given** a platform exposes both comparison capabilities and non-comparison capabilities (such as already-resolved address lookup, order history/details, order tracking, or cart clearing), **When** a price comparison worker starts, **Then** those unused non-comparison capabilities are not exposed to the worker, while the read-only safety policy continues to block all ordering, payment, checkout, and account-mutation actions and address resolution before the lookup continues to work unchanged.
2. **Given** a platform exposes verbose consumer-chatbot descriptions for known comparison capabilities, **When** those descriptions are prepared for the worker, **Then** concise overrides loaded from a separate, human-editable configuration data file (kept distinct from application logic) replace the verbose text while preserving critical ordering constraints (such as checking restaurant open status, mutually exclusive variant formats, single-restaurant cart replacement, trusting backend cart totals, and ignoring zero-discount auto-suggested coupons).
3. **Given** an external platform introduces a brand-new parameter on an existing capability or exposes a brand-new allowed capability, **When** a price comparison runs without updating the configuration file, **Then** the worker automatically receives the live parameter definitions for existing capabilities and the live server description for the new capability.
4. **Given** the configuration file is maintained independently of application code, **When** a maintainer updates a capability description or excluded-capability name, **Then** the change takes effect without editing comparison logic and without vendoring full copies of external platform parameter definitions.

---

### User Story 2 - Compact Conversation History and Scope Capabilities by Lookup Stage (Priority: P2)

As a `bhookh` user, I want the assistant to drop superseded, bulky search and menu outputs once a lookup has moved past them and to expose only the capabilities relevant to the current step of the lookup, so repeated steps do not re-process large stale payloads and run faster with lower token usage.

**Why this priority**: Baseline benchmarking showed severe quadratic input growth: Swiggy's restaurant search output (~6,723 chars) was re-sent across 6 subsequent turns and menu search output (~16,613 chars) was re-sent across 5 subsequent turns, multiplying cost and latency. Compaction and stage-scoped capability binding eliminate this replay without relying on brittle parsing of undocumented external response formats.

**Independent Test**: Simulate a multi-step lookup sequence (restaurant search -> menu search -> cart update -> coupon check -> final quote, including a failed cart update retry) and verify that: (a) earlier restaurant search details are compacted once menu results are fetched, (b) menu search details stay intact until cart update succeeds (so retries still have addon details), (c) failed coupon attempts are collapsed after a subsequent successful attempt, (d) only stage-relevant capabilities are exposed at each step, and (e) the final structured quote step runs with no action capabilities exposed.

**Acceptance Scenarios**:

1. **Given** a restaurant search result has already been used to select a restaurant and fetch its menu, **When** subsequent lookup steps run, **Then** the original bulky restaurant search payload is replaced in the ongoing lookup context by a compact summary preserving essential selection facts (such as selected restaurant identifier/name).
2. **Given** a menu search result has been fetched and a cart update fails due to missing/invalid required customizations, **When** the worker retries the cart update, **Then** the menu search payload remains available for the retry and is compacted only *after* a cart update succeeds.
3. **Given** a multi-step lookup progresses from restaurant discovery to menu lookup to cart update to coupon application to final quote synthesis, **When** each step prepares its request to the model, **Then** only capabilities valid for that stage are exposed (and zero action capabilities are exposed during final quote synthesis).
4. **Given** prior tool interaction history is compacted, **When** the compacted history is submitted to the language model, **Then** all request/response turn pairings remain structurally valid so model providers never reject the conversation history.
5. **Given** an external platform returns an unexpected or newly structured response format during search or menu lookup, **When** compaction runs, **Then** the worker still receives the full live response on the step that uses it and compacts it safely once superseded without crashing or dropping required data.

---

### User Story 3 - Eliminate Preventable Retries, Redundant Lookups, and Cross-Platform Prompt Bloat (Priority: P2)

As a `bhookh` user, I want platform workers to follow concise, platform-specific instructions, use valid coupon identifiers on the first attempt, avoid unnecessary repeat cart fetches, and preserve already-obtained cart quotes when a later platform request is rate-limited.

**Why this priority**: In the baseline `"I want BMT from Subway"` run, Swiggy wasted two full high-context turns (~36,500 tokens total): first passing an opaque identifier instead of the alphanumeric coupon code (triggering a failed retry), and then calling for a cart refresh after coupon application had already returned the updated discount and payable total—hitting a rate limit that discarded the entire Swiggy quote.

**Independent Test**: Run simulated Swiggy and Zomato lookups with (a) a coupon listing containing both an alphanumeric promo code and an opaque identifier, (b) a cart update + coupon apply sequence that already includes pricing totals, and (c) a late rate-limit error on a follow-up cart read after a successful cart update/coupon apply. Verify the worker uses the promo code first, avoids redundant cart reads when totals are already known, uses platform-specific static instructions (with dynamic address details moved out of the system instructions), and degrades gracefully to the last successful quote on a late rate limit.

**Acceptance Scenarios**:

1. **Given** Swiggy's coupon list presents both an alphanumeric promo code (such as `FLAT150`) and an opaque internal identifier alongside it, **When** coupons are surfaced to the worker, **Then** the misleading opaque identifier is stripped (when present) and the worker applies the alphanumeric promo code on the first attempt without a failed retry.
2. **Given** cart update and coupon application responses already supply item subtotal, taxes/fees, applied discount, and final payable total, **When** the worker prepares the final quote, **Then** it does not issue a redundant follow-up cart read solely to confirm those values (while still allowing a cart read if essential breakdown details or checkout links are missing).
3. **Given** a late follow-up cart read fails due to rate limiting or transient unavailability after an earlier cart update or coupon application already succeeded, **When** the platform lookup finishes, **Then** the system returns the last successful live cart quote instead of discarding the entire platform comparison as failed.
4. **Given** a Swiggy or Zomato lookup worker is initialized, **When** its instructions and structured input are constructed, **Then** the instructions contain only rules applicable to that platform, omit per-address dynamic text so reusable instruction prefixes remain cache-friendly across addresses, and pass compact query/address data without unnecessary formatting whitespace or empty default fields.
5. **Given** a specific-dish or multi-item comparison request is processed, **When** the worker produces its structured quote, **Then** the requested output schema excludes fields always populated outside the model (such as resolved address labels and address clarification prompts) and unused multi-option candidate lists.

---

### Edge Cases

- What happens when the external overrides configuration file is missing, unreadable, or malformed? The system must fail explicitly with a clear, actionable error rather than silently ignoring safety or configuration issues (or clearly validate at load time).
- What happens when an excluded capability name listed in the configuration file is no longer returned by the external platform (e.g., renamed or deprecated upstream)? Exclusion is a harmless no-op and other capabilities continue working normally.
- What happens when Swiggy changes the wording or format of its coupon listing so the opaque identifier pattern is no longer present? The coupon text is passed through unchanged without stripping valid promo codes or raising an error.
- What happens during open-ended craving discovery when multiple restaurants or menu items must be evaluated? Compaction preserves enough context for candidate selection and does not discard candidate options before the worker finishes comparing them.
- What happens when a user's requested dish has mandatory customizations and the first cart update fails? The menu search details remain available until a cart update succeeds so the worker can select missing required options and retry.
- What happens when a cart response lumps charges together (for example, combined taxes and fees without separate packaging breakdown) or omits a checkout link? The worker may still perform one targeted cart read if needed; if that read fails due to rate limiting, the previously obtained quote is preserved with its available total.
- What happens when the user mentions subtle free-text preferences (such as "no onions" or "less spicy")? Compacting the structured query payload retains the raw user query text so nuance is never lost.
- What happens when one platform encounters an error or rate limit? Platform fault isolation guarantees the sibling platform's quote is still returned unaffected.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST load per-platform worker capability exclusions and concise description overrides from a standalone, packaged, human-editable configuration data file kept separate from comparison and orchestration logic.
- **FR-002**: System MUST NOT vendor or statically replace external platform capability parameter definitions; all live parameter types, constraints, enumerations, and required-field definitions MUST continue to be fetched dynamically from the external platform on each lookup.
- **FR-003**: System MUST fall back to a capability's live server-provided description whenever that capability does not have an override entry in the configuration data file.
- **FR-004**: System MUST exclude non-comparison capabilities needed only outside the lookup worker (such as pre-fetched address listing, order details, order tracking, and unused cart-clearing actions) from the worker's exposed capabilities without weakening the deny-first read-only safety policy or breaking pre-lookup address resolution.
- **FR-005**: System MUST preserve essential platform behavioral constraints within concise description overrides (including restaurant open-status checks, mutually exclusive variant formats, single-restaurant cart replacement behavior, trusting backend cart totals, and ignoring zero-discount auto-suggested coupons).
- **FR-006**: System MUST validate the overrides configuration data file explicitly at load time and fail fast with a clear error message if it is malformed or violates the expected structure.
- **FR-007**: System MUST compact superseded large lookup responses in the ongoing worker history—specifically compacting restaurant search output once menu search has run, compacting menu search output only after a cart update has succeeded, and collapsing failed coupon-application attempts once a subsequent attempt succeeds—while preserving valid turn pairing required by model providers.
- **FR-008**: System MUST expose only the capabilities relevant to the current stage of a lookup (and zero action capabilities when generating the final structured quote) while allowing safe transitions and retries when a step fails or requires additional information.
- **FR-009**: System MUST pass through live platform responses safely without failing whenever external response shapes differ from expectations during compaction.
- **FR-010**: System MUST strip misleading opaque identifier suffixes from Swiggy coupon listings when present so the worker receives the alphanumeric promo code directly, and leave listings unchanged if that pattern is absent.
- **FR-011**: System MUST instruct platform workers using separate, concise, platform-specific static instructions free of cross-platform rules and free of per-address dynamic text, passing resolved delivery address details and compact query data (without unnecessary formatting whitespace or null/default fields, while retaining the raw query text) as lookup input.
- **FR-012**: System MUST prevent redundant follow-up cart reads when updated cart and coupon responses already provide the required pricing totals, and MUST preserve the last successful cart quote if a subsequent cart read fails (such as from rate limiting).
- **FR-013**: System MUST omit model-irrelevant fields from the worker's structured quote output schema (fields always populated outside the model such as resolved address labels and clarification prompts, and unused candidate lists for single-dish/multi-item queries).
- **FR-014**: System MUST configure deterministic low-randomness generation for lookup and parsing calls to reduce formatting errors and avoidable retries.
- **FR-015**: System MUST maintain strict read-only safety guarantees, never placing orders, initiating payments, or modifying saved addresses, and MUST keep all comparison accuracy (items, variants, discounts, final payable totals, and checkout cart links) intact.

### Key Entities

- **Capability Override Configuration**: A packaged, per-platform data file containing two lists/mappings per delivery platform: (a) worker-excluded capability names and (b) concise description overrides keyed by capability name. It intentionally excludes full parameter definitions.
- **Lookup Stage**: The current phase of a platform price lookup (restaurant discovery, menu lookup, cart update, coupon discovery/application, optional cart read, and final quote synthesis) governing which capabilities are exposed and which prior results are eligible for compaction.
- **Compacted History Stub**: A brief summary replacing a superseded bulky lookup response in ongoing conversation history, retaining essential identifiers/selection facts while keeping turn pairings valid.
- **Last Successful Quote Snapshot**: The most recent valid cart pricing state obtained during a platform lookup, retained so late transient or rate-limit failures degrade gracefully instead of discarding completed work.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Total token consumption for the benchmark query `"I want BMT from Subway"` is reduced by at least **60%** compared to the baseline of **121,248 tokens** (targeting **~30,000–48,000 tokens** for a full successful two-platform comparison, and even lower relative to the estimated ~140,000-token baseline if Swiggy had completed without rate limiting).
- **SC-002**: Total platform capability definition size (descriptions plus live parameter definitions) sent per Swiggy lookup step drops from **24,314 characters** to **14,000 characters or fewer** (and Zomato drops from **10,703 characters** to **8,500 characters or fewer**) while retaining 100% of live parameter definitions for active capabilities.
- **SC-003**: On Swiggy coupon application for queries with applicable coupons, first-attempt promo code application succeeds **100%** of the time in test scenarios with opaque UUID suffixes present (eliminating the failed retry turn observed in the baseline).
- **SC-004**: On the benchmark query `"I want BMT from Subway"`, Swiggy completes with a valid quote (zero lost results due to unnecessary follow-up cart reads) and total LLM calls across the workflow drop from **11** (12 with final Swiggy step) to **9 or fewer**.
- **SC-005**: Final comparison accuracy is preserved with zero regressions across existing automated unit, integration, and contract tests—including item/variant matching, mandatory addon handling, exact decimal monetary totals, coupon eligibility, checkout cart links, read-only enforcement, and single-platform fault isolation.
- **SC-006**: Upstream resilience verification: simulated tests introducing an unknown new allowed capability and an unexpected new parameter on an existing capability both pass transparently to the worker without code or configuration edits.

## Assumptions

- **Zero control over external platforms**: Swiggy Food and Zomato MCP servers are treated as external dependencies whose descriptions, response payloads, and tool catalogs may change without notice; therefore rigid multi-step Python orchestration replacing the worker loop is intentionally out of scope for this feature.
- **Baseline reference**: All percentage targets are anchored to the captured `"I want BMT from Subway"` baseline run (121,248 total tokens: 119,887 input, 1,361 output, 95,691 cache read; 11 LLM calls; 8 tool calls; Swiggy HTTP 429 on final cart read).
- **Configuration packaging**: The overrides configuration data file (planned as JSON) lives inside the installable package source tree so it works regardless of the caller's working directory (CLI, web server, or tests).
- **Out of scope**: Full Python-only deterministic macro pipelines (Option 4), generic `call_tool` meta-tools hiding live parameter schemas (Options 2 & 3), explicit provider-side context cache management, and changes to the CLI/web presentation layers are excluded from this feature.
- **Safety boundary unchanged**: Deny-first read-only policy enforcement remains the authoritative safety gate; worker exclusions in the overrides file are strictly an efficiency layer on top of it.
- **Craving discovery compatibility**: While the primary benchmark is a specific-dish query, stage-scoped binding and compaction must preserve multi-candidate exploration for craving-discovery queries (e.g., deferring compaction when candidate comparison is still in progress).
