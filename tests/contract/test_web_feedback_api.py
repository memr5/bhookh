"""Contract tests for POST /api/feedback, concurrent Web tab isolation, and lifespan flush."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import MagicMock
from uuid import UUID

import httpx
import langsmith as ls
import pytest
from pydantic import SecretStr
from starlette.testclient import TestClient

from bhookh.config import BhookhSettings
from bhookh.models.comparison import ComparisonResult, FoodQuery, QueryIntent
from bhookh.observability.tracing import build_agent_address
from bhookh.web.app import create_web_app

_SAMPLE_TRACE_UUID = "0194b8c4-7f2a-7c10-9e42-4d8a7b6c1e20"


def _enabled_settings(**overrides: Any) -> BhookhSettings:
    defaults: dict[str, Any] = {
        "langsmith_tracing": True,
        "langsmith_api_key": SecretStr("lsv2_pt_feedback_contract_secret_key"),
    }
    defaults.update(overrides)
    return BhookhSettings(**defaults)


def _parse_sse_events(raw_body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    current_event = "message"
    data_lines: list[str] = []
    for line in raw_body.splitlines():
        if line == "":
            if data_lines:
                events.append((current_event, json.loads("\n".join(data_lines))))
            current_event = "message"
            data_lines = []
        elif line.startswith("event:"):
            current_event = line.split(":", 1)[1].strip()
        elif line.startswith("data:"):
            data_lines.append(line.split(":", 1)[1].strip())
    if data_lines:
        events.append((current_event, json.loads("\n".join(data_lines))))
    return events


class _FakeFeedbackClient:
    """Offline fake ``langsmith.Client`` recording ``create_feedback`` calls."""

    def __init__(self, *, feedback_id: str = "0194b8c5-1102-7a00-8b1e-9c2d3e4f5a60") -> None:
        self.calls: list[dict[str, Any]] = []
        self._feedback_id = feedback_id

    def create_feedback(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        result = MagicMock()
        result.id = self._feedback_id
        return result


class _FakeConcurrentGraph:
    """Offline fake graph recording received config and yielding a minimal result."""

    def __init__(self, delay_s: float = 0.0) -> None:
        self._delay_s = delay_s
        self.received_configs: list[dict[str, Any] | None] = []

    async def astream(
        self,
        state: dict[str, Any],
        *,
        config: dict[str, Any] | None = None,
        stream_mode: str = "updates",
    ) -> AsyncIterator[dict[str, Any]]:
        assert stream_mode == "updates"
        self.received_configs.append(config)
        parsed = FoodQuery(raw_query=state["raw_query"], intent=QueryIntent.SPECIFIC_DISH)
        yield {"parse_query": {"parsed_query": parsed}}
        if self._delay_s > 0:
            await asyncio.sleep(self._delay_s)
        yield {"synthesize": {"result": ComparisonResult(query=parsed)}}


# ---------------------------------------------------------------------------
# POST /api/feedback: 200 OK, PII redaction, address forwarding
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("score", [1, 0])
def test_feedback_endpoint_records_rating_with_redacted_comment_and_address(
    score: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _enabled_settings()
    fake_client = _FakeFeedbackClient()
    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: fake_client,
    )

    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post(
        "/api/feedback",
        json={
            "trace_id": _SAMPLE_TRACE_UUID,
            "score": score,
            "comment": "  Call me at +91 9876543210 or user@example.com — great price!  ",
        },
    )

    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    assert resp.json() == {
        "status": "recorded",
        "feedback_id": "0194b8c5-1102-7a00-8b1e-9c2d3e4f5a60",
    }
    assert len(fake_client.calls) == 1
    call = fake_client.calls[0]
    assert call["key"] == "user_rating"
    assert call["score"] == score
    assert call["trace_id"] == UUID(_SAMPLE_TRACE_UUID)
    assert call["address"] == build_agent_address(settings)
    assert "9876543210" not in call["comment"]
    assert "user@example.com" not in call["comment"]
    assert "[PHONE_REDACTED]" in call["comment"]
    assert "[EMAIL_REDACTED]" in call["comment"]
    assert "great price!" in call["comment"]


def test_feedback_endpoint_accepts_omitted_or_blank_comment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _enabled_settings()
    fake_client = _FakeFeedbackClient()
    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: fake_client,
    )

    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post(
        "/api/feedback",
        json={"trace_id": _SAMPLE_TRACE_UUID, "score": 1, "comment": "   "},
    )
    assert resp.status_code == 200
    assert resp.headers["cache-control"] == "no-store"
    assert fake_client.calls[0]["comment"] is None


# ---------------------------------------------------------------------------
# POST /api/feedback: 422 validation errors
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"trace_id": "", "score": 1},
        {"trace_id": "not-a-uuid", "score": 1},
        {"trace_id": _SAMPLE_TRACE_UUID},
        {"trace_id": _SAMPLE_TRACE_UUID, "score": 2},
        {"trace_id": _SAMPLE_TRACE_UUID, "score": -1},
        {"trace_id": _SAMPLE_TRACE_UUID, "score": True},
        {"trace_id": _SAMPLE_TRACE_UUID, "score": False},
        {"trace_id": _SAMPLE_TRACE_UUID, "score": "1"},
        {"trace_id": _SAMPLE_TRACE_UUID, "score": 1, "comment": "x" * 501},
        {"trace_id": _SAMPLE_TRACE_UUID, "score": 1, "extra_field": "nope"},
    ],
)
def test_feedback_endpoint_validation_errors_return_422(payload: dict[str, Any]) -> None:
    settings = _enabled_settings()
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post("/api/feedback", json=payload)
    assert resp.status_code == 422
    assert resp.headers["cache-control"] == "no-store"


def test_feedback_endpoint_invalid_json_returns_422() -> None:
    settings = _enabled_settings()
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post(
        "/api/feedback",
        content="{broken-json",
        headers={"content-type": "application/json"},
    )
    assert resp.status_code == 422
    assert resp.headers["cache-control"] == "no-store"
    assert resp.json() == {"detail": "Invalid JSON request body."}


# ---------------------------------------------------------------------------
# POST /api/feedback: 503 when tracing disabled & 502 sanitized upstream error
# ---------------------------------------------------------------------------


def test_feedback_endpoint_returns_503_when_tracing_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = BhookhSettings()

    def _forbid_client(*_args: Any, **_kwargs: Any) -> Any:
        msg = "LangSmith client must not be instantiated when tracing is disabled."
        raise AssertionError(msg)

    monkeypatch.setattr("langsmith.Client", _forbid_client)
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post(
        "/api/feedback",
        json={"trace_id": _SAMPLE_TRACE_UUID, "score": 1},
    )
    assert resp.status_code == 503
    assert resp.headers["cache-control"] == "no-store"
    assert resp.json() == {
        "detail": "Feedback recording is unavailable because LangSmith tracing is disabled."
    }


def test_feedback_endpoint_returns_sanitized_502_on_upstream_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _enabled_settings()

    def _boom(*_args: Any, **_kwargs: Any) -> str:
        msg = "LangSmith 500 with lsv2_pt_feedback_contract_secret_key and Bearer tok-xyz"
        raise RuntimeError(msg)

    monkeypatch.setattr("bhookh.web.app.record_user_feedback", _boom)
    app = create_web_app(settings=settings, model_name=settings.model)
    client = TestClient(app)

    resp = client.post(
        "/api/feedback",
        json={"trace_id": _SAMPLE_TRACE_UUID, "score": 0, "comment": "Wrong price"},
    )
    assert resp.status_code == 502
    assert resp.headers["cache-control"] == "no-store"
    assert resp.json() == {"detail": "Could not record feedback right now. Please try again later."}
    assert "lsv2_pt_feedback_contract_secret_key" not in resp.text
    assert "tok-xyz" not in resp.text


# ---------------------------------------------------------------------------
# Concurrent Web tab session_id thread isolation
# ---------------------------------------------------------------------------


async def test_concurrent_web_tabs_isolate_session_id_and_trace_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _enabled_settings()
    fake_ls_client = MagicMock(spec=ls.Client)
    monkeypatch.setattr(
        "bhookh.observability.tracing.get_tracing_client",
        lambda _settings: fake_ls_client,
    )
    graph_a = _FakeConcurrentGraph(delay_s=0.05)
    graph_b = _FakeConcurrentGraph(delay_s=0.01)
    graphs = iter([graph_a, graph_b])
    monkeypatch.setattr(
        "bhookh.web.streaming.build_comparator_graph",
        lambda *, model_name, settings: next(graphs),
    )

    app = create_web_app(settings=settings, model_name=settings.model)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp_a, resp_b = await asyncio.gather(
            client.post(
                "/api/compare",
                json={"query": "Biryani tab A", "session_id": "tab-session-alpha"},
            ),
            client.post(
                "/api/compare",
                json={"query": "Dosa tab B", "session_id": "tab-session-beta"},
            ),
        )

    assert resp_a.status_code == 200
    assert resp_b.status_code == 200
    events_a = _parse_sse_events(resp_a.text)
    events_b = _parse_sse_events(resp_b.text)
    trace_id_a = events_a[-1][1]["trace_id"]
    trace_id_b = events_b[-1][1]["trace_id"]

    assert trace_id_a is not None
    assert trace_id_b is not None
    assert UUID(trace_id_a) != UUID(trace_id_b)
    assert graph_a.received_configs == [{"metadata": {"thread_id": "tab-session-alpha"}}]
    assert graph_b.received_configs == [{"metadata": {"thread_id": "tab-session-beta"}}]


# ---------------------------------------------------------------------------
# Starlette ASGI lifespan shutdown flush
# ---------------------------------------------------------------------------


def test_web_app_lifespan_flushes_tracing_on_shutdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _enabled_settings()
    flush_calls: list[float] = []
    monkeypatch.setattr(
        "bhookh.web.app.flush_tracing",
        lambda *, timeout=5.0: flush_calls.append(timeout),
    )

    app = create_web_app(settings=settings, model_name=settings.model)
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert flush_calls == []

    assert flush_calls == [5.0]
