"""mcp-server application: MCP tools over HTTP, the administration API and the audit, with fakes
for the database and the embedding-server."""

import os
import http.client as http_client
import tempfile
import unittest
from urllib.parse import urlsplit

from mcp_test_support import FakeEmbedder, FakeStore, MemoryAudit, RunningServer, TokenFactory, http, mcp_call, multipart, tool_result

from mcp_server.app import Services, create_app
from mcp_server.code_folder import CodeFolder


class StubReader:
    def read(self, url):
        return {"url": url, "final_url": url, "title": "Page", "truncated": False, "content": "<<<UNTRUSTED ...>>>"}


class McpServerAppTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tokens = TokenFactory()
        cls.user = cls.tokens.token("alice", ("user",))
        cls.admin = cls.tokens.token("root", ("user", "administrator"))
        cls._tmp = tempfile.TemporaryDirectory()
        cls.store = FakeStore()
        cls.audit = MemoryAudit()
        services = Services(store=cls.store, validator=cls.tokens.validator(), audit=cls.audit, code_folder=CodeFolder(cls._tmp.name),
                            embedder=FakeEmbedder(), reader=StubReader(), max_upload_bytes=1024, search_top_k=5, max_top_k=8)
        cls.server = RunningServer(create_app(services)).__enter__()
        cls.base = cls.server.base

    @classmethod
    def tearDownClass(cls):
        cls.server.__exit__()
        cls._tmp.cleanup()

    def call(self, name, arguments, token=None):
        status, response = mcp_call(self.base, token or self.user, "tools/call", {"name": name, "arguments": arguments})
        self.assertEqual(200, status, response)
        return tool_result(response)

    def last_audit(self, action):
        return [r for r in self.audit.records if r["action"] == action][-1]

    # --- MCP endpoint ----------------------------------------------------------------------------

    def test_tools_and_their_annotations(self):
        status, response = mcp_call(self.base, self.user, "tools/list")
        self.assertEqual(200, status)
        tools = {t["name"]: t for t in response["result"]["tools"]}
        self.assertEqual({"list_themes", "search_knowledge", "read_url", "list_files", "read_file", "write_file"}, set(tools))
        for name in ("list_themes", "search_knowledge", "read_url", "list_files", "read_file"):
            self.assertTrue(tools[name]["annotations"]["readOnlyHint"], name)
        self.assertFalse(tools["write_file"]["annotations"]["readOnlyHint"])
        self.assertNotIn("upload", " ".join(tools))

    def test_requests_without_a_valid_token_are_refused_and_audited(self):
        self.assertEqual(401, mcp_call(self.base, None, "tools/list")[0])
        self.assertEqual(401, mcp_call(self.base, "bad-token", "tools/list")[0])
        self.assertEqual(403, mcp_call(self.base, self.tokens.token("nobody", ()), "tools/list")[0])
        self.assertEqual(401, http("GET", self.base + "/admin/api/themes")[0])
        denied = self.last_audit("authenticate")
        self.assertIsNone(denied["user"])
        self.assertTrue(denied["result"].startswith("denied"))
        self.assertEqual(200, http("GET", self.base + "/health")[0])

    def test_every_authenticated_mcp_protocol_request_is_audited(self):
        first = len(self.audit.records)
        status, initialized = mcp_call(self.base, self.user, "initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "audit-test", "version": "1"}})
        self.assertEqual(200, status, initialized)
        self.assertEqual(200, mcp_call(self.base, self.user, "tools/list")[0])
        self.assertFalse(self.call("list_files", {})[0])
        self.assertTrue(self.call("read_file", {"filename": "missing.txt"})[0])
        self.assertEqual(200, mcp_call(self.base, self.user, "tools/call", {})[0])
        self.assertEqual(200, mcp_call(self.base, self.user, "unknown/method")[0])

        requests = [record for record in self.audit.records[first:] if record["action"].startswith("request ")]
        self.assertEqual(["request initialize", "request tools/list", "request tools/call", "request tools/call",
                          "request tools/call", "request unknown/method"], [record["action"] for record in requests])
        self.assertTrue(all(record["user"] == "alice" for record in requests))
        self.assertEqual("ok", requests[0]["result"])
        self.assertEqual("list_files", requests[2]["parameters"]["tool"])
        self.assertEqual("ok", requests[2]["result"])
        self.assertEqual("error: tool call failed", requests[3]["result"])
        self.assertTrue(requests[4]["result"].startswith("error -32602"), requests[4])
        self.assertTrue(requests[5]["result"].startswith("error -32601"), requests[5])

    def raw_mcp(self, body):
        return http("POST", self.base + "/mcp/", self.user, body, {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"})

    def last_request_audit(self, first):
        return [record for record in self.audit.records[first:] if record["action"].startswith("request ")][-1]

    def test_client_controlled_fields_of_the_request_audit_are_bounded(self):
        first = len(self.audit.records)
        self.raw_mcp({"jsonrpc": "2.0", "id": ["x"] * 10000, "method": "m" * 100000, "params": {}})
        record = self.last_request_audit(first)
        self.assertLess(len(record["action"]), 300)
        self.assertEqual("<invalid>", record["parameters"]["request_id"])
        self.assertLess(len(record["result"]), 300)

        first = len(self.audit.records)
        self.raw_mcp({"jsonrpc": "2.0", "id": "i" * 100000, "method": "tools/call", "params": {"name": "t" * 100000, "arguments": {}}})
        record = self.last_request_audit(first)
        self.assertLess(len(record["parameters"]["request_id"]), 300)
        self.assertLess(len(record["parameters"]["tool"]), 300)

    def test_deeply_nested_request_is_still_audited(self):
        first = len(self.audit.records)
        status = self.raw_mcp(b"[" * 200000 + b"]" * 200000)[0]
        self.assertGreaterEqual(status, 400)
        record = self.last_request_audit(first)
        self.assertEqual("request <invalid>", record["action"])
        self.assertEqual(200, mcp_call(self.base, self.user, "tools/list")[0])

    def test_code_folder_tools_and_audit(self):
        error, result = self.call("write_file", {"filename": "notes/todo.md", "content": "# To do\n"})
        self.assertFalse(error, result)
        self.assertEqual("notes/todo.md", result["filename"])
        self.assertEqual({"user": "alice", "result": "ok"}, {k: self.last_audit("write_file")[k] for k in ("user", "result")})
        self.assertEqual("# To do\n", self.call("read_file", {"filename": "notes/todo.md"})[1]["content"])
        self.assertIn("notes/", self.call("list_files", {})[1]["entries"])
        error, message = self.call("read_file", {"filename": "../../etc/passwd"})
        self.assertTrue(error)
        self.assertIn("leaves the code folder", message)
        self.assertTrue(self.last_audit("read_file")["result"].startswith("error"))

    def test_search_knowledge_caps_top_k_and_checks_themes(self):
        self.store.themes.setdefault(99, {"name": "HR", "description": ""})
        error, result = self.call("search_knowledge", {"query": "remote work allowance", "themes": ["HR", "Sales"], "top_k": 50})
        self.assertFalse(error, result)
        self.assertEqual((["HR"], 8), self.store.searches[-1])
        self.assertEqual(["Sales"], result["unknown_themes"])
        self.assertEqual("policy.pdf", result["results"][0]["document"])
        error, message = self.call("search_knowledge", {"query": "x", "themes": ["Sales"]})
        self.assertTrue(error)
        self.assertIn("unknown themes", message)
        self.call("search_knowledge", {"query": "x"})
        self.assertEqual((None, 5), self.store.searches[-1])

    def test_read_url_is_audited_with_the_address(self):
        error, result = self.call("read_url", {"url": "https://example.com/report"})
        self.assertFalse(error)
        self.assertEqual({"url": "https://example.com/report"}, self.last_audit("read_url")["parameters"])

    # --- administration API ----------------------------------------------------------------------

    def test_user_can_read_but_not_change_the_knowledge_base(self):
        self.assertEqual(200, http("GET", self.base + "/admin/api/themes", self.user)[0])
        self.assertEqual(200, http("GET", self.base + "/admin/api/documents", self.user)[0])
        status, body = http("POST", self.base + "/admin/api/themes", self.user, {"name": "Finance"})
        self.assertEqual(403, status)
        self.assertEqual("403 denied: only an administrator can change the knowledge base", self.last_audit("create_theme")["result"])
        data, content_type = multipart({"theme": "1"}, {"file": ("a.txt", b"hello")})
        self.assertEqual(403, http("POST", self.base + "/admin/api/documents", self.user, data, {"Content-Type": content_type})[0])
        self.assertEqual(403, http("DELETE", self.base + "/admin/api/documents/1", self.user)[0])
        self.assertEqual(403, http("DELETE", self.base + "/admin/api/themes/1", self.user)[0])

    def test_administrator_manages_themes_and_documents(self):
        status, theme = http("POST", self.base + "/admin/api/themes", self.admin, {"name": "Quality", "description": "ISO 9001"})
        self.assertEqual(201, status, theme)
        self.assertEqual(409, http("POST", self.base + "/admin/api/themes", self.admin, {"name": "Quality"})[0])
        self.assertEqual(400, http("POST", self.base + "/admin/api/themes", self.admin, {"name": " "})[0])

        data, content_type = multipart({"theme": str(theme["id"])}, {"file": ("audit.md", b"# Audit\n\nFindings.")})
        status, document = http("POST", self.base + "/admin/api/documents", self.admin, data, {"Content-Type": content_type})
        self.assertEqual(202, status, document)
        self.assertEqual("processing", document["status"])
        audit = self.last_audit("upload_document")
        self.assertEqual(("root", "audit.md", "md"), (audit["user"], audit["parameters"]["file_name"], audit["parameters"]["format"]))
        self.assertEqual(409, http("POST", self.base + "/admin/api/documents", self.admin, data, {"Content-Type": content_type})[0])

        status, listed = http("GET", self.base + "/admin/api/documents?theme={}".format(theme["id"]), self.admin)
        self.assertEqual([document["id"]], [d["id"] for d in listed])
        self.assertEqual("audit.md", http("GET", self.base + "/admin/api/documents/{}".format(document["id"]), self.user)[1]["file_name"])
        self.assertEqual(204, http("DELETE", self.base + "/admin/api/documents/{}".format(document["id"]), self.admin)[0])
        self.assertEqual(404, http("GET", self.base + "/admin/api/documents/{}".format(document["id"]), self.admin)[0])
        self.assertEqual(200, http("PUT", self.base + "/admin/api/themes/{}".format(theme["id"]), self.admin, {"name": "Quality 2"})[0])
        self.assertEqual(204, http("DELETE", self.base + "/admin/api/themes/{}".format(theme["id"]), self.admin)[0])

    def test_upload_checks_size_format_and_fields(self):
        theme = http("POST", self.base + "/admin/api/themes", self.admin, {"name": "Uploads"})[1]

        def upload(file_name, data, fields=None):
            body, content_type = multipart(fields if fields is not None else {"theme": str(theme["id"])}, {"file": (file_name, data)} if file_name else {})
            return http("POST", self.base + "/admin/api/documents", self.admin, body, {"Content-Type": content_type})

        self.assertEqual(413, upload("big.txt", b"x" * 2048)[0])
        self.assertEqual(415, upload("program.exe", b"MZ")[0])
        self.assertEqual(415, upload("fake.pdf", b"not a pdf")[0])
        self.assertEqual(400, upload("empty.txt", b"")[0])
        self.assertEqual(400, upload(None, None)[0])
        self.assertEqual(400, upload("a.txt", b"a", {"theme": "abc"})[0])
        self.assertEqual(404, upload("a.txt", b"a", {"theme": "12345"})[0])

    def test_chunked_upload_is_stopped_while_parsing(self):
        theme = http("POST", self.base + "/admin/api/themes", self.admin, {"name": "Chunked uploads"})[1]
        body, content_type = multipart({"theme": str(theme["id"])}, {"file": ("large.txt", b"x" * (128 * 1024))})
        target = urlsplit(self.base)
        connection = http_client.HTTPConnection(target.hostname, target.port, timeout=10)
        chunks = (body[offset:offset + 4096] for offset in range(0, len(body), 4096))
        connection.request("POST", "/admin/api/documents", body=chunks,
                           headers={"Authorization": "Bearer " + self.admin, "Content-Type": content_type}, encode_chunked=True)
        response = connection.getresponse()
        response.read()
        connection.close()

        self.assertEqual(413, response.status)
        self.assertEqual([], [document for document in self.store.documents.values() if document["theme_id"] == theme["id"]])
        self.assertTrue(self.last_audit("upload_document")["result"].startswith("413 error"))


if __name__ == "__main__":
    unittest.main()
