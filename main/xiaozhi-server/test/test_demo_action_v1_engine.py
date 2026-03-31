import unittest

from core.demo_action_v1.engine import DemoActionV1Engine


class TestDemoActionV1Engine(unittest.TestCase):
    def setUp(self):
        self.engine = DemoActionV1Engine.from_default()
        self.engine.reset_story()
        self.engine.cooldown_ms = 0

    def test_stage_default_on_first_sentence(self):
        action = self.engine.resolve(
            stage="\u6545\u4e8b\u91cd\u70b9",
            text="\u8fd9\u662f\u5173\u952e\u70b9",
            is_stage_first_sentence=True,
            is_story_last_sentence=False,
        )
        self.assertEqual(action["head"], "\u8f7b\u70b9\u5934")
        self.assertEqual(action["left_hand"], "\u5c55\u5f00")
        self.assertEqual(action["right_hand"], "\u5c55\u5f00")

    def test_semantic_on_non_first_sentence(self):
        action = self.engine.resolve(
            stage="\u6545\u4e8b\u5f00\u59cb",
            text="\u8fd9\u90e8\u5206\u7279\u522b\u5173\u952e",
            is_stage_first_sentence=False,
            is_story_last_sentence=False,
        )
        self.assertEqual(action["head"], "\u8f7b\u70b9\u5934")
        self.assertEqual(action["left_hand"], "\u5c55\u5f00")
        self.assertEqual(action["right_hand"], "\u5c55\u5f00")

    def test_transition_force_head_next_sentence(self):
        first = self.engine.resolve(
            stage="\u6545\u4e8b\u5f00\u59cb",
            text="\u4f46\u662f\u540e\u6765\u53d1\u751f\u4e86\u53d8\u5316",
            is_stage_first_sentence=False,
            is_story_last_sentence=False,
        )
        second = self.engine.resolve(
            stage="\u6545\u4e8b\u5f00\u59cb",
            text="\u63a5\u7740\u5f80\u4e0b\u8bf4",
            is_stage_first_sentence=False,
            is_story_last_sentence=False,
        )
        self.assertEqual(first["head"], "\u5de6\u8f6c")
        self.assertEqual(second["head"], "\u56de\u6b63")

    def test_goodbye_last_sentence_guard(self):
        action = self.engine.resolve(
            stage="\u518d\u89c1",
            text="\u8c22\u8c22\u4f60",
            is_stage_first_sentence=False,
            is_story_last_sentence=True,
        )
        self.assertEqual(action["head"], "\u56de\u6b63")
        self.assertEqual(action["left_hand"], "\u8f7b\u6325")
        self.assertEqual(action["right_hand"], "\u8f7b\u6325")


if __name__ == "__main__":
    unittest.main()
