import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from orchestrator.runner import loopback_endpoint, parse_files, request_model, stage_files

PATHS = ["backend/go.mod", "backend/main.go", "backend/main_test.go"]
FILES = {path: "example\n" for path in PATHS}


class RunnerTests(unittest.TestCase):
    def test_exact_allowlist(self):
        self.assertEqual(parse_files(json.dumps({"files": FILES}), PATHS), FILES)

    def test_output_rejects_extra_path(self):
        with self.assertRaises(ValueError):
            parse_files(json.dumps({"files": {**FILES, "tests/health_contract.py": "changed"}}), PATHS)

    def test_output_rejects_missing_file(self):
        with self.assertRaises(ValueError):
            parse_files(json.dumps({"files": {PATHS[0]: "x"}}), PATHS)

    def test_output_rejects_duplicate_key(self):
        with self.assertRaises(ValueError):
            parse_files('{"files":{"backend/go.mod":"a","backend/go.mod":"b"}}', PATHS)

    def test_fenced_json(self):
        self.assertEqual(parse_files("```json\n" + json.dumps({"files": FILES}) + "\n```", PATHS), FILES)

    def test_reject_remote_model(self):
        for url in ["https://example.com/v1", "http://example.com/v1", "http://127.0.0.1/v2", "http://user@localhost/v1", "http://localhost/v1?x=y"]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                loopback_endpoint(url)
        self.assertEqual(loopback_endpoint("http://127.0.0.1:11434/v1"), ("127.0.0.1", 11434, "/v1/chat/completions"))

    def test_stage_rejects_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                stage_files({"../outside.txt": "bad"}, Path(tmp))

    def test_stage_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            stage_files(FILES, Path(tmp))
            self.assertEqual((Path(tmp) / PATHS[0]).read_text(), "example\n")

    def test_openai_compatible_local_http(self):
        expected = json.dumps({"files": FILES})

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.server.received_path = self.path
                self.server.payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                data = json.dumps({"choices": [{"message": {"content": expected}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            worker = threading.Thread(target=server.handle_request, daemon=True)
            worker.start()
            content = request_model(f"http://127.0.0.1:{server.server_port}/v1", "mock-model", [{"role":"user","content":"task"}], 5)
            worker.join(timeout=5)
            self.assertEqual(content, expected)
            self.assertEqual(server.received_path, "/v1/chat/completions")
            self.assertEqual(server.payload["model"], "mock-model")

    def test_pilot_retries_and_publishes_only_after_success(self):
        from types import SimpleNamespace
        from orchestrator.runner import run_task, ROOT
        task = {"task_id":"DEV-001", "title":"Test", "max_attempts":3, "allowed_paths":PATHS}
        args = SimpleNamespace(task_id="DEV-001", model="mock", timeout=5, base_url="http://127.0.0.1:11434/v1", publish=True)
        with tempfile.TemporaryDirectory() as tmp, \
                patch("orchestrator.runner.get_task", return_value=task), \
                patch("orchestrator.runner.new_run_dir", return_value=Path(tmp)), \
                patch("orchestrator.runner.run_cmd"), \
                patch("orchestrator.runner.require_publish_base", return_value="base"), \
                patch("orchestrator.runner.request_model", return_value=json.dumps({"files":FILES})) as model, \
                patch("orchestrator.runner.sandbox_check", side_effect=[(1, "failed"), (0, "ok")]), \
                patch("orchestrator.runner.publish", return_value="mock PR") as publish:
            self.assertEqual(run_task(args, ROOT), 0)
            self.assertEqual(model.call_count, 2)
            publish.assert_called_once()

    def test_pilot_does_not_publish_failed_candidate(self):
        from types import SimpleNamespace
        from orchestrator.runner import run_task, ROOT
        task = {"task_id":"DEV-001", "title":"Test", "max_attempts":3, "allowed_paths":PATHS}
        args = SimpleNamespace(task_id="DEV-001", model="mock", timeout=5, base_url="http://127.0.0.1:11434/v1", publish=True)
        with tempfile.TemporaryDirectory() as tmp, \
                patch("orchestrator.runner.get_task", return_value=task), \
                patch("orchestrator.runner.new_run_dir", return_value=Path(tmp)), \
                patch("orchestrator.runner.run_cmd"), \
                patch("orchestrator.runner.require_publish_base", return_value="base"), \
                patch("orchestrator.runner.request_model", return_value=json.dumps({"files":FILES})) as model, \
                patch("orchestrator.runner.sandbox_check", return_value=(1, "failed")), \
                patch("orchestrator.runner.publish") as publish:
            self.assertEqual(run_task(args, ROOT), 1)
            self.assertEqual(model.call_count, 3)
            publish.assert_not_called()
