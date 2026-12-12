"""Integration test of the auth-server image (Keycloak + realm local-models + BrainPlay theme).

Builds the auth-server image, starts it with a disposable PostgreSQL, and checks:
- the realm imported from src/auth-server/config (roles, client web-server, policies, first administrator);
- the BrainPlay login theme;
- the first administrator must change the temporary password before signing in;
- after the change, the administrator can sign in and create a user.

Needs Docker; uses only the standard library.
Run with: python -m unittest discover -s src/auth-server/python/tests -p "itest_*.py"
"""

import html
import http.cookiejar
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid

# Tests of other images are imported from their folders; image versions come from the root pom.xml.
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
for _folder in ('k8s',):
    sys.path.insert(0, os.path.join(REPO, "src", _folder, "python", "tests"))

from project_images import PROPERTIES, image  # noqa: E402

AUTH_DIR = os.path.join(REPO, "src", "auth-server")
IMAGE = "auth-server:itest"
DB_IMAGE = image("vector-db-server")


def build_auth_image(tag):
    """Builds the auth-server image as src/auth-server/build-auth-server.ps1 does (context src/auth-server)."""
    subprocess.run(["docker", "build", "-q", "-t", tag, "--build-arg", "KEYCLOAK_IMAGE=" + PROPERTIES["keycloak.image"],
                    "--build-context", "logos=" + os.path.join(REPO, "docs", "logos"),
                    "-f", os.path.join(AUTH_DIR, "docker", "Dockerfile"), AUTH_DIR], check=True, capture_output=True)
REALM = "local-models"
WEB_SERVER_URL = "http://localhost:8080"


def docker_available():
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def docker(*args):
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True).stdout.strip()


class LocalhostCookiePolicy(http.cookiejar.DefaultCookiePolicy):
    """Browsers treat http://localhost as a secure context and send Secure cookies to it;
    Keycloak's login session cookies are Secure, so the test browser must do the same."""

    def return_ok_secure(self, cookie, request):
        return True


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def navigate(browser, url, data=None):
    """Opens url and follows Keycloak redirects; stops at a redirect to the web-server.
    Returns ("page", html) or ("redirect", location)."""
    for _ in range(10):
        try:
            with browser.open(url, data=data, timeout=10) as response:
                return "page", response.read().decode()
        except urllib.error.HTTPError as error:
            if error.code not in (301, 302, 303):
                raise
            url = urllib.parse.urljoin(url, error.headers["Location"])
            data = None
            if url.startswith(WEB_SERVER_URL):
                return "redirect", url
    raise AssertionError("too many redirects")


def form_action(page, form_id):
    match = re.search(r'<form[^>]*id="{}"[^>]*action="([^"]+)"'.format(form_id), page)
    if match is None:
        match = re.search(r'<form[^>]*action="([^"]+)"[^>]*id="{}"'.format(form_id), page)
    if match is None:
        raise AssertionError("form {} not found in page".format(form_id))
    return html.unescape(match.group(1))


@unittest.skipUnless(docker_available(), "Docker is not available")
class AuthServerRealmTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        suffix = uuid.uuid4().hex[:8]
        cls.network = "itest-auth-" + suffix
        cls.db = "itest-auth-db-" + suffix
        cls.keycloak = "itest-auth-kc-" + suffix
        cls.port = free_port()
        cls.base = "http://localhost:{}".format(cls.port)
        cls.admin_username = "first-admin"
        # Must satisfy the realm password policy, or Keycloak refuses to import the user and stops.
        cls.admin_password = "Tmp-" + secrets.token_urlsafe(16) + "7a"
        cls.client_secret = secrets.token_urlsafe(24)
        cls.bootstrap_password = secrets.token_urlsafe(24)
        db_password = secrets.token_urlsafe(24)

        try:
            build_auth_image(IMAGE)
            docker("network", "create", cls.network)
            docker("run", "-d", "--name", cls.db, "--network", cls.network,
                   "-e", "POSTGRES_DB=keycloak", "-e", "POSTGRES_USER=keycloak", "-e", "POSTGRES_PASSWORD=" + db_password,
                   DB_IMAGE)
            cls.wait_for_database()
            docker("run", "-d", "--name", cls.keycloak, "--network", cls.network, "-p", "127.0.0.1:{}:8080".format(cls.port),
                   "-e", "KC_DB_URL=jdbc:postgresql://{}:5432/keycloak".format(cls.db),
                   "-e", "KC_DB_USERNAME=keycloak", "-e", "KC_DB_PASSWORD=" + db_password,
                   "-e", "KC_HOSTNAME=" + cls.base, "-e", "KC_HTTP_ENABLED=true",
                   # Test only: a master-realm administrator to inspect the imported realm.
                   "-e", "KC_BOOTSTRAP_ADMIN_USERNAME=itest", "-e", "KC_BOOTSTRAP_ADMIN_PASSWORD=" + cls.bootstrap_password,
                   "-e", "WEB_SERVER_URL=" + WEB_SERVER_URL,
                   "-e", "WEB_SERVER_CLIENT_SECRET=" + cls.client_secret,
                   "-e", "AUTH_FIRST_ADMIN_USERNAME=" + cls.admin_username,
                   "-e", "AUTH_FIRST_ADMIN_PASSWORD=" + cls.admin_password,
                   IMAGE)
            cls.wait_for_keycloak()
            cls.master_token = cls.token("master", "itest", cls.bootstrap_password)
        except BaseException:
            # tearDownClass does not run when setUpClass fails: remove the containers here.
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        for name in (cls.keycloak, cls.db):
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        subprocess.run(["docker", "network", "rm", cls.network], capture_output=True)

    @classmethod
    def wait_for_database(cls):
        deadline = time.time() + 60
        while time.time() < deadline:
            if subprocess.run(["docker", "exec", cls.db, "pg_isready", "-h", "127.0.0.1", "-q"], capture_output=True).returncode == 0:
                return
            time.sleep(1)
        raise TimeoutError("database not ready")

    @classmethod
    def wait_for_keycloak(cls):
        deadline = time.time() + 240
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(cls.base + "/realms/" + REALM, timeout=5) as response:
                    if response.status == 200:
                        return
            except (urllib.error.URLError, ConnectionError, OSError):
                pass
            if docker("inspect", "-f", "{{.State.Running}}", cls.keycloak) != "true":
                raise RuntimeError("Keycloak stopped:\n" + subprocess.run(["docker", "logs", cls.keycloak], capture_output=True, text=True).stdout[-4000:])
            time.sleep(2)
        raise TimeoutError("Keycloak not ready after 240 s")

    @classmethod
    def token(cls, realm, username, password):
        """Password grant with the realm's built-in public client admin-cli. Returns the access token."""
        data = urllib.parse.urlencode({"grant_type": "password", "client_id": "admin-cli", "username": username, "password": password}).encode()
        url = "{}/realms/{}/protocol/openid-connect/token".format(cls.base, realm)
        with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=10) as response:
            return json.load(response)["access_token"]

    def admin_api(self, path, token=None, method="GET", body=None):
        request = urllib.request.Request("{}/admin/realms/{}{}".format(self.base, REALM, path), method=method,
                                         headers={"Authorization": "Bearer " + (token or self.master_token), "Content-Type": "application/json"},
                                         data=None if body is None else json.dumps(body).encode())
        with urllib.request.urlopen(request, timeout=10) as response:
            content = response.read()
            return json.loads(content) if content else response.status

    def first_admin(self):
        return self.admin_api("/users?exact=true&username=" + self.admin_username)[0]

    def test_realm_policies(self):
        realm = self.admin_api("")
        self.assertEqual("brainplay", realm["loginTheme"])
        self.assertTrue(realm["bruteForceProtected"])
        self.assertFalse(realm["registrationAllowed"])
        self.assertTrue(realm["eventsEnabled"])
        self.assertEqual(30 * 24 * 3600, realm["eventsExpiration"])
        self.assertIn("length(12)", realm["passwordPolicy"])
        self.assertIn("notUsername", realm["passwordPolicy"])

    def test_roles(self):
        administrator = self.admin_api("/roles/administrator")
        self.assertTrue(administrator["composite"])
        composites = {role["name"] for role in self.admin_api("/roles/administrator/composites")}
        self.assertIn("user", composites)
        self.assertIn("manage-users", composites)
        self.assertFalse(self.admin_api("/roles/user")["composite"])

    def test_web_server_client(self):
        client = self.admin_api("/clients?clientId=web-server")[0]
        self.assertFalse(client["publicClient"])
        self.assertTrue(client["standardFlowEnabled"])
        self.assertFalse(client["directAccessGrantsEnabled"])
        self.assertFalse(client["implicitFlowEnabled"])
        self.assertEqual("S256", client["attributes"]["pkce.code.challenge.method"])
        self.assertEqual([WEB_SERVER_URL + "/*"], client["redirectUris"])
        secret = self.admin_api("/clients/{}/client-secret".format(client["id"]))
        self.assertEqual(self.client_secret, secret["value"])

    def test_first_administrator_has_a_temporary_password(self):
        admin = self.first_admin()
        self.assertIn("UPDATE_PASSWORD", admin["requiredActions"])
        roles = {role["name"] for role in self.admin_api("/users/{}/role-mappings/realm".format(admin["id"]))}
        self.assertIn("administrator", roles)
        credentials = self.admin_api("/users/{}/credentials".format(admin["id"]))
        self.assertEqual(["password"], [c["type"] for c in credentials])
        # A token cannot be obtained before the password is changed.
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.token(REALM, self.admin_username, self.admin_password)
        self.assertIn("not fully set up", error.exception.read().decode())

    def test_login_page_uses_the_brainplay_theme(self):
        query = urllib.parse.urlencode({"client_id": "web-server", "response_type": "code", "scope": "openid",
                                        "redirect_uri": WEB_SERVER_URL + "/login/oauth2/code/keycloak",
                                        "code_challenge": "x" * 43, "code_challenge_method": "S256"})
        with urllib.request.urlopen("{}/realms/{}/protocol/openid-connect/auth?{}".format(self.base, REALM, query), timeout=10) as response:
            page = response.read().decode()
        css = re.search(r'href="([^"]*/login/brainplay/css/brainplay\.css)"', page)
        self.assertIsNotNone(css, "brainplay.css not linked")
        self.assertIn("Sign in to Local Models", page)
        resources = css.group(1).rsplit("/css/", 1)[0]
        with urllib.request.urlopen(urllib.parse.urljoin(self.base, resources + "/img/logo-brainplaysolutions.png"), timeout=10) as response:
            self.assertEqual("image/png", response.headers.get_content_type())
        self.assertNotIn("fonts.googleapis", page)

    def test_zz_administrator_changes_password_signs_in_and_creates_a_user(self):
        # Browser flow: sign in with the temporary password, then the update-password form.
        jar = http.cookiejar.CookieJar(policy=LocalhostCookiePolicy())
        browser = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), NoRedirect)
        query = urllib.parse.urlencode({"client_id": "web-server", "response_type": "code", "scope": "openid",
                                        "redirect_uri": WEB_SERVER_URL + "/login/oauth2/code/keycloak",
                                        "code_challenge": "x" * 43, "code_challenge_method": "S256"})
        kind, page = navigate(browser, "{}/realms/{}/protocol/openid-connect/auth?{}".format(self.base, REALM, query))
        self.assertEqual("page", kind)
        login = urllib.parse.urlencode({"username": self.admin_username, "password": self.admin_password}).encode()
        kind, page = navigate(browser, form_action(page, "kc-form-login"), data=login)
        self.assertEqual("page", kind)
        self.assertIn("password-new", page, "the update-password form was not shown")

        new_password = "New-" + secrets.token_urlsafe(16) + "9a"
        update = urllib.parse.urlencode({"password-new": new_password, "password-confirm": new_password}).encode()
        kind, location = navigate(browser, form_action(page, "kc-passwd-update-form"), data=update)
        self.assertEqual("redirect", kind, "expected a redirect to the web-server with an authorisation code")
        self.assertTrue(location.startswith(WEB_SERVER_URL + "/login/oauth2/code/keycloak?"), location)
        self.assertIn("code=", location)

        # The administrator now signs in and creates a user, who gets the user role by default.
        token = self.token(REALM, self.admin_username, new_password)
        username = "user-" + uuid.uuid4().hex[:6]
        self.admin_api("/users", token=token, method="POST",
                       body={"username": username, "enabled": True, "firstName": "Test", "lastName": "User",
                             "credentials": [{"type": "password", "value": "Tmp-" + secrets.token_urlsafe(12) + "9a", "temporary": True}]})
        created = self.admin_api("/users?exact=true&username=" + username, token=token)[0]
        effective = {role["name"] for role in self.admin_api("/users/{}/role-mappings/realm/composite".format(created["id"]), token=token)}
        self.assertIn("user", effective)
        self.assertNotIn("administrator", effective)


if __name__ == "__main__":
    unittest.main()
