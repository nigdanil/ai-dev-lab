import copy
import unittest
from pathlib import Path
from orchestrator.__main__ import load_tasks, validate_task


class TaskValidationTests(unittest.TestCase):
    def setUp(self):
        self.task = load_tasks(Path(__file__).resolve().parents[1])[0]

    def test_initial_task_valid(self):
        self.assertEqual(self.task["task_id"], "DEV-001")

    def test_reject_protected_paths(self):
        for path in ["../secret", "backend/../tests/test_task_contract.py", "tests/test_task_contract.py", "backend/.env", "backend/key.pem", "/etc/passwd", "backend/./main.go"]:
            with self.subTest(path=path):
                bad = copy.deepcopy(self.task)
                bad["allowed_paths"].append(path)
                with self.assertRaises(ValueError):
                    validate_task(bad, "DEV-001.json")

    def test_reject_unregistered_command(self):
        bad = copy.deepcopy(self.task)
        bad["acceptance"][0]["command_id"] = "run_any_shell"
        with self.assertRaises(ValueError):
            validate_task(bad, "DEV-001.json")

    def test_reject_large_retry_budget(self):
        bad = copy.deepcopy(self.task)
        bad["max_attempts"] = 100
        with self.assertRaises(ValueError):
            validate_task(bad, "DEV-001.json")

    def test_reject_wrong_task_filename(self):
        with self.assertRaises(ValueError):
            validate_task(self.task, "DEV-999.json")
