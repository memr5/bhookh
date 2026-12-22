# Data Model: Explicit Signatures & Fail-Fast Contract Cleanup

This refactor introduces **no new persisted data models, schemas, or HTTP/JSON payload changes**. It tightens the type/requiredness constraints on existing internal interfaces and constructor contracts so missing caller-owned dependencies fail immediately at call time.

## Internal Contract Entities

### `BhookhSettings` (existing, `src/bhookh/config.py`)
- **Change**: `provider_api_key(model_name: str) -> str | None`
  - `model_name`: changed from `str | None = None` to required `str`. No silent fallback to `self.model`.
- **Unchanged**: All environment keys, `.env` resolution rules, `tokens_path` property, and `SecretStr` hygiene.

### `FileTokenStorage` (existing, `src/bhookh/auth/storage.py`)
- `tokens_path`: changed from `Path | None = None` (with hidden `get_settings()` lookup) to **required** `Path`.
- `redirect_uri_used`: remains `str | None = None` (only populated during interactive login writes; read-only callers omit it).

### `AuthService` (existing, `src/bhookh/auth/service.py`)
- `settings`: changed from `BhookhSettings | None = None` to **required** `BhookhSettings`.
- `manual_prompt_fn`: **removed** (test-only hook; `prompt_manual_callback` invokes built-in `input`).
- `login(...)`: all 6 keyword-only arguments (`open_browser: bool`, `redirect_uri: str | None`, `manual: bool`, `port: int | None`, `skip_verify: bool`, `on_auth_url: AuthUrlCallback`) have defaults **removed** (must be passed explicitly).
- `status(platforms: list[Platform], *, offline: bool)`: `platforms` changed from `list[Platform] | None = None` to **required** `list[Platform]`; `offline` default **removed** (required `bool`).
- `_storage(platform: Platform, *, redirect_uri_used: str | None)`: `redirect_uri_used` default **removed** (callers pass `None` or URI explicitly).

### `StatusProvider` Protocol (existing, `src/bhookh/web/cache.py`)
- `status(platforms: list[Platform], *, offline: bool) -> list[PlatformAuthReport]`: mirrors tightened `AuthService.status` contract.

### `SessionStatusCache` (existing, `src/bhookh/web/cache.py`)
- `auth_service`: changed from `StatusProvider | None = None` to **required** `StatusProvider`.

### `LoopbackCallbackServer` (existing, `src/bhookh/auth/callback.py`)
- `port`: remains `int | None = None` (genuine domain optionality: ephemeral free port).
- `path`: **removed** (unused; always uses module constant `CALLBACK_PATH`).
- `wait_for_callback(timeout: float = 300.0)`: remains optional (documented OAuth wait timeout).

### `TokenReductionMiddleware` (existing, `src/bhookh/agent/middleware.py`)
- `cart_snapshot`: changed from `Any | None = None` to **required** `Any` (no default).
  - Unchanged: `platform: Platform`, `intent: QueryIntent`.
