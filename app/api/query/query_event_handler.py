import logging
from threading import Lock
from typing import Any
from uuid import uuid4

from llama_index.core.instrumentation.event_handlers.base import BaseEventHandler
from llama_index.core.instrumentation.events import BaseEvent
from llama_index.core.instrumentation.events.synthesis import GetResponseEndEvent
from llama_index.core.base.response.schema import (
    AsyncStreamingResponse,
    StreamingResponse,
)

logger = logging.getLogger(__name__)


def _truncate_text(text: str, max_length: int = 200) -> str:
    """Return a shortened version of text for status payloads."""
    if not text:
        return ""
    clean_text = text.strip()
    if len(clean_text) <= max_length:
        return clean_text
    return clean_text[: max_length - 3].rstrip() + "..."


def _format_response_preview(response: Any) -> str:
    """Safely format response previews without consuming streaming generators."""
    if isinstance(response, StreamingResponse):
        if response.response_txt is not None:
            return _truncate_text(response.response_txt)
        return "[streaming response]"
    if isinstance(response, AsyncStreamingResponse):
        if response.response_txt is not None:
            return _truncate_text(response.response_txt)
        return "[async streaming response]"
    return _truncate_text(str(response))


class QueryEventHandler(BaseEventHandler):
    """Collect instrumentation events and expose structured status updates."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._events: list[dict[str, Any]] = []
        self._sequence = 0

    def _append_status(self, status: dict[str, Any]) -> None:
        """Store a status update with monotonically increasing sequence."""
        self._sequence += 1
        status["sequence"] = self._sequence
        self._events.append(status)

    def publish_custom_status(
        self,
        *,
        label: str,
        type: str,
        data: dict[str, Any] | None = None,
        status_id: str | None = None,
    ) -> None:
        """Add a custom status entry that bypasses instrumentation mapping."""
        status_payload: dict[str, Any] = {
            "id": status_id or f"custom-{uuid4().hex}",
            "type": type,
            "label": label,
        }
        if data:
            status_payload["data"] = data

        with self._lock:
            self._append_status(status_payload)

    def get_statuses_since(self, sequence: int) -> list[dict[str, Any]]:
        """Return all status updates recorded after the supplied sequence."""
        with self._lock:
            return [
                status.copy()
                for status in self._events
                if status["sequence"] > sequence
            ]

    def reset(self) -> None:
        """Clear all cached statuses and counters."""
        with self._lock:
            self._events.clear()
            self._sequence = 0

    # BaseEventHandler interface -------------------------------------------------
    def handle(self, event: BaseEvent, **kwargs) -> None:
        """Convert events into user-friendly status updates."""
        status = self._build_status_from_event(event)
        if not status:
            return

        with self._lock:
            self._append_status(status)
        logger.debug("[status] %s", status.get("label", status["type"]))

    # Internal helpers ----------------------------------------------------------
    def _build_status_from_event(self, event: BaseEvent) -> dict[str, Any] | None:
        """Return a normalized status payload for an instrumentation event."""
        label, data, status_type = self._format_event(event)
        if label is None:
            return None

        return {
            "id": event.id_,
            "type": status_type,
            "label": label,
            "span_id": event.span_id,
            "timestamp": event.timestamp.isoformat() if event.timestamp else None,
            **({"data": data} if data else {}),
        }

    def _format_event(
        self, event: BaseEvent
    ) -> tuple[str | None, dict[str, Any] | None, str | None]:
        """Produce a human-readable label and supplemental data for an event."""
        data: dict[str, Any] | None = None
        label: str | None = None

        if isinstance(event, GetResponseEndEvent):
            label = "Generating response..."
            data = {
                "response_preview": _format_response_preview(
                    getattr(event, "response", "")
                )
            }
            status_type = "ResponseGenerated"
        else:
            # Ignore all other events for the status timeline.
            return None, None, None

        # Drop empty data structures for cleaner payloads
        if data:
            data = {k: v for k, v in data.items() if v not in (None, "")}
        if data == {}:
            data = None

        return label, data, status_type
