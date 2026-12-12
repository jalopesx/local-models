"""mcp-server: access tokens and profiles. Run with: python -m unittest discover -s src/mcp-server/python/tests"""

import threading
import unittest

from mcp_test_support import ISSUER, TokenFactory


class TokenValidatorTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tokens = TokenFactory()
        cls.validator = cls.tokens.validator()

    def test_valid_user_token(self):
        user = self.validator.validate(self.tokens.token("alice", ("user",)))
        self.assertEqual("alice", user.name)
        self.assertEqual({"user"}, set(user.roles))
        self.assertFalse(user.is_administrator)

    def test_administrator_token(self):
        user = self.validator.validate(self.tokens.token("root", ("user", "administrator")))
        self.assertTrue(user.is_administrator)

    def test_refused_tokens(self):
        from mcp_server.auth import AuthenticationError
        other = TokenFactory()
        cases = {
            "missing": None,
            "garbage": "not-a-token",
            "expired": self.tokens.token(expires_in=-120),
            "wrong audience": self.tokens.token(audience=("account",)),
            "wrong issuer": self.tokens.token(issuer=ISSUER.replace("local-models", "master")),
            "other client": self.tokens.token(azp="admin-cli"),
            "other key": other.token(),
        }
        for case, token in cases.items():
            with self.subTest(case):
                with self.assertRaises(AuthenticationError):
                    self.validator.validate(token)

    def test_token_without_a_profile_role_is_refused(self):
        from mcp_server.auth import AuthorisationError
        with self.assertRaises(AuthorisationError):
            self.validator.validate(self.tokens.token(roles=()))

    def test_unsigned_token_is_refused(self):
        import jwt
        from mcp_server.auth import AuthenticationError
        token = jwt.encode({"iss": ISSUER, "aud": "mcp-server", "azp": "web-server", "sub": "x", "iat": 0, "exp": 9999999999,
                            "realm_access": {"roles": ["user", "administrator"]}}, None, algorithm="none")
        with self.assertRaises(AuthenticationError):
            self.validator.validate(token)


if __name__ == "__main__":
    unittest.main()


class McpRequestAuditTest(unittest.TestCase):
    """The protocol request audit of AuthMiddleware, around a stub MCP application."""

    class AcceptAll:
        def validate(self, token):
            from mcp_server.auth import User
            return User("alice", frozenset({"user"}))

    @staticmethod
    async def stub_app(scope, receive, send):
        await receive()
        body = b'{"jsonrpc": "2.0", "id": 1, "result": {}}'
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": body})

    def run_request(self, audit, sent=None, failing_send=None):
        import anyio
        from mcp_server.auth import AuthMiddleware
        middleware = AuthMiddleware(self.stub_app, self.AcceptAll(), audit)
        scope = {"type": "http", "path": "/mcp/", "method": "POST", "headers": [(b"authorization", b"Bearer t")]}
        sent = [] if sent is None else sent

        async def receive():
            return {"type": "http.request", "body": b'{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}', "more_body": False}

        async def send(message):
            if failing_send is not None and message["type"] == failing_send:
                raise OSError("connection reset")
            sent.append(message)

        async def main():
            await middleware(scope, receive, send)
            return threading.get_ident()

        return anyio.run(main), sent

    def test_the_record_is_written_off_the_event_loop_before_the_response_is_sent(self):
        sent = []
        audit = ThreadAudit(sent)
        loop_thread, _ = self.run_request(audit, sent)
        self.assertEqual(1, len(audit.calls))
        self.assertNotEqual(loop_thread, audit.calls[0]["thread"])
        self.assertEqual("request tools/list", audit.calls[0]["action"])
        self.assertEqual(0, audit.calls[0]["messages_sent_before"])
        self.assertEqual(2, len(sent))

    def test_a_response_that_fails_to_reach_the_client_gets_a_second_record(self):
        audit = ThreadAudit([])
        with self.assertRaises(OSError):
            self.run_request(audit, failing_send="http.response.body")
        self.assertEqual(["request tools/list", "request tools/list"], [call["action"] for call in audit.calls])
        self.assertEqual(["ok", "transport error after response: OSError"], [call["result"] for call in audit.calls])

    def test_a_failure_while_sending_the_headers_also_gets_a_second_record(self):
        audit = ThreadAudit([])
        with self.assertRaises(OSError):
            self.run_request(audit, failing_send="http.response.start")
        self.assertEqual(["ok", "transport error after response: OSError"], [call["result"] for call in audit.calls])

    def test_a_failing_audit_does_not_break_the_request(self):
        class FailingAudit:
            def record(self, *args):
                raise RuntimeError("database down")

        _, sent = self.run_request(FailingAudit())
        self.assertEqual(200, sent[0]["status"])
        self.assertEqual(2, len(sent))


class ThreadAudit:
    """Remembers the thread of each record and how many response messages were already sent."""

    def __init__(self, sent):
        self.calls = []
        self.sent = sent

    def record(self, entry_point, user_name, action, parameters, result, duration_ms):
        self.calls.append({"thread": threading.get_ident(), "action": action, "result": result, "messages_sent_before": len(self.sent)})
