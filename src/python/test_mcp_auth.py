"""mcp-server: access tokens and profiles. Run with: python -m unittest discover -s src/python"""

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
