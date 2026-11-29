"""Persistent local plain-text conversation logs for the web Agent."""
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
from threading import Lock
from uuid import uuid4

_CURRENT_TURN = ContextVar("pokelab_conversation_log_turn", default=None)
_APPEND_LOCK = Lock()
_CONVERSATION_ID = re.compile(r"^[a-f0-9]{32}$")
_REDACTED = "[REDACTED PROVIDER SECRET]"


def _text(value):
    if isinstance(value, str):
        rendered = value
    else:
        rendered = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, default=str)
    try:
        from .agent_providers import secret_forms
        secrets = sorted((secret for secret in secret_forms() if secret), key=len, reverse=True)
    except Exception:
        return "[content omitted because credential redaction was unavailable]"
    for secret in secrets:
        rendered = rendered.replace(secret, _REDACTED)
    return rendered


def record_provider_call(selection, response):
    """Capture only provider/model metadata and returned text, never request envelopes."""
    turn = _CURRENT_TURN.get()
    if turn is None:
        return
    turn.provider_calls.append({
        "provider": getattr(selection, "provider", "unknown"),
        "model": getattr(selection, "model", "unknown"),
        "status": getattr(response, "status", "unknown"),
        "finish_reason": getattr(response, "finish_reason", None),
        "latency_ms": getattr(response, "latency_ms", None),
        "input_tokens": getattr(response, "input_tokens", None),
        "output_tokens": getattr(response, "output_tokens", None),
        "text": getattr(response, "text", "") or "",
    })


class ConversationLogger:
    """Append each conversational Agent turn to one local UTF-8 text file."""

    def __init__(self, directory):
        self.directory = Path(directory)

    def capture(self, request):
        return _TurnCapture(self, request)

    def _append(self, turn):
        result = turn.result if isinstance(turn.result, dict) else {}
        candidate = result.get("conversation_id") or turn.conversation_id
        conversation_id = candidate if isinstance(candidate, str) and _CONVERSATION_ID.fullmatch(candidate) else turn.fallback_id
        path = self.directory / (conversation_id + ".txt")
        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        safe_result = {
            key: result[key]
            for key in ("status", "reason", "answer", "execution", "contract_diagnostics", "context_diagnostics")
            if key in result
        }
        lines = [
            "=== Turn " + timestamp + " UTC ===",
            "Conversation ID: " + conversation_id,
            "",
            "User:",
            _text(turn.question),
            "",
        ]
        if turn.provider_calls:
            for index, call in enumerate(turn.provider_calls, 1):
                metadata = {key: value for key, value in call.items() if key != "text"}
                lines.extend([
                    "Provider call " + str(index) + ":",
                    _text(metadata),
                    "Raw model response:",
                    _text(call["text"]) if call["text"] else "[No response text was retained by the provider adapter.]",
                    "",
                ])
        else:
            lines.extend(["Provider calls: none", ""])
        lines.extend([
            "PokéLab result:",
            _text(safe_result),
            "",
            "=== End turn ===",
            "",
        ])
        block = "\n".join(lines)
        with _APPEND_LOCK:
            self.directory.mkdir(parents=True, exist_ok=True)
            new_file = not path.exists()
            with path.open("a", encoding="utf-8", newline="\n") as log:
                if new_file:
                    log.write("PokéLab conversation transcript\n")
                    log.write("Local UTF-8 text log. No system prompt, evidence envelope, provider headers, credentials, or exception text is stored.\n")
                    log.write("Delete this file to remove the retained conversation.\n\n")
                log.write(block)


class _TurnCapture:
    def __init__(self, logger, request):
        self.logger = logger
        self.question = request.question
        self.conversation_id = request.conversation_id
        self.fallback_id = uuid4().hex
        self.provider_calls = []
        self.result = None
        self._token = None

    def __enter__(self):
        self._token = _CURRENT_TURN.set(self)
        return self

    def finish(self, result):
        self.result = result

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is not None:
            self.result = {"status": "internal_processing_failure", "answer": None}
        elif self.result is None:
            self.result = {"status": "internal_processing_failure", "answer": None}
        try:
            self.logger._append(self)
        except Exception:
            # Logging is best-effort and must never change the Agent response.
            logging.getLogger(__name__).warning("conversation_log_write_failed")
        finally:
            if self._token is not None:
                _CURRENT_TURN.reset(self._token)
        return False
