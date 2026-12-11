"""Unit tests for mcp-server/mcp_server.py. Run with: python -m unittest discover -s src/python"""

import importlib
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mcp-server"))


class McpServerTest(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._saved_env = {k: os.environ.get(k) for k in ("CODE_FOLDER", "MCP_HOST", "MCP_PORT", "MCP_DEBUG")}
        os.environ["CODE_FOLDER"] = self._tmp.name
        for key in ("MCP_HOST", "MCP_PORT", "MCP_DEBUG"):
            os.environ.pop(key, None)
        import mcp_server
        self._module = importlib.reload(mcp_server)
        self._client = self._module.app.test_client()

    def tearDown(self):
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    def test_code_folder_comes_from_environment(self):
        self.assertEqual(self._tmp.name, self._module.CODE_FOLDER)

    def test_defaults_listen_on_all_interfaces_without_debug(self):
        self.assertEqual("0.0.0.0", self._module.HOST)
        self.assertEqual(5000, self._module.PORT)
        self.assertFalse(self._module.DEBUG)

    def test_health(self):
        response = self._client.get("/health")
        self.assertEqual(200, response.status_code)
        self.assertEqual({"status": "healthy"}, response.get_json())

    def test_generate_then_list_and_read(self):
        response = self._client.post("/generate_code", json={"filename": "hello.py", "content": "print('hi')"})
        self.assertEqual(200, response.status_code)

        files = self._client.get("/list_files").get_json()["files"]
        self.assertIn("hello.py", files)

        content = self._client.get("/read_file/hello.py").get_json()["content"]
        self.assertEqual("print('hi')", content)

    def test_read_missing_file_returns_404(self):
        self.assertEqual(404, self._client.get("/read_file/missing.py").status_code)


if __name__ == "__main__":
    unittest.main()
