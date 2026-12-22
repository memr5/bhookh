# Internal Signature Contracts

External contracts (Typer CLI flags, JSON output schemas, Starlette HTTP routes, SSE event frames, `.env` keys) are **unchanged**. This document specifies the exact post-refactor internal Python signatures.

## `bhookh.config`
- `BhookhSettings.provider_api_key(self, model_name: str) -> str | None`

## `bhookh.cli.render`
- `render_oauth_link(platform: Platform, authorization_url: str, console: Console) -> None`
- `render_auth_reports(reports: list[PlatformAuthReport], console: Console, title: str) -> None`
- `render_saved_addresses(reports: list[PlatformAuthReport], console: Console) -> None`
- `render_comparison_result(result: ComparisonResult, console: Console) -> None`

## `bhookh.cli.compare_cmd`
- `_execute_comparison(query: str, *, address: str | None, model: str | None) -> ComparisonResult`

## `bhookh.auth.models`
- `get_platform_endpoint_config(platform: Platform, settings: BhookhSettings) -> PlatformEndpointConfig`

## `bhookh.auth.storage`
- `FileTokenStorage.__init__(self, platform: Platform, server_url: str, tokens_path: Path, redirect_uri_used: str | None = None) -> None`

## `bhookh.auth.callback`
- `LoopbackCallbackServer.__init__(self, port: int | None = None) -> None`
- `LoopbackCallbackServer.wait_for_callback(self, timeout: float = 300.0) -> CallbackResult` *(unchanged)*
- `prompt_manual_callback() -> CallbackResult`

## `bhookh.auth.provider`
- `build_interactive_oauth_provider(platform: Platform, endpoint_config: PlatformEndpointConfig, storage: FileTokenStorage, redirect_uri: str, *, callback_handler: CallbackHandler, on_auth_url: AuthUrlCallback, open_browser: bool) -> OAuthClientProvider`
- `build_non_interactive_oauth_provider(platform: Platform, endpoint_config: PlatformEndpointConfig, storage: FileTokenStorage, redirect_uri: str) -> OAuthClientProvider`
- **Removed**: `build_oauth_provider`

## `bhookh.auth.service`
- `AuthService.__init__(self, settings: BhookhSettings) -> None`
- `AuthService._storage(self, platform: Platform, *, redirect_uri_used: str | None) -> FileTokenStorage`
- `AuthService.login(self, platform: Platform, *, open_browser: bool, redirect_uri: str | None, manual: bool, port: int | None, skip_verify: bool, on_auth_url: AuthUrlCallback) -> PlatformAuthReport`
- `AuthService.status(self, platforms: list[Platform], *, offline: bool) -> list[PlatformAuthReport]`

## `bhookh.mcp.overrides`
- `load_tool_overrides() -> ToolOverridesConfig`

## `bhookh.mcp.client`
- `make_swiggy_interceptor(snapshot: CartSnapshot) -> ToolCallInterceptor`
- **Removed**: `swiggy_structured_content_interceptor`
- `open_platform_mcp_session(platform: Platform, settings: BhookhSettings) -> AsyncGenerator[ClientSession]`
- `load_filtered_platform_tools(platform: Platform, session: ClientSession, cart_snapshot: CartSnapshot) -> list[BaseTool]`

## `bhookh.mcp.addresses`
- `_parse_page_result(platform: Platform, result: Any, *, index_offset: int) -> tuple[list[DeliveryLocation], dict[str, Any] | None, int | None, bool]`
- `resolve_delivery_location(locations: list[DeliveryLocation], address_hint: str | None = None) -> AddressSelectionResult` *(unchanged)*
- `fetch_saved_addresses(platform: Platform, session: ClientSession, *, max_pages: int = MAX_ADDRESS_PAGES) -> AddressFetchResult` *(unchanged)*

## `bhookh.agent.middleware`
- `TokenReductionMiddleware.__init__(self, platform: Platform, intent: QueryIntent, cart_snapshot: Any) -> None`

## `bhookh.agent.nodes`
- `build_default_model(model_name: str, settings: BhookhSettings) -> BaseChatModel`
- `create_parse_query_node(*, model_name: str, settings: BhookhSettings) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]`
- `create_platform_node(platform: Platform, *, model_name: str, settings: BhookhSettings) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]`
- `_run_live_platform_worker(*, platform: Platform, platform_name: str, parsed_query: FoodQuery, address_hint: str | None, llm: BaseChatModel, settings: BhookhSettings) -> PlatformWorkerOutput`

## `bhookh.agent.graph`
- `build_comparator_graph(*, model_name: str, settings: BhookhSettings) -> Any`
- `run_comparison(query: str, *, address_override: str | None, model_name: str, settings: BhookhSettings) -> ComparisonResult`

## `bhookh.web.cache`
- `StatusProvider.status(self, platforms: list[Platform], *, offline: bool) -> list[PlatformAuthReport]`
- `SessionStatusCache.__init__(self, auth_service: StatusProvider) -> None`

## `bhookh.web.streaming`
- `stream_comparison(request: CompareRequest, *, model_name: str, settings: BhookhSettings) -> AsyncIterator[CompareProgressEvent]`

## `bhookh.web.app`
- `create_web_app(*, settings: BhookhSettings, model_name: str) -> Starlette`
