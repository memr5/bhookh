"""Offline end-to-end integration tests for LangSmith observability (US1-US3)."""

from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import langsmith as ls
import pytest
import requests
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import SecretStr
from typer.testing import CliRunner

from bhookh.agent.graph import run_comparison
from bhookh.agent.nodes import SinglePlatformQuoteOutput
from bhookh.auth.models import DeliveryLocation, Platform
from bhookh.cli.app import app
from bhookh.config import BhookhSettings, LangSmithAgentEnvironment
from bhookh.mcp.client import CartSnapshot
from bhookh.models.comparison import (
    CouponApplied,
    FoodQuery,
    LandedCostBreakdown,
    MatchedItemLine,
    PlatformQuote,
    PlatformQuoteStatus,
    QueryIntent,
    RequestedItem,
)
from bhookh.observability.anonymizer import create_bhookh_anonymizer

runner = CliRunner()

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
    """Offline fake ``requests.Session`` capturing every LangSmith HTTP request."""

    def __init__(self, *, fail_transport: bool = False) -> None:
        super().__init__()
        self.calls: list[dict[str, Any]] = []
        self.fail_transport = fail_transport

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
        if self.fail_transport:
            raise requests.ConnectionError("Simulated LangSmith transport outage")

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


class _FakeUsageChatModel(BaseChatModel):
    """Minimal offline chat model emitting deterministic ``usage_metadata``."""

    parsed_query: FoodQuery

    @property
    def _llm_type(self) -> str:
        return "fake-google-genai"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        del messages, stop, run_manager, kwargs
        msg = AIMessage(
            content=self.parsed_query.model_dump_json(),
            usage_metadata={
                "input_tokens": 120,
                "output_tokens": 45,
                "total_tokens": 165,
            },
            response_metadata={"model_name": "gemini-2.5-flash"},
        )
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def with_structured_output(self, schema: Any, **kwargs: Any) -> Any:
        del schema, kwargs
        model = self

        class _StructuredRunnable:
            async def ainvoke(self, messages: list[BaseMessage], **inner_kwargs: Any) -> FoodQuery:
                await model.ainvoke(messages, **inner_kwargs)
                return model.parsed_query

        return _StructuredRunnable()


def _install_mock_langsmith_client(
    monkeypatch: pytest.MonkeyPatch,
    session: _CapturingSession,
    *,
    auto_batch_tracing: bool = False,
) -> list[ls.Client]:
    """Patch ``ls.Client`` inside ``bhookh.observability.tracing`` to stay 100% offline."""
    created: list[ls.Client] = []
    real_client_cls = ls.Client

    def _offline_client(**kwargs: Any) -> ls.Client:
        kwargs["session"] = session
        kwargs["info"] = STATIC_SERVER_INFO
        kwargs["auto_batch_tracing"] = auto_batch_tracing
        kwargs.setdefault("anonymizer", create_bhookh_anonymizer())
        client = real_client_cls(**kwargs)
        created.append(client)
        return client

    monkeypatch.setattr("bhookh.observability.tracing.ls.Client", _offline_client)
    return created


def _quote(
    platform: Platform,
    restaurant: str,
    final_payable: str,
    *,
    coupon_code: str = "BHOOKH50",
) -> PlatformQuote:
    return PlatformQuote(
        platform=platform,
        status=PlatformQuoteStatus.AVAILABLE,
        restaurant_name=restaurant,
        branch_locality="Koramangala",
        rating=4.5,
        distance_km=2.1,
        eta_minutes="25-30 mins",
        items=[
            MatchedItemLine(
                requested_name="Chicken Biryani",
                platform_item_name="Meghana Chicken Biryani",
                quantity=1,
                unit_price_inr=Decimal("320.00"),
                variant="Full",
                is_veg=False,
            )
        ],
        cost=LandedCostBreakdown(
            item_subtotal_inr=Decimal("320.00"),
            packaging_fee_inr=Decimal("20.00"),
            delivery_fee_inr=Decimal("30.00"),
            platform_fee_inr=Decimal("10.00"),
            taxes_gst_inr=Decimal("18.00"),
            coupon=CouponApplied(code=coupon_code, discount_inr=Decimal("50.00")),
            final_payable_inr=Decimal(final_payable),
        ),
        cart_url=(
            "https://www.swiggy.com/checkout"
            if platform is Platform.SWIGGY
            else "https://www.zomato.com/cart"
        ),
    )


def _patch_full_graph_workflow(
    monkeypatch: pytest.MonkeyPatch,
    *,
    parsed_query: FoodQuery | None = None,
    with_pii_addresses: bool = False,
) -> None:
    """Patch MCP sessions, saved locations, and LLM agents so the real graph & helper spans run."""
    parsed = parsed_query or FoodQuery(
        raw_query="Chicken Biryani from Meghana Foods",
        intent=QueryIntent.SPECIFIC_DISH,
        restaurant_name="Meghana Foods",
        items=[RequestedItem(name="Chicken Biryani", quantity=1)],
    )
    fake_llm = _FakeUsageChatModel(parsed_query=parsed)

    @asynccontextmanager
    async def _fake_session(_platform: Platform, settings: BhookhSettings):
        del settings
        yield MagicMock()

    async def _fake_locations(platform: Platform, _session: object) -> list[DeliveryLocation]:
        if with_pii_addresses:
            return [
                DeliveryLocation(
                    platform=platform,
                    address_id=f"{platform.value}-addr-1234567890",
                    label="Home",
                    formatted_address=(
                        "Flat 402, Prestige Shantiniketan, 3rd Floor, Whitefield, "
                        "Bengaluru 560048, phone +91 9876501234, foodie@example.com"
                    ),
                    building_or_society="Prestige Shantiniketan",
                    is_default=True,
                )
            ]
        return [
            DeliveryLocation(
                platform=platform,
                address_id=f"{platform.value}-addr-1",
                label="Home",
                formatted_address="Flat 402, Prestige Shantiniketan, Whitefield, 560048",
                building_or_society="Prestige Shantiniketan",
                is_default=True,
            )
        ]

    async def _fake_load_tools(
        _platform: Platform,
        _session: object,
        cart_snapshot: CartSnapshot,
    ) -> list[object]:
        cart_snapshot.cart_id = "cart-123"
        return []

    def _fake_create_agent(*, system_prompt: str, **kwargs: Any) -> MagicMock:
        del kwargs
        platform = Platform.SWIGGY if "Swiggy Food" in system_prompt else Platform.ZOMATO
        price = "348.00" if platform is Platform.SWIGGY else "372.00"
        quote = _quote(platform, "Meghana Foods", price)
        agent = MagicMock()
        agent.ainvoke = AsyncMock(
            return_value={"structured_response": SinglePlatformQuoteOutput(quote=quote)}
        )
        return agent

    monkeypatch.setattr("bhookh.agent.nodes.build_default_model", lambda **_: fake_llm)
    monkeypatch.setattr("bhookh.agent.nodes.open_platform_mcp_session", _fake_session)
    monkeypatch.setattr("bhookh.agent.nodes._fetch_saved_locations", _fake_locations)
    monkeypatch.setattr("bhookh.agent.nodes.load_filtered_platform_tools", _fake_load_tools)
    monkeypatch.setattr("bhookh.agent.nodes.create_agent", _fake_create_agent)


def _post_runs(session: _CapturingSession) -> list[dict[str, Any]]:
    return [
        c["json"]
        for c in session.calls
        if c["method"] == "POST" and c["url"].endswith("/runs") and isinstance(c["json"], dict)
    ]


def _patch_runs(session: _CapturingSession) -> list[dict[str, Any]]:
    return [
        c["json"]
        for c in session.calls
        if c["method"] == "PATCH" and "/runs/" in c["url"] and isinstance(c["json"], dict)
    ]


def test_cli_compare_disabled_emits_zero_telemetry_and_clean_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T014/T022: Tracing disabled makes zero LangSmith calls and preserves pure --json stdout."""
    session = _CapturingSession()
    _install_mock_langsmith_client(monkeypatch, session)
    _patch_full_graph_workflow(monkeypatch)

    env_before = dict(os.environ)
    res = runner.invoke(app, ["compare", "Chicken Biryani from Meghana Foods", "--json"])

    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["comparisons"][0]["cheaper_platform"] == "swiggy"
    assert payload["comparisons"][0]["savings_inr"] == "24.00"
    assert "trace_id" not in payload
    assert session.calls == []
    assert dict(os.environ) == env_before


def test_cli_compare_enabled_traces_full_hierarchy_helper_spans_metadata_and_flushes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T014/T022/T027: Full CLI compare trace on APAC with helper spans, tags, metadata, usage, and flush."""
    session = _CapturingSession()
    _install_mock_langsmith_client(monkeypatch, session)
    _patch_full_graph_workflow(monkeypatch, with_pii_addresses=True)

    secret_key = "lsv2_pt_super_secret_e2e_key_9999"
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", secret_key)

    flush_calls: list[float] = []
    real_flush = __import__(
        "bhookh.observability.tracing", fromlist=["flush_tracing"]
    ).flush_tracing

    def _spy_flush(timeout: float = 5.0) -> None:
        flush_calls.append(timeout)
        real_flush(timeout=timeout)

    monkeypatch.setattr("bhookh.cli.compare_cmd.flush_tracing", _spy_flush)

    res = runner.invoke(app, ["compare", "Chicken Biryani from Meghana Foods", "--json"])

    assert res.exit_code == 0
    assert flush_calls == [5.0]

    # Pure JSON stdout with zero secret leakage
    payload = json.loads(res.stdout)
    assert payload["comparisons"][0]["savings_inr"] == "24.00"
    assert secret_key not in res.stdout
    assert secret_key not in res.stderr

    posts = _post_runs(session)
    patches = _patch_runs(session)
    assert posts

    # APAC endpoint by default
    run_urls = {c["url"] for c in session.calls if c["url"].endswith("/runs")}
    assert run_urls == {"https://apac.api.smith.langchain.com/runs"}

    # Root run and uniform trace_id + agent addressing
    root_posts = [p for p in posts if p["name"] == "bhookh.compare"]
    assert len(root_posts) == 1
    root_id = root_posts[0]["id"]
    assert UUID(root_id).version == 7

    for post in posts:
        assert post["trace_id"] == root_id
        assert post["address"] == "lrn:agents/bhookh/environments/local"
        assert post.get("session_name") is None

    # Required stage + deterministic helper operation names
    run_names = {p["name"] for p in posts}
    assert {
        "bhookh.compare",
        "parse_query",
        "swiggy_node",
        "zomato_node",
        "synthesize",
        "bhookh.resolve_delivery_location",
        "bhookh.compute_winner_and_savings",
    } <= run_names

    # Root PATCH carries post-run tags and non-PII outcome metadata
    root_patches = [
        p for p in patches if p.get("id") == root_id or p.get("name") == "bhookh.compare"
    ]
    assert root_patches
    root_patch = root_patches[-1]
    assert set(root_patch["tags"]) >= {
        "entrypoint:cli",
        "env:local",
        "model:google_genai:gemini-2.5-flash",
        "intent:specific_dish",
        "platform:swiggy",
        "platform:zomato",
    }
    meta = root_patch["extra"]["metadata"]
    assert meta["app"] == "bhookh"
    assert meta["entrypoint"] == "cli"
    assert meta["has_address_override"] is False
    assert meta["address_label"] == "Home"
    assert "Prestige" not in str(meta["address_label"])
    assert meta["query_intent"] == "specific_dish"
    assert meta["winner"] == "swiggy"
    assert meta["savings_inr"] == "24.00"
    assert isinstance(meta["savings_inr"], str)
    assert meta["swiggy_status"] == "available"
    assert meta["zomato_status"] == "available"
    assert meta["clarification_needed"] is False

    # LLM run carries usage_metadata and timing
    llm_patches = [p for p in patches if p.get("run_type") == "llm"]
    assert llm_patches
    serialized_llm = json.dumps(llm_patches)
    assert '"input_tokens": 120' in serialized_llm
    assert '"output_tokens": 45' in serialized_llm
    assert '"total_tokens": 165' in serialized_llm
    assert llm_patches[0].get("end_time") is not None

    # Secret & PII redaction across all captured wire payloads
    serialized_all = json.dumps([c["json"] for c in session.calls if isinstance(c["json"], dict)])
    assert secret_key not in serialized_all
    assert "9876501234" not in serialized_all
    assert "foodie@example.com" not in serialized_all
    assert "1234567890" in serialized_all
    assert "BHOOKH50" in serialized_all


@pytest.mark.parametrize(
    ("endpoint", "agent_env", "expected_address"),
    [
        (
            "https://api.smith.langchain.com",
            "production",
            "lrn:agents/bhookh/environments/production",
        ),
        (
            "https://eu.api.smith.langchain.com",
            "staging",
            "lrn:agents/bhookh/environments/staging",
        ),
    ],
)
@pytest.mark.asyncio
async def test_region_and_environment_overrides_route_to_configured_endpoint(
    monkeypatch: pytest.MonkeyPatch,
    endpoint: str,
    agent_env: LangSmithAgentEnvironment,
    expected_address: str,
) -> None:
    """T014: US/EU LANGSMITH_ENDPOINT and LANGSMITH_AGENT_ENVIRONMENT route accurately."""
    session = _CapturingSession()
    _install_mock_langsmith_client(monkeypatch, session)
    _patch_full_graph_workflow(monkeypatch)

    settings = BhookhSettings(
        langsmith_tracing=True,
        langsmith_api_key=SecretStr("lsv2_pt_region_test_key"),
        langsmith_endpoint=endpoint,
        langsmith_agent_environment=agent_env,
    )

    result = await run_comparison(
        "Chicken Biryani from Meghana Foods",
        swiggy_address_id="swiggy-addr-1",
        zomato_address_id=None,
        address_hint_override=None,
        model_name=settings.model,
        settings=settings,
        entrypoint="cli",
        thread_id=None,
    )

    assert result.comparisons[0].cheaper_platform is Platform.SWIGGY
    run_urls = {c["url"] for c in session.calls if c["url"].endswith("/runs")}
    assert run_urls == {f"{endpoint}/runs"}
    posts = _post_runs(session)
    assert posts
    assert all(p["address"] == expected_address for p in posts)
    root_post = next(p for p in posts if p["name"] == "bhookh.compare")
    assert root_post["extra"]["metadata"]["has_address_override"] is True


def test_chat_multi_turn_reuses_single_thread_id_and_flushes_on_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T014/T027: Multi-turn chat shares one UUIDv7 thread_id across turns and flushes on exit."""
    session = _CapturingSession()
    _install_mock_langsmith_client(monkeypatch, session)
    _patch_full_graph_workflow(monkeypatch)

    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2_pt_chat_secret_key")

    flush_calls: list[float] = []
    monkeypatch.setattr(
        "bhookh.cli.compare_cmd.flush_tracing",
        lambda timeout=5.0: flush_calls.append(timeout),
    )

    script = "\n".join(
        [
            "Chicken Biryani from Meghana Foods",
            "Mutton Biryani from Meghana Foods",
            "/exit",
        ]
    )
    res = runner.invoke(app, ["chat"], input=script + "\n")

    assert res.exit_code == 0
    assert flush_calls == [5.0]

    posts = _post_runs(session)
    roots = [p for p in posts if p["name"] == "bhookh.compare"]
    assert len(roots) == 2
    assert roots[0]["id"] != roots[1]["id"]

    thread_ids = {r["extra"]["metadata"]["thread_id"] for r in roots}
    assert len(thread_ids) == 1
    shared_tid = next(iter(thread_ids))
    assert UUID(shared_tid).version == 7
    assert all("entrypoint:chat" in r["tags"] for r in roots)


@pytest.mark.parametrize(
    ("env_overrides", "expected_fragment"),
    [
        ({"LANGSMITH_TRACING": "true"}, "LANGSMITH_API_KEY"),
        (
            {
                "LANGSMITH_TRACING": "true",
                "LANGSMITH_API_KEY": "lsv2_pt_conflict_key",
                "LANGSMITH_PROJECT": "legacy-project",
            },
            "LANGSMITH_PROJECT",
        ),
        (
            {
                "LANGSMITH_TRACING": "true",
                "LANGSMITH_API_KEY": "lsv2_pt_bad_url_key",
                "LANGSMITH_ENDPOINT": "not-a-url",
            },
            "LANGSMITH_ENDPOINT",
        ),
        (
            {
                "LANGSMITH_TRACING": "true",
                "LANGSMITH_API_KEY": "lsv2_pt_" + "0" * 16,
                "LANGSMITH_AGENT_ID": "Invalid_Agent_ID",
            },
            "LANGSMITH_AGENT_ID",
        ),
    ],
)
@pytest.mark.parametrize(
    "cli_args",
    [
        ["compare", "Chicken Biryani", "--json"],
        ["chat"],
        ["serve"],
    ],
)
def test_cli_entrypoints_fail_fast_on_invalid_tracing_config(
    monkeypatch: pytest.MonkeyPatch,
    env_overrides: dict[str, str],
    expected_fragment: str,
    cli_args: list[str],
) -> None:
    """T014: compare, chat, and serve fail fast with exit code 1 on tracing misconfiguration."""
    for key, value in env_overrides.items():
        monkeypatch.setenv(key, value)

    # Ensure serve never boots uvicorn on failure
    monkeypatch.setattr(
        "bhookh.cli.serve_cmd.uvicorn.run",
        lambda *a, **kw: pytest.fail("uvicorn.run must not be called on invalid config"),
    )

    res = runner.invoke(app, cli_args, input="/exit\n")
    assert res.exit_code == 1
    assert expected_fragment in res.stderr
    assert res.stdout == ""
    for val in env_overrides.values():
        if val.startswith("lsv2_"):
            assert val not in res.stderr
            assert val not in res.stdout


def test_transport_outage_isolates_fault_and_preserves_comparison_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """T014: LangSmith network failure does not break comparison execution or --json output."""
    session = _CapturingSession(fail_transport=True)
    _install_mock_langsmith_client(monkeypatch, session, auto_batch_tracing=True)
    _patch_full_graph_workflow(monkeypatch)

    outage_key = "lsv2_pt_" + "9" * 16
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_API_KEY", outage_key)

    res = runner.invoke(app, ["compare", "Chicken Biryani from Meghana Foods", "--json"])

    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["comparisons"][0]["cheaper_platform"] == "swiggy"
    assert payload["comparisons"][0]["savings_inr"] == "24.00"
    assert outage_key not in res.stdout
    assert outage_key not in res.stderr


def test_run_comparison_explicit_signature_and_no_test_hooks() -> None:
    """Constitution II & V: run_comparison requires explicit entrypoint and thread_id."""
    import inspect

    sig = inspect.signature(run_comparison)
    params = sig.parameters
    assert "entrypoint" in params
    assert "thread_id" in params
    assert params["entrypoint"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["entrypoint"].default is inspect.Parameter.empty
    assert params["thread_id"].kind is inspect.Parameter.KEYWORD_ONLY
    assert params["thread_id"].default is inspect.Parameter.empty
