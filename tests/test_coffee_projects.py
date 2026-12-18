import unittest
from scripts.coffee_projects import stage_of

class TestStage(unittest.TestCase):
    def test_closed(self):
        self.assertEqual(stage_of({"state":"CLOSED","body":"<!-- coffee-status: Queue -->"}), "Done")
    def test_review(self):
        self.assertEqual(stage_of({"state":"OPEN","body":"# Task\n<!-- coffee-status: In review -->\n"}), "In review")
    def test_invalid_or_duplicate(self):
        self.assertEqual(stage_of({"state":"OPEN","body":"<!-- coffee-status: arbitrary -->"}), "Queue")
        self.assertEqual(stage_of({"state":"OPEN","body":"<!-- coffee-status: Done -->\n<!-- coffee-status: Queue -->"}), "Queue")
