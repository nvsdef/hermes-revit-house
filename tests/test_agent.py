#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORDER = [
    "new_project", "check_revit", "reset_demo", "setup_project", "refresh_view",
    "build_envelope", "refresh_view", "build_interior", "refresh_view",
    "create_documentation", "refresh_view", "validate_model",
    "save_revit", "export_pdf",
]


class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def reply(self, value):
        encoded = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        if self.path == "/v1/models":
            self.reply({"data": [{"id": "Qwen/Qwen3.6-27B"}]})
        elif self.path.endswith("/status"):
            self.reply({"ok": True, "bridge": "HouseRevitBridge", "document": "Project1"})
        elif self.path.endswith("/house/validate"):
            self.reply({"ok": True, "checks": {"two_sheets": True}})
        else:
            self.reply({"ok": True})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        if self.path == "/v1/chat/completions":
            tools = [t["function"]["name"] for t in body.get("tools", [])]
            if tools == ["customize_house"]:
                if any(m.get("role") == "tool" for m in body.get("messages", [])):
                    self.reply({"choices": [{"message": {"role": "assistant", "content": "Added a garage."}}]})
                    return
                MockHandler.customize_prompt = body["messages"][-1]["content"]
                self.reply({"choices": [{"message": {
                    "role": "assistant", "content": None,
                    "tool_calls": [{"id": "c1", "type": "function", "function": {
                        "name": "customize_house",
                        "arguments": json.dumps({"actions": [{"op": "garage"},
                                                             {"op": "fence", "style": "picket"}]})}}],
                }}]})
                return
            tool_results = 0
            for message in body.get("messages", []):
                if message.get("role") == "tool":
                    tool_results += 1
            name = ORDER[tool_results]
            arguments = {"view_name": ""} if name == "refresh_view" else {}
            self.reply({
                "choices": [{"message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [{
                        "id": "call-%d" % tool_results,
                        "type": "function",
                        "function": {"name": name, "arguments": json.dumps(arguments)},
                    }],
                }}]
            })
        else:
            if self.path.endswith("/house/customize"):
                MockHandler.customize_body = body
            self.reply({"ok": True, "path": self.path})


class AgentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inference = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        cls.revit = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        cls.threads = []
        for server in [cls.inference, cls.revit]:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            cls.threads.append(thread)

    @classmethod
    def tearDownClass(cls):
        cls.inference.shutdown()
        cls.revit.shutdown()

    def env(self):
        env = os.environ.copy()
        env["OPENAI_BASE_URL"] = "http://127.0.0.1:%d/v1" % self.inference.server_port
        env["OPENAI_API_KEY"] = "unused"
        env["QWEN_MODEL"] = "auto"
        env["REVIT_BASE_URL"] = "http://127.0.0.1:%d/house-revit" % self.revit.server_port
        env["WINDOWS_DEMO_ROOT"] = r"C:\Demo"
        return env

    def test_smoke_test(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "agent" / "house_agent.py"), "--smoke-test"],
            env=self.env(), capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Qwen/Qwen3.6-27B", result.stdout)
        self.assertIn("Preflight passed", result.stdout)

    def test_full_tool_loop(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "agent" / "house_agent.py")],
            env=self.env(), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Demo complete", result.stdout)
        self.assertIn("Two_Bedroom_House_Drawings.pdf", result.stdout)

    def test_customize_prompt(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "agent" / "house_agent.py"), "--customize-only",
             "--customize", "add a garage and a white picket fence"],
            env=self.env(), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(MockHandler.customize_prompt, "add a garage and a white picket fence")
        self.assertEqual([a["op"] for a in MockHandler.customize_body["actions"]], ["garage", "fence"])
        self.assertIn("/house/save", result.stdout)
        self.assertIn("Added a garage.", result.stdout)


if __name__ == "__main__":
    unittest.main()
