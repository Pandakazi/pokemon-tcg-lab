import logging
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from pokelab.conversation_logger import ConversationLogger, record_provider_call


class ConversationLoggerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.providers = ModuleType("pokelab.agent_providers")
        self.providers.secret_forms = lambda: ("sk-test-secret",)

    def test_appends_turns_and_redacts_user_provider_and_result_text(self):
        conversation_id = uuid.uuid4().hex
        logger = ConversationLogger(self.directory)
        with patch.dict(sys.modules, {"pokelab.agent_providers": self.providers}):
            with logger.capture(SimpleNamespace(
                question="Question contains sk-test-secret",
                conversation_id=None,
            )) as turn:
                record_provider_call(
                    SimpleNamespace(provider="gemini", model="test-model"),
                    SimpleNamespace(
                        status="ok", finish_reason="stop", latency_ms=12,
                        input_tokens=4, output_tokens=5,
                        text="Provider returned sk-test-secret",
                    ),
                )
                turn.finish({
                    "conversation_id": conversation_id,
                    "status": "ok",
                    "answer": "Answer contains sk-test-secret",
                })
            with logger.capture(SimpleNamespace(
                question="Second turn", conversation_id=conversation_id,
            )) as turn:
                turn.finish({
                    "conversation_id": conversation_id,
                    "status": "ok",
                    "answer": "Second answer",
                })

        transcript = (self.directory / (conversation_id + ".txt")).read_text(
            encoding="utf-8"
        )
        self.assertEqual(transcript.count("=== Turn "), 2)
        self.assertIn("Provider call 1:", transcript)
        self.assertIn("Provider returned [REDACTED PROVIDER SECRET]", transcript)
        self.assertIn("Question contains [REDACTED PROVIDER SECRET]", transcript)
        self.assertIn("Answer contains [REDACTED PROVIDER SECRET]", transcript)
        self.assertIn("Provider calls: none", transcript)
        self.assertNotIn("sk-test-secret", transcript)

    def test_missing_conversation_id_uses_generated_fallback(self):
        logger = ConversationLogger(self.directory)
        with patch.dict(sys.modules, {"pokelab.agent_providers": self.providers}):
            with logger.capture(SimpleNamespace(
                question="Question", conversation_id=None,
            )) as turn:
                fallback_id = turn.fallback_id
                turn.finish({"status": "ok", "answer": "Answer"})
        self.assertTrue((self.directory / (fallback_id + ".txt")).is_file())

    def test_file_write_failure_does_not_change_agent_result(self):
        blocked = self.directory / "not-a-directory"
        blocked.write_text("block", encoding="utf-8")
        logger = ConversationLogger(blocked / "logs")
        with self.assertLogs("pokelab.conversation_logger", level="WARNING") as logs:
            with patch.dict(sys.modules, {"pokelab.agent_providers": self.providers}):
                with logger.capture(SimpleNamespace(
                    question="Question", conversation_id=None,
                )) as turn:
                    turn.finish({"status": "ok", "answer": "Still returned"})
        self.assertIn("conversation_log_write_failed", logs.output[0])


if __name__ == "__main__":
    unittest.main()
