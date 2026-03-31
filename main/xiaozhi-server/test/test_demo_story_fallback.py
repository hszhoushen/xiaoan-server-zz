import unittest

from core.demo_story.parser import parse_demo_story_response


class TestDemoStoryFallback(unittest.TestCase):
    def test_no_evidence_fallback(self):
        stages = parse_demo_story_response("", evidence_found=False)
        self.assertEqual(len(stages), 5)
        joined = "".join(x["text"] for x in stages)
        self.assertIn("我目前没有在知识库中找到足够依据", joined)


if __name__ == "__main__":
    unittest.main()
