import asyncio
import json
import unittest

from core.utils import textUtils
from config.logger import setup_logging


class _FakeWebSocket:
    def __init__(self):
        self.last_message = None

    async def send(self, message):
        self.last_message = message


class _FakeConn:
    def __init__(self):
        self.websocket = _FakeWebSocket()
        self.session_id = "test_session"
        self.config = {}
        self.logger = setup_logging().bind(tag="TEST")


class TestEmotionPayload(unittest.TestCase):
    def test_send_emotion_includes_action_state(self):
        conn = _FakeConn()
        asyncio.run(
            textUtils.send_emotion(
                conn, "🙂", "happy", "开心", action_state="wave"
            )
        )
        payload = json.loads(conn.websocket.last_message)
        conn.logger.info(f"TEST_ACTION_STATE payload={payload}")
        self.assertEqual(payload["type"], "llm")
        self.assertEqual(payload["emotion"], "happy")
        self.assertEqual(payload["action_state"], "wave")

    def test_send_emotion_omits_action_state_when_none(self):
        conn = _FakeConn()
        asyncio.run(textUtils.send_emotion(conn, "🙂", "happy", "开心"))
        payload = json.loads(conn.websocket.last_message)
        conn.logger.info(f"TEST_ACTION_STATE payload={payload}")
        self.assertEqual(payload["type"], "llm")
        self.assertEqual(payload["emotion"], "happy")
        self.assertNotIn("action_state", payload)


if __name__ == "__main__":
    unittest.main()
