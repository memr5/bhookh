"""Unit tests for ``bhookh.observability.tracing`` lifecycle, outcomes, and feedback."""

from __future__ import annotations

import inspect
import json
import os
from decimal import Decimal
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

import langsmith as ls
import pytest
import requests
from pydantic import SecretStr

from bhookh import __version__
from bhookh.auth.models import Platform
from bhookh.config import BhookhSettings
from bhookh.models.comparison import (
    ComparisonResult,
    FoodQuery,
    LandedCostBreakdown,
    PlatformQuote,
    PlatformQuoteStatus,
    QueryIntent,
    ResolvedAddress,
    RestaurantComparison,
)
from bhookh.observability.tracing import (
    ComparisonTraceHandle,
    TracingDisabledError,
    build_agent_address,
    comparison_tracing_context,
    flush_tracing,
    get_tracing_client,
    record_user_feedback,
    reset_tracing_client,
)

STATIC_SERVER_INFO: dict[str, Any] = {
    "version": "0.10.0",
    "batch_ingest_config": {
        "use_multipart_endpoint": False,
        "scale_up_qsize_trigger": 1000,
        "scale_up_nthreads_limit": 16,
        "scale_down_nempty_trigger": 4,
        "size_limit": 100,
        "size_limit_bytes": 20971520,
    },
}


class _CapturingSession(requests.Session):
    """Offline fake ``requests.Session`` capturing every HTTP call."""

    def __init__(self) -> None:
        super().__init__()
        self.calls: list[dict[str, Any]] = []

    def request(self, method: str | bytes, url: str | bytes, *args: Any, **kwargs: Any) -> Any:
        url_str = url.decode() if isinstance(url, bytes) else url
        method_str = method.decode() if isinstance(method, bytes) else method
        raw_data = kwargs.get("data")
        parsed_json = kwargs.get("json")
        if parsed_json is None and isinstance(raw_data, (str, bytes)):
            try:
                parsed_json = json.loads(raw_data)
            except Exception:
                parsed_json = None
        self.calls.append(
            {
                "method": method_str,
                "url": url_str,
                "json": parsed_json,
                "data": raw_data,
                "params": kwargs.get("params"),
            }
        )
        resp = MagicMock()
        resp.status_code = 200
        resp.ok = True
        if url_str.endswith("/info"):
            resp.json.return_value = STATIC_SERVER_INFO
            resp.text = json.dumps(STATIC_SERVER_INFO)
        else:
            resp.json.return_value = {}
            resp.text = "{}"
        resp.raise_for_status.return_value = None
        return resp

    def mount(self, prefix: str, adapter: Any) -> None:
        return None


def _enabled_settings(**overrides: Any) -> BhookhSettings:
    defaults: dict[str, Any] = {
        "langsmith_tracing": True,
        "langsmith_api_key": SecretStr("lsv2_pt_test_unit_secret_key"),
        "langsmith_endpoint": "https://apac.api.smith.langchain.com",
        "langsmith_agent_id": "bhookh",
        "langsmith_agent_environment": "local",
    }
    defaults.update(overrides)
    return BhookhSettings(**defaults)


def _sample_comparison_result(
    *,
    intent: QueryIntent = QueryIntent.SPECIFIC_DISH,
    swiggy_status: PlatformQuoteStatus = PlatformQuoteStatus.AVAILABLE,
    zomato_status: PlatformQuoteStatus = PlatformQuoteStatus.AVAILABLE,
    swiggy_total: Decimal | None = Decimal("365.50"),
    zomato_total: Decimal | None = Decimal("408.00"),
    cheaper_platform: Platform | None = Platform.SWIGGY,
    savings_inr: Decimal | None = Decimal("42.50"),
    resolved_addresses: dict[Platform, ResolvedAddress] | None = None,
    clarification_needed: bool = False,
    empty_comparisons: bool = False,
) -> ComparisonResult:
    comparisons: list[RestaurantComparison] = []
    if not empty_comparisons:
        swiggy_quote = PlatformQuote(
            platform=Platform.SWIGGY,
            status=swiggy_status,
            restaurant_name="Meghana Foods",
            cost=(
                LandedCostBreakdown(item_subtotal_inr=swiggy_total, final_payable_inr=swiggy_total)
                if swiggy_total is not None and swiggy_status is PlatformQuoteStatus.AVAILABLE
                else None
            ),
        )
        zomato_quote = PlatformQuote(
            platform=Platform.ZOMATO,
            status=zomato_status,
            restaurant_name="Meghana Foods",
            cost=(
                LandedCostBreakdown(item_subtotal_inr=zomato_total, final_payable_inr=zomato_total)
                if zomato_total is not None and zomato_status is PlatformQuoteStatus.AVAILABLE
                else None
            ),
        )
        comparisons.append(
            RestaurantComparison(
                canonical_restaurant_name="Meghana Foods",
                swiggy=swiggy_quote,
                zomato=zomato_quote,
                cheaper_platform=cheaper_platform,
                savings_inr=savings_inr,
            )
        )
    return ComparisonResult(
        query=FoodQuery(raw_query="chicken biryani from meghana", intent=intent),
        resolved_addresses=resolved_addresses or {},
        comparisons=comparisons,
        clarification_needed=clarification_needed,
    )


def test_explicit_signatures_have_no_lazy_defaults_or_test_hooks() -> None:
    sig = inspect.signature(comparison_tracing_context)
    params = sig.parameters
    assert list(params.keys()) == [
        "settings",
        "entrypoint",
        "model_name",
        "has_address_override",
        "thread_id",
    ]
    for required_name in ("settings", "entrypoint", "model_name", "has_address_override"):
        assert params[required_name].kind is inspect.Parameter.KEYWORD_ONLY
        assert params[required_name].default is inspect.Parameter.empty
    assert params["thread_id"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["thread_id"].default is None

    fb_sig = inspect.signature(record_user_feedback)
    fb_params = fb_sig.parameters
    assert list(fb_params.keys()) == ["settings", "trace_id", "score", "comment"]
    assert fb_params["settings"].default is inspect.Parameter.empty
    assert fb_params["trace_id"].default is inspect.Parameter.empty
    assert fb_params["score"].default is inspect.Parameter.empty
    assert fb_params["comment"].default is None


def test_build_agent_address_formats_lrn_locator() -> None:
    settings = _enabled_settings(
        langsmith_agent_id="bhookh",
        langsmith_agent_environment="production",
    )
    address = build_agent_address(settings)
    assert address == ls.agent_address("bhookh", "production")


def test_get_tracing_client_disabled_returns_none_and_enabled_caches_by_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_tracing_client()
    assert get_tracing_client(BhookhSettings()) is None

    created_kwargs: list[dict[str, Any]] = []

    def _fake_client(**kwargs: Any) -> MagicMock:
        created_kwargs.append(kwargs)
        return MagicMock(name=f"client-{len(created_kwargs)}")

    monkeypatch.setattr("bhookh.observability.tracing.ls.Client", _fake_client)

    settings_a = _enabled_settings(langsmith_workspace_id="ws-1")
    client_1 = get_tracing_client(settings_a)
    client_2 = get_tracing_client(settings_a)
    assert client_1 is client_2
    assert len(created_kwargs) == 1
    assert created_kwargs[0]["api_url"] == "https://apac.api.smith.langchain.com"
    assert created_kwargs[0]["api_key"] == "lsv2_pt_test_unit_secret_key"
    assert created_kwargs[0]["workspace_id"] == "ws-1"
    assert created_kwargs[0]["hide_inputs"] is False
    assert created_kwargs[0]["hide_outputs"] is False
    assert callable(created_kwargs[0]["anonymizer"])

    # Changing config signature rebuilds the client cleanly
    settings_b = _enabled_settings(
        langsmith_endpoint="https://eu.api.smith.langchain.com",
        langsmith_hide_inputs=True,
        langsmith_hide_outputs=True,
    )
    client_3 = get_tracing_client(settings_b)
    assert client_3 is not client_1
    assert len(created_kwargs) == 2
    assert created_kwargs[1]["api_url"] == "https://eu.api.smith.langchain.com"
    assert "workspace_id" not in created_kwargs[1]
    assert created_kwargs[1]["hide_inputs"] is True
    assert created_kwargs[1]["hide_outputs"] is True
    # Anonymizer MUST still be attached when hide_inputs/hide_outputs are True
    assert callable(created_kwargs[1]["anonymizer"])

    reset_tracing_client()
    client_4 = get_tracing_client(settings_b)
    assert client_4 is not client_3
    assert len(created_kwargs) == 3


def test_comparison_tracing_context_disabled_suppresses_ambient_env_and_never_mutates_environ(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    env_before = dict(os.environ)

    settings = BhookhSettings(langsmith_tracing=False)
    with comparison_tracing_context(
        settings=settings,
        entrypoint="cli",
        model_name="google_genai:gemini-2.5-flash",
        has_address_override=False,
    ) as handle:
        assert isinstance(handle, ComparisonTraceHandle)
        assert handle.trace_id is None
        assert handle.thread_id is None
        assert handle.run_config == {}
        assert ls.utils.tracing_is_enabled() is False
        # record_outcome is a strict no-op when disabled
        handle.record_outcome(_sample_comparison_result())

    assert dict(os.environ) == env_before


def test_comparison_tracing_context_enabled_emits_root_bhookh_compare_with_agent_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _CapturingSession()
    settings = _enabled_settings()

    real_client = ls.Client(
        api_url=settings.langsmith_endpoint,
        api_key="lsv2_pt_test_unit_secret_key",
        session=session,
        info=STATIC_SERVER_INFO,
        auto_batch_tracing=False,
        anonymizer=None,
    )
    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: real_client,
    )
    env_before = dict(os.environ)

    with comparison_tracing_context(
        settings=settings,
        entrypoint="web",
        model_name="google_genai:gemini-2.5-flash",
        has_address_override=True,
        thread_id="tab-session-123",
    ) as handle:
        assert handle.trace_id is not None
        parsed_uuid = UUID(handle.trace_id)
        assert parsed_uuid.version == 7
        assert handle.thread_id == "tab-session-123"
        assert handle.run_config == {"metadata": {"thread_id": "tab-session-123"}}
        assert "run_id" not in handle.run_config

        ctx = ls.get_tracing_context()
        assert ctx["enabled"] is True
        assert ctx["project_name"] is None
        assert ctx["address"] == ls.agent_address("bhookh", "local")

    assert dict(os.environ) == env_before

    post_runs = [c for c in session.calls if c["method"] == "POST" and c["url"].endswith("/runs")]
    assert len(post_runs) >= 1
    root_post = post_runs[0]["json"]
    assert root_post["name"] == "bhookh.compare"
    assert root_post["run_type"] == "chain"
    assert root_post["id"] == handle.trace_id
    assert root_post["trace_id"] == handle.trace_id
    assert root_post["address"] == "lrn:agents/bhookh/environments/local"
    assert root_post.get("session_name") is None
    assert set(root_post["tags"]) >= {
        "entrypoint:web",
        "env:local",
        "model:google_genai:gemini-2.5-flash",
    }
    metadata = root_post["extra"]["metadata"]
    assert metadata["app"] == "bhookh"
    assert metadata["app_version"] == __version__
    assert metadata["entrypoint"] == "web"
    assert metadata["model"] == "google_genai:gemini-2.5-flash"
    assert metadata["thread_id"] == "tab-session-123"
    assert metadata["has_address_override"] is True


def test_hide_inputs_and_outputs_still_scrubs_error_and_metadata_while_preserving_tags(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T021: Escape hatch hides I/O while keeping anonymizer active on error & metadata."""
    from bhookh.observability.anonymizer import create_bhookh_anonymizer

    session = _CapturingSession()
    settings = _enabled_settings(
        langsmith_hide_inputs=True,
        langsmith_hide_outputs=True,
    )
    real_client = ls.Client(
        api_url=settings.langsmith_endpoint,
        api_key="lsv2_pt_test_unit_secret_key",
        session=session,
        info=STATIC_SERVER_INFO,
        auto_batch_tracing=False,
        hide_inputs=True,
        hide_outputs=True,
        anonymizer=create_bhookh_anonymizer(),
    )
    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: real_client,
    )

    fake_google_key = "AIza" + "A" * 40

    def _run_failing_child() -> None:
        with (
            comparison_tracing_context(
                settings=settings,
                entrypoint="cli",
                model_name="google_genai:gemini-2.5-flash",
                has_address_override=False,
            ),
            ls.trace(
                "child_step",
                inputs={"user_phone": "+91 9876543210"},
                metadata={"contact": "user@example.com"},
            ) as child_run,
        ):
            child_run.end(outputs={"secret": fake_google_key})
            raise RuntimeError("boom Authorization: Bearer secret_token_xyz")

    with pytest.raises(RuntimeError, match="boom"):
        _run_failing_child()

    all_payloads = [c["json"] for c in session.calls if isinstance(c["json"], dict)]
    assert all_payloads
    serialized = json.dumps(all_payloads)

    assert "secret_token_xyz" not in serialized
    assert "user@example.com" not in serialized
    assert "9876543210" not in serialized
    assert fake_google_key not in serialized

    child_posts = [p for p in all_payloads if p.get("name") == "child_step"]
    assert child_posts
    assert child_posts[0]["inputs"] == {}
    assert child_posts[0]["extra"]["metadata"]["contact"] == "[EMAIL_REDACTED]"


def test_record_outcome_attaches_post_run_tags_and_non_pii_metadata_in_memory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T025: record_outcome enriches root_run in-memory with label-only address and str(Decimal)."""
    session = _CapturingSession()
    settings = _enabled_settings()
    real_client = ls.Client(
        api_url=settings.langsmith_endpoint,
        api_key="lsv2_pt_test_unit_secret_key",
        session=session,
        info=STATIC_SERVER_INFO,
        auto_batch_tracing=False,
    )
    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: real_client,
    )

    resolved = {
        Platform.SWIGGY: ResolvedAddress(
            platform=Platform.SWIGGY,
            address_id="sw-1",
            badge="Home (Prestige)",
            label="Home",
            display_name="Home — Prestige Shantiniketan",
            formatted_address="Flat 402, Prestige Shantiniketan, Whitefield, 560048",
        ),
        Platform.ZOMATO: ResolvedAddress(
            platform=Platform.ZOMATO,
            address_id="zm-1",
            badge="Home (Prestige)",
            label="Home",
            display_name="Home — Prestige Shantiniketan",
            formatted_address="Flat 402, Prestige Shantiniketan, Whitefield, 560048",
        ),
    }
    result = _sample_comparison_result(resolved_addresses=resolved)

    with comparison_tracing_context(
        settings=settings,
        entrypoint="cli",
        model_name="google_genai:gemini-2.5-flash",
        has_address_override=False,
    ) as handle:
        handle.record_outcome(result)

    patches = [c for c in session.calls if c["method"] == "PATCH"]
    assert patches
    root_patch = patches[-1]["json"]
    assert set(root_patch["tags"]) >= {
        "entrypoint:cli",
        "env:local",
        "model:google_genai:gemini-2.5-flash",
        "intent:specific_dish",
        "platform:swiggy",
        "platform:zomato",
    }
    meta = root_patch["extra"]["metadata"]
    assert meta["address_label"] == "Home"
    assert "Prestige" not in str(meta["address_label"])
    assert "Whitefield" not in json.dumps(meta)
    assert meta["query_intent"] == "specific_dish"
    assert meta["winner"] == "swiggy"
    assert meta["savings_inr"] == "42.50"
    assert isinstance(meta["savings_inr"], str)
    assert meta["swiggy_status"] == "available"
    assert meta["zomato_status"] == "available"
    assert meta["clarification_needed"] is False


def test_record_outcome_handles_multi_label_tie_and_order_attempt_and_fault_isolation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T025: Multi-platform label formatting, tie winner, order_attempt, and SDK error isolation."""
    # Multi-platform differing labels + tie
    root_run = MagicMock()
    handle = ComparisonTraceHandle(
        trace_id="01900000-0000-7000-8000-000000000001",
        thread_id="01900000-0000-7000-8000-000000000002",
        run_config={"metadata": {"thread_id": "01900000-0000-7000-8000-000000000002"}},
        _root_run=root_run,
    )
    resolved_diff = {
        Platform.SWIGGY: ResolvedAddress(
            platform=Platform.SWIGGY,
            address_id="sw-1",
            badge="Home (Tower A)",
            label="Home",
            display_name="Home — Tower A",
            formatted_address="Flat 101, Tower A",
        ),
        Platform.ZOMATO: ResolvedAddress(
            platform=Platform.ZOMATO,
            address_id="zm-1",
            badge="Work (Tech Park)",
            label="Work",
            display_name="Work — Tech Park",
            formatted_address="Building 9, Tech Park",
        ),
    }
    tie_result = _sample_comparison_result(
        swiggy_total=Decimal("350.00"),
        zomato_total=Decimal("350.00"),
        cheaper_platform=None,
        savings_inr=Decimal("0.00"),
        resolved_addresses=resolved_diff,
    )
    handle.record_outcome(tie_result)
    root_run.add_tags.assert_called_once_with(
        ["intent:specific_dish", "platform:swiggy", "platform:zomato"]
    )
    meta_arg = root_run.add_metadata.call_args.args[0]
    assert meta_arg["address_label"] == "swiggy:Home, zomato:Work"
    assert meta_arg["winner"] == "tie"
    assert meta_arg["savings_inr"] == "0.00"

    # Order attempt short-circuit (no comparisons, no platform tags)
    root_run.reset_mock()
    order_result = _sample_comparison_result(
        intent=QueryIntent.ORDER_ATTEMPT,
        empty_comparisons=True,
    )
    handle.record_outcome(order_result)
    root_run.add_tags.assert_called_once_with(["intent:order_attempt"])
    order_meta = root_run.add_metadata.call_args.args[0]
    assert order_meta["address_label"] is None
    assert order_meta["winner"] is None
    assert order_meta["savings_inr"] is None
    assert order_meta["swiggy_status"] is None
    assert order_meta["zomato_status"] is None

    # Fault isolation: unexpected error from root_run MUST NOT propagate
    failing_run = MagicMock()
    failing_run.add_tags.side_effect = RuntimeError("sdk failure")
    failing_handle = ComparisonTraceHandle(
        trace_id="01900000-0000-7000-8000-000000000001",
        thread_id="01900000-0000-7000-8000-000000000002",
        run_config={},
        _root_run=failing_run,
    )
    failing_handle.record_outcome(order_result)


def test_flush_tracing_calls_client_flush_with_timeout_and_isolates_errors(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    reset_tracing_client()
    # No-op when no client exists
    flush_tracing(timeout=5.0)

    mock_client = MagicMock()
    monkeypatch.setattr("bhookh.observability.tracing.ls.Client", lambda **_: mock_client)
    get_tracing_client(_enabled_settings())

    flush_tracing(timeout=3.5)
    mock_client.flush.assert_called_once_with(timeout=3.5)

    # Errors during flush are caught and NEVER written to stdout
    get_tracing_client(_enabled_settings())
    mock_client.flush.side_effect = TimeoutError("flush timed out")
    flush_tracing(timeout=5.0)
    captured = capsys.readouterr()
    assert captured.out == ""


def test_record_user_feedback_raises_when_disabled_and_redacts_comment_with_agent_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T034: record_user_feedback enforces TracingDisabledError, redacts comment, passes address."""
    trace_uuid = ls.uuid7()

    with pytest.raises(TracingDisabledError):
        record_user_feedback(
            BhookhSettings(langsmith_tracing=False),
            trace_id=trace_uuid,
            score=1,
            comment="great!",
        )

    mock_client = MagicMock()
    feedback_uuid = ls.uuid7()
    mock_client.create_feedback.return_value = MagicMock(id=feedback_uuid)
    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: mock_client,
    )

    settings = _enabled_settings(langsmith_agent_environment="production")
    returned_id = record_user_feedback(
        settings,
        trace_id=trace_uuid,
        score=0,
        comment="Wrong price! Email me at test@example.com or +91 9876543210",
    )

    assert returned_id == str(feedback_uuid)
    mock_client.create_feedback.assert_called_once()
    call_kwargs = mock_client.create_feedback.call_args.kwargs
    assert call_kwargs["key"] == "user_rating"
    assert call_kwargs["score"] == 0
    assert call_kwargs["trace_id"] == trace_uuid
    assert call_kwargs["address"] == ls.agent_address("bhookh", "production")
    assert "test@example.com" not in call_kwargs["comment"]
    assert "9876543210" not in call_kwargs["comment"]
    assert "[EMAIL_REDACTED]" in call_kwargs["comment"]
    assert "[PHONE_REDACTED]" in call_kwargs["comment"]

    # None comment stays None
    mock_client.create_feedback.reset_mock()
    record_user_feedback(settings, trace_id=trace_uuid, score=1, comment=None)
    assert mock_client.create_feedback.call_args.kwargs["comment"] is None


def test_get_tracing_client_configures_bounded_timeout_and_retry_and_flush_cleans_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Round 1 P2: Client uses bounded timeout_ms/retry_config and flush_tracing cleans up."""
    reset_tracing_client()
    captured_kwargs: list[dict[str, Any]] = []
    mock_client = MagicMock()

    def _fake_client(**kwargs: Any) -> MagicMock:
        captured_kwargs.append(kwargs)
        return mock_client

    monkeypatch.setattr("bhookh.observability.tracing.ls.Client", _fake_client)

    settings = _enabled_settings()
    client = get_tracing_client(settings)
    assert client is mock_client
    assert captured_kwargs[0]["timeout_ms"] == (2000, 3000)
    retry_cfg = captured_kwargs[0]["retry_config"]
    assert retry_cfg.total == 1

    flush_tracing(timeout=2.5)
    mock_client.flush.assert_called_once_with(timeout=2.5)
    mock_client.cleanup.assert_called_once_with(timeout=0)

    # Subsequent flush is a no-op because the cached client was cleared
    mock_client.reset_mock()
    flush_tracing(timeout=2.5)
    mock_client.flush.assert_not_called()


def test_comparison_tracing_context_isolates_setup_and_teardown_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Round 1 P2: Setup/teardown observability failures never crash comparisons or mask body errors."""
    settings = _enabled_settings()

    # Setup failure falls back to disabled no-op handle
    def _boom_client(_settings: BhookhSettings) -> Any:
        raise RuntimeError("client init failed")

    monkeypatch.setattr("bhookh.observability.tracing.get_tracing_client", _boom_client)
    with comparison_tracing_context(
        settings=settings,
        entrypoint="cli",
        model_name="google_genai:gemini-2.5-flash",
        has_address_override=False,
    ) as handle:
        assert handle.trace_id is None
        assert handle.thread_id is None
        assert handle.run_config == {}

    # Teardown failure on normal exit is caught and logged
    class _FailingExitTrace:
        def __enter__(self) -> MagicMock:
            return MagicMock()

        def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
            raise RuntimeError("teardown failed")

    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: MagicMock(),
    )
    monkeypatch.setattr(
        "bhookh.observability.tracing.ls.trace",
        lambda *_args, **_kwargs: _FailingExitTrace(),
    )
    with comparison_tracing_context(
        settings=settings,
        entrypoint="cli",
        model_name="google_genai:gemini-2.5-flash",
        has_address_override=False,
    ) as handle:
        assert handle.trace_id is not None

    # Teardown failure must NOT swallow an exception raised by the comparison body
    def _body_raises() -> None:
        with comparison_tracing_context(
            settings=settings,
            entrypoint="cli",
            model_name="google_genai:gemini-2.5-flash",
            has_address_override=False,
        ):
            raise ValueError("workflow error")

    with pytest.raises(ValueError, match="workflow error"):
        _body_raises()


def test_record_error_redacts_message_and_isolates_sdk_errors() -> None:
    """Round 1 P2: ComparisonTraceHandle.record_error scrubs secrets and never raises."""
    # Disabled handle is a no-op
    disabled = ComparisonTraceHandle(trace_id=None, thread_id=None, run_config={})
    disabled.record_error("some error")

    root_run = MagicMock()
    handle = ComparisonTraceHandle(
        trace_id="01900000-0000-7000-8000-000000000001",
        thread_id="01900000-0000-7000-8000-000000000002",
        run_config={},
        _root_run=root_run,
    )
    handle.record_error(
        "Upstream failed: Authorization: Bearer secret_tok_999 contact user@example.com"
    )
    root_run.end.assert_called_once()
    err_arg = root_run.end.call_args.kwargs["error"]
    assert "secret_tok_999" not in err_arg
    assert "user@example.com" not in err_arg
    assert "[EMAIL_REDACTED]" in err_arg

    # SDK error during end() is swallowed cleanly
    root_run.end.side_effect = RuntimeError("sdk end failed")
    handle.record_error("another failure")
