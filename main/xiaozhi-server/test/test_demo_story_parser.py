import unittest

from core.demo_story.parser import parse_demo_story_response, format_demo_story_display_text


class TestDemoStoryParser(unittest.TestCase):
    def test_parse_complete_json(self):
        raw = """
{
  "stages": [
    {"stage": "\u5f00\u573a\u95ee\u5019", "text": "\u4f60\u597d\u5440", "head": "\u62ac\u5934", "left_hand": "", "right_hand": "\u8f7b\u6325"},
    {"stage": "\u6545\u4e8b\u5f00\u59cb", "text": "\u6545\u4e8b\u6162\u6162\u5f00\u59cb", "head": "\u5de6\u8f6c", "left_hand": "\u8f7b\u62ac", "right_hand": ""},
    {"stage": "\u6545\u4e8b\u91cd\u70b9", "text": "\u6838\u5fc3\u89c2\u70b9\u5728\u8fd9\u91cc", "head": "\u8f7b\u70b9\u5934", "left_hand": "", "right_hand": "\u5c55\u5f00"},
    {"stage": "\u6545\u4e8b\u7ed3\u5c3e", "text": "\u6536\u675f\u4e0e\u7559\u767d", "head": "\u56de\u6b63", "left_hand": "", "right_hand": "\u653e\u4e0b"},
    {"stage": "\u518d\u89c1", "text": "\u8c22\u8c22\u4f60\u542c\u6211\u8bb2", "head": "\u8f7b\u70b9\u5934", "left_hand": "\u8f7b\u6325", "right_hand": ""}
  ]
}
"""
        stages = parse_demo_story_response(raw, max_chars_per_stage=50, evidence_found=True)
        self.assertEqual(len(stages), 5)
        self.assertEqual(stages[0]["stage"], "开场问候")
        self.assertEqual(stages[2]["stage"], "故事重点")
        self.assertEqual(stages[2]["right_hand"], "展开")

    def test_format_output(self):
        stages = parse_demo_story_response("", evidence_found=False)
        text = format_demo_story_display_text(stages)
        self.assertIn("【开场问候】", text)
        self.assertIn("动作：", text)


if __name__ == "__main__":
    unittest.main()
