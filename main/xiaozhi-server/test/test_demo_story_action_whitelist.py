import unittest

from core.demo_story.parser import parse_demo_story_response


class TestDemoStoryActionWhitelist(unittest.TestCase):
    def test_invalid_action_will_be_normalized(self):
        raw = """
{
  "stages": [
    {"stage": "\u5f00\u573a\u95ee\u5019", "text": "\u4f60\u597d", "head": "bad_head", "left_hand": "bad_left", "right_hand": "\u8f7b\u6325"}
  ]
}
"""
        stages = parse_demo_story_response(raw, evidence_found=True)
        first = stages[0]
        self.assertIn(first["head"], {"抬头", "低头", "左转", "右转", "回正", "轻点头"})
        self.assertIn(first["left_hand"], {"", "轻抬", "展开", "轻挥", "放下"})
        self.assertEqual(first["right_hand"], "轻挥")


if __name__ == "__main__":
    unittest.main()
