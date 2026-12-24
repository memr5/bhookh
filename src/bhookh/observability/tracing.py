"""Explicit, os.environ-free LangSmith tracing lifecycle and feedback helpers."""

from __future__ import annotations

import logging
import sys
import threading
from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

import langsmith as ls
from langsmith import AgentAddress
from langsmith.run_trees import RunTree
from langsmith.utils import LangSmithError
from urllib3.util import Retry

from bhookh import __version__
from bhookh.auth.models import Platform
from bhookh.config import BhookhSettings
from bhookh.models.comparison import ComparisonResult
from bhookh.observability.anonymizer import create_bhookh_anonymizer, redact_text

logger = logging.getLogger(__name__)

ComparisonEntrypoint = Literal["cli", "chat", "web"]

_ClientConfigKey = tuple[str, str, str | None, bool, bool]

_client_lock = threading.Lock()
_cached_client: ls.Client | None = None
_cached_config_key: _ClientConfigKey | None = None


class TracingDisabledError(RuntimeError):
    """Raised when a tracing-only operation is invoked while LangSmith tracing is off."""


def _format_address_label(result: ComparisonResult) -> str | None:
    """Extract a label-only non-PII address summary from ``ComparisonResult``.

    Never uses ``display_name``, ``formatted_address``, or ``badge`` so building or
    society names never enter trace metadata.

    Args:
        result: Completed comparison result.

    Returns:
        Single label (e.g. ``"Home"``), per-platform label pair (e.g.
        ``"swiggy:Home, zomato:Work"``), or ``None`` when no addresses were resolved.
    """
    if not result.resolved_addresses:
        return None
    ordered_platforms = [
        platform
        for platform in (Platform.SWIGGY, Platform.ZOMATO)
        if platform in result.resolved_addresses
    ]
    labels = [result.resolved_addresses[platform].label for platform in ordered_platforms]
    unique_labels = list(dict.fromkeys(labels))
    if len(unique_labels) == 1:
        return unique_labels[0]
    return ", ".join(
        f"{platform.value}:{result.resolved_addresses[platform].label}"
        for platform in ordered_platforms
    )


@dataclass
class ComparisonTraceHandle:
    """Runtime trace handle yielded by ``comparison_tracing_context``.

    Attributes:
        trace_id: Stringified UUIDv7 root trace ID when tracing is enabled, else ``None``.
        thread_id: Session/thread correlation ID when tracing is enabled, else ``None``.
        run_config: ``RunnableConfig``-compatible dict for ``graph.ainvoke`` / ``graph.astream``.
    """

    trace_id: str | None
    thread_id: str | None
    run_config: dict[str, Any]
    _root_run: RunTree | None = field(default=None, repr=False)

    def record_outcome(self, result: ComparisonResult) -> None:
        """Attach post-run tags and non-PII outcome metadata to the active root trace.

        Mutates the active outer ``bhookh.compare`` ``RunTree`` in-memory before
        ``langsmith.trace(...)`` exits so LangSmith emits one non-blocking background
        multipart patch carrying ``dotted_order`` and ``address``.

        Args:
            result: Completed comparison result to summarize in trace tags and metadata.
        """
        if self.trace_id is None or self._root_run is None:
            return

        tags: list[str] = [f"intent:{result.query.intent.value}"]
        winner: str | None = None
        savings_inr: str | None = None
        swiggy_status: str | None = None
        zomato_status: str | None = None

        if result.comparisons:
            top = result.comparisons[0]
            tags.extend(["platform:swiggy", "platform:zomato"])
            swiggy_status = top.swiggy.status.value
            zomato_status = top.zomato.status.value
            if top.cheaper_platform is not None:
                winner = top.cheaper_platform.value
                savings_inr = str(top.savings_inr) if top.savings_inr is not None else None
            elif top.savings_inr == Decimal("0.00"):
                winner = "tie"
                savings_inr = str(top.savings_inr)

        outcome_metadata: dict[str, Any] = {
            "address_label": _format_address_label(result),
            "query_intent": result.query.intent.value,
            "winner": winner,
            "savings_inr": savings_inr,
            "swiggy_status": swiggy_status,
            "zomato_status": zomato_status,
            "clarification_needed": bool(result.clarification_needed),
        }

        try:
            self._root_run.add_tags(tags)
            self._root_run.add_metadata(outcome_metadata)
        except Exception:
            # Fault-isolation boundary (FR-008): never disrupt a completed comparison.
            logger.warning("Failed to record LangSmith trace outcome metadata.", exc_info=True)

    def record_error(self, message: str) -> None:
        """Record a redacted error message on the active root trace without raising.

        Args:
            message: Human-readable or sanitized error message to attach to the root run.
        """
        if self.trace_id is None or self._root_run is None:
            return
        try:
            self._root_run.end(error=redact_text(message))
        except (LangSmithError, OSError, ValueError, RuntimeError):
            logger.warning("Failed to record LangSmith trace error state.", exc_info=True)


def build_agent_address(settings: BhookhSettings) -> AgentAddress:
    """Build the LangSmith Agent Addressing locator from runtime settings.

    Args:
        settings: Resolved ``BhookhSettings`` instance.

    Returns:
        ``AgentAddress`` formatted as ``lrn:agents/<agent_id>/environments/<env>``.
    """
    return ls.agent_address(settings.langsmith_agent_id, settings.langsmith_agent_environment)


def get_tracing_client(settings: BhookhSettings) -> ls.Client | None:
    """Return the managed thread-safe ``langsmith.Client`` when tracing is enabled.

    Always attaches ``create_bhookh_anonymizer()`` even when ``langsmith_hide_inputs``
    and/or ``langsmith_hide_outputs`` are ``True`` so run ``error`` and ``metadata``
    surfaces remain scrubbed in all modes.

    Args:
        settings: Resolved ``BhookhSettings`` instance.

    Returns:
        Cached ``langsmith.Client`` instance when tracing is enabled, otherwise ``None``.
    """
    global _cached_client, _cached_config_key

    if not settings.langsmith_tracing:
        return None

    api_key = (
        settings.langsmith_api_key.get_secret_value()
        if settings.langsmith_api_key is not None
        else ""
    )
    config_key: _ClientConfigKey = (
        settings.langsmith_endpoint,
        api_key,
        settings.langsmith_workspace_id,
        settings.langsmith_hide_inputs,
        settings.langsmith_hide_outputs,
    )

    with _client_lock:
        if _cached_client is not None and _cached_config_key == config_key:
            return _cached_client

        client_kwargs: dict[str, Any] = {
            "api_url": settings.langsmith_endpoint,
            "api_key": api_key,
            "timeout_ms": (2000, 3000),
            "retry_config": Retry(
                total=1,
                connect=1,
                read=1,
                backoff_factor=0.2,
                status_forcelist=[429, 502, 503, 504],
            ),
            "hide_inputs": settings.langsmith_hide_inputs,
            "hide_outputs": settings.langsmith_hide_outputs,
            "anonymizer": create_bhookh_anonymizer(),
        }
        if settings.langsmith_workspace_id is not None:
            client_kwargs["workspace_id"] = settings.langsmith_workspace_id

        _cached_client = ls.Client(**client_kwargs)
        _cached_config_key = config_key
        return _cached_client


def reset_tracing_client() -> None:
    """Clear the cached managed ``langsmith.Client`` without issuing network calls."""
    global _cached_client, _cached_config_key
    with _client_lock:
        _cached_client = None
        _cached_config_key = None


def flush_tracing(timeout: float = 5.0) -> None:
    """Flush queued traces and feedback batches on the managed ``langsmith.Client``.

    Bounds worst-case wait to ``timeout`` seconds, cleans up the cached client so
    non-daemon background threads cannot hang process exit, and isolates observability
    transport or timeout errors so CLI exits and server shutdown never fail or write
    to stdout.

    Args:
        timeout: Maximum seconds to wait for background batches to flush.
    """
    global _cached_client, _cached_config_key
    with _client_lock:
        client = _cached_client
        _cached_client = None
        _cached_config_key = None
    if client is None:
        return

    try:
        client.flush(timeout=timeout)
    except (LangSmithError, TimeoutError, OSError, RuntimeError):
        logger.warning("LangSmith trace flush did not complete cleanly.", exc_info=True)
    finally:
        cleanup = getattr(client, "cleanup", None)
        if callable(cleanup):
            try:
                cleanup(timeout=0)
            except (LangSmithError, TimeoutError, OSError, RuntimeError):
                logger.warning("LangSmith client cleanup did not complete cleanly.", exc_info=True)


@contextmanager
def comparison_tracing_context(
    *,
    settings: BhookhSettings,
    entrypoint: ComparisonEntrypoint,
    model_name: str,
    has_address_override: bool,
    thread_id: str | None = None,
) -> Generator[ComparisonTraceHandle]:
    """Activate or deterministically suppress LangSmith tracing for one comparison.

    Never mutates ``os.environ``. When tracing is disabled, enters
    ``langsmith.tracing_context(enabled=False)`` so ambient shell variables cannot
    silently export traces. When tracing is enabled, nests an outer
    ``bhookh.compare`` root run inside ``langsmith.tracing_context(...)``.

    Args:
        settings: Resolved ``BhookhSettings`` instance.
        entrypoint: Origin entrypoint (``"cli"``, ``"chat"``, or ``"web"``).
        model_name: Effective ``provider:model`` identifier for this comparison.
        has_address_override: Whether the caller supplied an explicit address override/hint.
        thread_id: Optional session/thread correlation ID (generates a fresh UUIDv7 if omitted).

    Yields:
        ``ComparisonTraceHandle`` bound to the active root run (or a no-op handle when off).
    """
    if not settings.langsmith_tracing:
        with ls.tracing_context(enabled=False):
            yield ComparisonTraceHandle(trace_id=None, thread_id=None, run_config={})
        return

    stack = ExitStack()
    try:
        client = get_tracing_client(settings)
        if client is None:
            with ls.tracing_context(enabled=False):
                yield ComparisonTraceHandle(trace_id=None, thread_id=None, run_config={})
            return

        address = build_agent_address(settings)
        root_run_id = ls.uuid7()
        resolved_thread_id = thread_id or str(ls.uuid7())

        pre_run_tags = [
            f"entrypoint:{entrypoint}",
            f"env:{settings.langsmith_agent_environment}",
            f"model:{model_name}",
        ]
        pre_run_metadata: dict[str, Any] = {
            "app": "bhookh",
            "app_version": __version__,
            "entrypoint": entrypoint,
            "model": model_name,
            "thread_id": resolved_thread_id,
            "has_address_override": has_address_override,
        }

        stack.enter_context(
            ls.tracing_context(
                enabled=True,
                client=client,
                address=address,
                tags=pre_run_tags,
                metadata=pre_run_metadata,
            )
        )
        root_run = stack.enter_context(
            ls.trace(
                "bhookh.compare",
                run_type="chain",
                run_id=root_run_id,
                client=client,
            )
        )
    except (LangSmithError, OSError, ValueError, RuntimeError):
        try:
            stack.close()
        except (LangSmithError, OSError, ValueError, RuntimeError):
            logger.warning("Failed to unwind partial LangSmith tracing setup.", exc_info=True)
        logger.warning("LangSmith tracing setup failed; continuing without tracing.", exc_info=True)
        with ls.tracing_context(enabled=False):
            yield ComparisonTraceHandle(trace_id=None, thread_id=None, run_config={})
        return

    try:
        yield ComparisonTraceHandle(
            trace_id=str(root_run_id),
            thread_id=resolved_thread_id,
            run_config={"metadata": {"thread_id": resolved_thread_id}},
            _root_run=root_run,
        )
    finally:
        exc_info = sys.exc_info()
        try:
            stack.__exit__(*exc_info)
        except (LangSmithError, OSError, ValueError, RuntimeError):
            logger.warning("LangSmith tracing teardown failed.", exc_info=True)


def record_user_feedback(
    settings: BhookhSettings,
    *,
    trace_id: UUID,
    score: Literal[0, 1],
    comment: str | None = None,
) -> str:
    """Record thumbs up/down feedback linked to a comparison trace in LangSmith.

    Scrubs any optional ``comment`` via ``redact_text`` prior to submission because
    ``Client.create_feedback`` bypasses ``client._anonymizer``. Always passes
    ``address=build_agent_address(settings)`` alongside ``trace_id=``.

    Args:
        settings: Resolved ``BhookhSettings`` instance.
        trace_id: Root comparison trace UUID returned in the SSE ``result`` frame.
        score: Binary user rating (``1`` = thumbs up, ``0`` = thumbs down).
        comment: Optional user comment (redacted before export).

    Returns:
        Stringified UUID of the created LangSmith feedback record.

    Raises:
        TracingDisabledError: If LangSmith tracing is disabled in ``settings``.
    """
    if not settings.langsmith_tracing:
        msg = "Feedback recording is unavailable because LangSmith tracing is disabled."
        raise TracingDisabledError(msg)

    client = get_tracing_client(settings)
    if client is None:
        msg = "Feedback recording is unavailable because LangSmith tracing is disabled."
        raise TracingDisabledError(msg)

    clean_comment = redact_text(comment) if comment is not None else None
    feedback = client.create_feedback(
        key="user_rating",
        score=score,
        comment=clean_comment,
        trace_id=trace_id,
        address=build_agent_address(settings),
    )
    return str(feedback.id)
