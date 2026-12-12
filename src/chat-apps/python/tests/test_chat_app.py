"""Unit tests for chat_app. Run with: python -m unittest discover -s src/chat-apps/python/tests"""

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

# chat_app.py is in the parent folder (src/chat-apps/python).
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import chat_app  # noqa: E402


class FakeModelHandler(BaseHTTPRequestHandler):
    """Fake OpenAI-compatible server: lists one model and streams a fixed answer."""

    requests: list[dict] = []
    fail_chat = False

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/v1/models":
            self._send_json({"object": "list", "data": [{"id": "fake/model-1"}]})
        else:
            self.send_error(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))
        FakeModelHandler.requests.append(body)
        if FakeModelHandler.fail_chat:
            self.send_error(500, "boom")
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        chunks = [{"choices": [{"delta": {"role": "assistant"}}]},
                  {"choices": [{"delta": {"reasoning_content": "thinking..."}}]},
                  {"choices": [{"delta": {"content": "\n\n"}}]},
                  {"choices": [{"delta": {"content": "Olá"}}]},
                  {"choices": [{"delta": {"content": ", mundo!"}}]}]
        for chunk in chunks:
            self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode("utf-8"))
        self.wfile.write(b"data: [DONE]\n\n")

    def _send_json(self, data):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class ChatAppTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), FakeModelHandler)
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}/v1"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeModelHandler.requests = []
        FakeModelHandler.fail_chat = False

    def test_detects_model_from_server(self):
        client = chat_app.ChatClient(self.base_url)
        self.assertEqual("fake/model-1", client.model)

    def test_send_streams_tokens_and_keeps_history(self):
        client = chat_app.ChatClient(self.base_url, system_prompt="sys")
        tokens = []
        answer = client.send("Olá?", on_token=tokens.append)
        self.assertEqual("Olá, mundo!", answer)
        self.assertEqual(["Olá", ", mundo!"], tokens)
        client.send("Outra vez")
        sent = FakeModelHandler.requests[-1]
        self.assertTrue(sent["stream"])
        self.assertEqual("fake/model-1", sent["model"])
        self.assertEqual(["system", "user", "assistant", "user"], [m["role"] for m in sent["messages"]])
        self.assertEqual(5, len(client.history))

    def test_reset_keeps_only_system_prompt(self):
        client = chat_app.ChatClient(self.base_url, model="x", system_prompt="sys")
        client.send("Olá")
        client.reset()
        self.assertEqual([{"role": "system", "content": "sys"}], client.history)

    def test_server_error_raises_and_rolls_back_history(self):
        client = chat_app.ChatClient(self.base_url, model="x", system_prompt="sys")
        FakeModelHandler.fail_chat = True
        with self.assertRaises(chat_app.ChatClientError):
            client.send("Olá")
        self.assertEqual(1, len(client.history))

    def test_unreachable_server_raises(self):
        with self.assertRaises(chat_app.ChatClientError):
            chat_app.ChatClient("http://127.0.0.1:1/v1")

    def test_console_handles_commands_and_chat(self):
        client = chat_app.ChatClient(self.base_url, system_prompt="sys")
        inputs = iter(["/modelo", "", "Olá", "/limpar", "/sair"])
        output = []
        chat_app.run_console(client, read_line=lambda prompt: next(inputs), write=output.append)
        text = "".join(output)
        self.assertIn("Modelo: fake/model-1", text)
        self.assertIn("Olá, mundo!", text)
        self.assertIn("Conversa reiniciada.", text)
        self.assertTrue(text.endswith("Até logo!\n"))
        self.assertEqual(1, len(FakeModelHandler.requests))

    def test_console_ends_on_eof(self):
        client = chat_app.ChatClient(self.base_url, model="x")

        def read_line(prompt):
            raise EOFError

        output = []
        chat_app.run_console(client, read_line=read_line, write=output.append)
        self.assertIn("Até logo!", "".join(output))


if __name__ == "__main__":
    unittest.main()
