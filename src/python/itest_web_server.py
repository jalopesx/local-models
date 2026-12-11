"""Integration (acceptance) test of the web-server image, through its REST API only.

Starts in disposable containers: the vector-db-server, the auth-server, a fake embedding-server, the
mcp-server, a scripted fake llm-server (OpenAI-compatible streaming with tool calls) and the web-server.
Users sign in through the web-server (OpenID Connect against Keycloak, session cookie and CSRF token,
as a browser does). Checks (acceptance of P5):
- an administrator adds a theme and a document through the web-server (knowledge proxy);
- a user has a full chat with a knowledge search, with the sources saved with the answer;
- write_file waits for the user's confirmation (nobody else can answer it) and then writes the file;
- an address the user did not write is blocked and never reaches the mcp-server;
- conversations are private, administrators see all of them; every action is in the audit log.

Needs Docker and the web-server jar (mvn verify). Uses only the standard library on the host.
Run with: python -m unittest discover -s src/python -p "itest_*.py"
"""

import hashlib
import http.cookiejar
import json
import re
import os
import secrets
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid

from itest_auth_server import DB_IMAGE, DOCKER_DIR, REALM, REPO, LocalhostCookiePolicy, docker, docker_available, form_action, free_port
from itest_auth_server import IMAGE as AUTH_IMAGE
from itest_mcp_server import FAKE_EMBEDDINGS, MCP_IMAGE, REMOTE_WORK, VECTOR_DB_CONFIG, multipart

WEB_IMAGE = "web-server:itest"
JAR = os.path.join(REPO, "target", "local-models-web-server.jar")

# Fake llm-server. The answer depends on the last message: a tool result gets a final answer that quotes it;
# a user message asks for a tool (by keyword) or gets a plain answer. Answers are streamed as vLLM does.
FAKE_LLM = r'''
import http.server, json
def answer(messages):
    last = messages[-1]
    if last["role"] == "tool":
        return {"content": "Final answer. Tool said: " + last["content"][:300]}
    text = last["content"].lower()
    if "allowance" in text:
        return {"tool": ("search_knowledge", {"query": last["content"]})}
    if "note" in text:
        return {"tool": ("write_file", {"filename": "itest-note.md", "content": "# Note from the itest\n"})}
    if "http" in text:
        return {"tool": ("read_url", {"url": "http://169.254.169.254/latest/meta-data"})}
    return {"content": "Hello from the fake model."}
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        result = answer(body["messages"])
        chunks = [{"choices": [{"delta": {"role": "assistant", "content": ""}}]}]
        if "tool" in result and body.get("tools"):
            name, args = result["tool"]
            chunks.append({"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_1", "type": "function", "function": {"name": name, "arguments": ""}}]}}]})
            chunks.append({"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": json.dumps(args)}}]}}]})
        else:
            for word in result.get("content", "No tools left.").split(" "):
                chunks.append({"choices": [{"delta": {"content": word + " "}}]})
        data = "".join("data: " + json.dumps(c) + "\n\n" for c in chunks) + "data: [DONE]\n\n"
        data = data.encode()
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
http.server.ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()
'''


class Browser:
    """A browser session: cookies for the web-server and Keycloak, redirects followed, CSRF header from the XSRF-TOKEN cookie."""

    def __init__(self, web_base):
        self.web_base = web_base
        self.cookies = http.cookiejar.CookieJar(policy=LocalhostCookiePolicy())
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(self.cookies))

    def open(self, url, data=None, headers=None, method=None, timeout=60):
        request = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
        try:
            with self.opener.open(request, timeout=timeout) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()

    def sign_in(self, kc_base, username, password):
        status, _, page = self.open(self.web_base + "/oauth2/authorization/keycloak")
        assert status == 200 and b"kc-form-login" in page, "no login page: {}".format(status)
        login = urllib.parse.urlencode({"username": username, "password": password}).encode()
        status, _, _ = self.open(form_action(page.decode(), "kc-form-login"), data=login)
        assert self.cookie("LMSESSION"), "no web-server session after the login of {} (HTTP {})".format(username, status)

    def cookie(self, name):
        return next((c.value for c in self.cookies if c.name == name), None)

    def api(self, method, path, body=None, content_type=None, accept="application/json"):
        headers = {"Accept": accept}
        data = body
        if isinstance(body, (dict, list)):
            data, content_type = json.dumps(body).encode(), "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        if method not in ("GET", "HEAD"):
            if not self.cookie("XSRF-TOKEN"):
                self.open(self.web_base + "/api/me")
            headers["X-XSRF-TOKEN"] = self.cookie("XSRF-TOKEN")
        status, response_headers, raw = self.open(self.web_base + path, data=data, headers=headers, method=method, timeout=180)
        if response_headers.get("Content-Type", "").startswith("text/event-stream"):
            return status, parse_events(raw.decode())
        return status, json.loads(raw) if raw and response_headers.get("Content-Type", "").startswith("application/json") else raw


def parse_events(text):
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        name, data = "message", []
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:])
        if data:
            events.append((name, json.loads("\n".join(data))))
    return events


@unittest.skipUnless(docker_available() and os.path.isfile(JAR), "Docker or the web-server jar (mvn verify) is not available")
class WebServerIntegrationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        suffix = uuid.uuid4().hex[:8]
        cls.network = "itest-web-" + suffix
        cls.db, cls.keycloak, cls.embedding = "itest-web-db-" + suffix, "itest-web-kc-" + suffix, "itest-web-emb-" + suffix
        cls.mcp, cls.llm, cls.web = "itest-web-mcp-" + suffix, "itest-web-llm-" + suffix, "itest-web-srv-" + suffix
        cls.kc_port, cls.web_port = free_port(), free_port()
        cls.kc_base = "http://localhost:{}".format(cls.kc_port)
        cls.web_base = "http://localhost:{}".format(cls.web_port)
        cls.passwords = {user: secrets.token_urlsafe(24) for user in ("mcp", "webapp", "keycloak", "backup", "restore")}
        cls.bootstrap_password = secrets.token_urlsafe(24)
        cls.client_secret = secrets.token_urlsafe(24)
        cls._tmp = tempfile.TemporaryDirectory()
        cls.code_folder = os.path.join(cls._tmp.name, "code")
        os.makedirs(cls.code_folder)
        try:
            subprocess.run(["docker", "build", "-q", "-t", AUTH_IMAGE, "--build-context", "auth-config=" + os.path.join(REPO, "config", "auth-server"),
                            "--build-context", "logos=" + os.path.join(REPO, "docs", "logos"), "-f", os.path.join(DOCKER_DIR, "auth-server", "Dockerfile"), DOCKER_DIR],
                           check=True, capture_output=True)
            subprocess.run(["docker", "build", "-q", "-t", MCP_IMAGE, "--build-context", "mcp-src=" + os.path.join(REPO, "src", "python", "mcp-server"),
                            "-f", os.path.join(DOCKER_DIR, "mcp-server", "Dockerfile"), DOCKER_DIR], check=True, capture_output=True)
            subprocess.run(["docker", "build", "-q", "-t", WEB_IMAGE, "--build-context", "web-jar=" + os.path.join(REPO, "target"),
                            "-f", os.path.join(DOCKER_DIR, "web-server", "Dockerfile"), DOCKER_DIR], check=True, capture_output=True)
            docker("network", "create", cls.network)
            env = ["-e", "POSTGRES_PASSWORD=" + secrets.token_urlsafe(24)]
            for user, password in cls.passwords.items():
                env += ["-e", "{}_DB_PASSWORD={}".format(user.upper(), password)]
            docker("run", "-d", "--name", cls.db, "--network", cls.network, *env,
                   "-v", os.path.join(VECTOR_DB_CONFIG, "initdb") + ":/docker-entrypoint-initdb.d:ro",
                   "-v", os.path.join(VECTOR_DB_CONFIG, "pg_hba.conf") + ":/etc/postgresql/hba/pg_hba.conf:ro",
                   DB_IMAGE, "-c", "hba_file=/etc/postgresql/hba/pg_hba.conf")
            docker("run", "-d", "--name", cls.embedding, "--network", cls.network, "python:3.12-slim-trixie", "python", "-c", FAKE_EMBEDDINGS)
            docker("run", "-d", "--name", cls.llm, "--network", cls.network, "python:3.12-slim-trixie", "python", "-c", FAKE_LLM)
            cls.wait_for_database()
            docker("run", "-d", "--name", cls.keycloak, "--network", cls.network, "-p", "127.0.0.1:{}:8080".format(cls.kc_port),
                   "-e", "KC_DB_URL=jdbc:postgresql://{}:5432/keycloak".format(cls.db), "-e", "KC_DB_USERNAME=keycloak",
                   "-e", "KC_DB_PASSWORD=" + cls.passwords["keycloak"], "-e", "KC_HOSTNAME=" + cls.kc_base, "-e", "KC_HTTP_ENABLED=true",
                   "-e", "KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true", "-e", "KC_CACHE=local",
                   "-e", "KC_BOOTSTRAP_ADMIN_USERNAME=itest", "-e", "KC_BOOTSTRAP_ADMIN_PASSWORD=" + cls.bootstrap_password,
                   "-e", "WEB_SERVER_URL=" + cls.web_base, "-e", "WEB_SERVER_CLIENT_SECRET=" + cls.client_secret,
                   "-e", "AUTH_FIRST_ADMIN_USERNAME=first-admin", "-e", "AUTH_FIRST_ADMIN_PASSWORD=Tmp-" + secrets.token_urlsafe(16) + "7a",
                   AUTH_IMAGE)
            cls.write_configs()
            docker("run", "-d", "--name", cls.mcp, "--network", cls.network,
                   "-e", "MCP_CONFIG=/app/config/config.yaml", "-e", "KNOWLEDGE_DB_PASSWORD=" + cls.passwords["mcp"],
                   "-v", os.path.join(cls._tmp.name, "mcp") + ":/app/config:ro", "-v", cls.code_folder + ":/app/code_folder", MCP_IMAGE)
            cls.wait_for(cls.kc_base + "/realms/" + REALM, cls.keycloak, 240)
            docker("run", "-d", "--name", cls.web, "--network", cls.network, "-p", "127.0.0.1:{}:8080".format(cls.web_port),
                   "-e", "WEBAPP_DB_PASSWORD=" + cls.passwords["webapp"], "-e", "WEB_SERVER_CLIENT_SECRET=" + cls.client_secret,
                   "-v", os.path.join(cls._tmp.name, "web") + ":/config:ro", WEB_IMAGE)
            cls.wait_for(cls.web_base + "/health", cls.web, 180)
            master = cls.password_grant("itest", cls.bootstrap_password)
            cls.create_user(master, "kb-admin", "administrator")
            cls.create_user(master, "kb-user", None)
            cls.create_user(master, "kb-other", None)
            cls.admin = cls.signed_in("kb-admin")
            cls.user = cls.signed_in("kb-user")
            cls.other = cls.signed_in("kb-other")
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        if os.environ.get("ITEST_KEEP_LOGS"):
            print(subprocess.run(["docker", "logs", cls.web], capture_output=True, text=True).stdout[-8000:])
        for name in (cls.web, cls.mcp, cls.llm, cls.keycloak, cls.embedding, cls.db):
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        subprocess.run(["docker", "network", "rm", cls.network], capture_output=True)
        cls._tmp.cleanup()

    # --- environment -----------------------------------------------------------------------------

    @classmethod
    def write_configs(cls):
        with open(os.path.join(REPO, "src", "python", "mcp-server", "config.yaml"), encoding="utf-8") as f:
            config = f.read()
        for old, new in {
            "host: vector-db-server.local-models.svc.cluster.local": "host: " + cls.db,
            "url: http://embedding-server.local-models.svc.cluster.local:8080": "url: http://{}:8080".format(cls.embedding),
            "issuer: http://localhost:8180/realms/local-models": "issuer: {}/realms/{}".format(cls.kc_base, REALM),
            "jwks-url: http://auth-server.local-models.svc.cluster.local:8180/": "jwks-url: http://{}:8080/".format(cls.keycloak),
            "poll-seconds: 5": "poll-seconds: 1",
        }.items():
            assert old in config, old
            config = config.replace(old, new)
        os.makedirs(os.path.join(cls._tmp.name, "mcp"))
        with open(os.path.join(cls._tmp.name, "mcp", "config.yaml"), "w", encoding="utf-8") as f:
            f.write(config)
        with open(os.path.join(REPO, "src", "infra", "k8s", "web-server", "files", "application.yaml"), encoding="utf-8") as f:
            web = f.read()
        for old, new in {
            "vector-db-server.local-models.svc.cluster.local:5432": cls.db + ":5432",
            "browser-url: http://localhost:8180/realms/local-models": "browser-url: {}/realms/{}".format(cls.kc_base, REALM),
            "internal-url: http://auth-server.local-models.svc.cluster.local:8180/": "internal-url: http://{}:8080/".format(cls.keycloak),
            "url: http://llm-server.local-models.svc.cluster.local:8000/v1": "url: http://{}:8000/v1".format(cls.llm),
            "url: http://mcp-server.local-models.svc.cluster.local:5000": "url: http://{}:5000".format(cls.mcp),
        }.items():
            assert old in web, old
            web = web.replace(old, new)
        os.makedirs(os.path.join(cls._tmp.name, "web"))
        with open(os.path.join(cls._tmp.name, "web", "application.yaml"), "w", encoding="utf-8") as f:
            f.write(web)

    @classmethod
    def wait_for_database(cls):
        deadline = time.time() + 60
        while time.time() < deadline:
            result = subprocess.run(["docker", "exec", "-u", "postgres", cls.db, "psql", "-U", "postgres", "-d", "knowledge", "-tAc", "select 1"], capture_output=True, text=True)
            if result.returncode == 0 and result.stdout.strip() == "1" and \
                    subprocess.run(["docker", "exec", cls.db, "pg_isready", "-h", "127.0.0.1", "-q"], capture_output=True).returncode == 0:
                return
            time.sleep(1)
        raise TimeoutError("database not ready")

    @classmethod
    def wait_for(cls, url, container, seconds):
        deadline = time.time() + seconds
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        while time.time() < deadline:
            try:
                with opener.open(url, timeout=5) as response:
                    if response.status == 200:
                        return
            except OSError:
                pass
            if docker("inspect", "-f", "{{.State.Running}}", container) != "true":
                raise RuntimeError(container + " stopped:\n" + subprocess.run(["docker", "logs", container], capture_output=True, text=True).stdout[-4000:])
            time.sleep(2)
        raise TimeoutError(url + " not ready")

    @classmethod
    def password_grant(cls, username, password):
        data = urllib.parse.urlencode({"grant_type": "password", "client_id": "admin-cli", "username": username, "password": password}).encode()
        with urllib.request.urlopen(urllib.request.Request("{}/realms/master/protocol/openid-connect/token".format(cls.kc_base), data=data), timeout=10) as r:
            return json.load(r)["access_token"]

    @classmethod
    def keycloak_admin(cls, token, path, method="GET", body=None):
        request = urllib.request.Request("{}/admin/realms/{}{}".format(cls.kc_base, REALM, path), method=method,
                                         headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
                                         data=None if body is None else json.dumps(body).encode())
        with urllib.request.urlopen(request, timeout=10) as response:
            content = response.read()
            return json.loads(content) if content else None

    @classmethod
    def create_user(cls, master, username, extra_role):
        cls.keycloak_admin(master, "/users", "POST", {"username": username, "enabled": True, "firstName": "Test", "lastName": username,
                                                      "credentials": [{"type": "password", "value": cls.user_password(username), "temporary": False}]})
        if extra_role:
            user_id = cls.keycloak_admin(master, "/users?exact=true&username=" + username)[0]["id"]
            role = cls.keycloak_admin(master, "/roles/" + extra_role)
            cls.keycloak_admin(master, "/users/{}/role-mappings/realm".format(user_id), "POST", [role])

    @classmethod
    def user_password(cls, username):
        return hashlib.sha256((cls.bootstrap_password + username).encode()).hexdigest()[:20] + "Aa1"

    @classmethod
    def signed_in(cls, username):
        browser = Browser(cls.web_base)
        browser.sign_in(cls.kc_base, username, cls.user_password(username))
        return browser

    def web_audit(self, action):
        return subprocess.run(["docker", "exec", "-u", "postgres", self.db, "psql", "-U", "postgres", "-d", "webapp", "-tAc",
                               "SELECT user_name || '|' || coalesce(target, '') || '|' || result FROM audit_log WHERE action = '{}' ORDER BY id".format(action)],
                              check=True, capture_output=True, text=True).stdout.split()

    def mcp_audit_count(self, tool):
        return int(subprocess.run(["docker", "exec", "-u", "postgres", self.db, "psql", "-U", "postgres", "-d", "knowledge", "-tAc",
                                   "SELECT count(*) FROM mcp_audit_log WHERE action = '{}'".format(tool)], check=True, capture_output=True, text=True).stdout.strip())

    # --- tests -----------------------------------------------------------------------------------

    def test_1_sessions_and_roles(self):
        status, me = self.user.api("GET", "/api/me")
        self.assertEqual((200, "kb-user", "user"), (status, me["name"], me["profile"]))
        self.assertEqual("administrator", self.admin.api("GET", "/api/me")[1]["profile"])
        self.assertEqual(401, Browser(self.web_base).api("GET", "/api/me")[0], "no session, no access")
        self.assertEqual(403, self.user.api("GET", "/api/admin/overview")[0])
        self.assertEqual(403, self.user.api("POST", "/api/knowledge/themes", {"name": "x"})[0])
        no_csrf = self.user.open(self.web_base + "/api/conversations", data=b"{}", headers={"Content-Type": "application/json"}, method="POST")
        self.assertEqual(403, no_csrf[0], "no CSRF token, no change")
        self.assertTrue(any(line.startswith("kb-user|") for line in self.web_audit("login")))

    def test_3_front_end_is_served(self):
        """The React front end is in the jar: every front-end route loads the same page, the assets load, and the page is protected by CSP."""
        status, headers, page = self.user.open(self.web_base + "/", headers={"Accept": "text/html"})
        self.assertEqual(200, status)
        html = page.decode()
        self.assertIn('<div id="root">', html)
        self.assertIn("default-src 'self'", headers.get("Content-Security-Policy", ""))
        script = re.search(r'src="(/assets/[^"]+\.js)"', html).group(1)
        style = re.search(r'href="(/assets/[^"]+\.css)"', html).group(1)
        for route in ("/chat", "/chat/123", "/knowledge", "/admin/backups"):
            status, _, body = self.user.open(self.web_base + route, headers={"Accept": "text/html"})
            self.assertEqual((200, html), (status, body.decode()), route)
        for asset in (script, style, "/logo-brainplaysolutions.png"):
            self.assertEqual(200, self.user.open(self.web_base + asset)[0], asset)
        # Without a session the page sends the browser to the login.
        status, _, body = Browser(self.web_base).open(self.web_base + "/knowledge", headers={"Accept": "text/html"})
        self.assertIn(b"kc-form-login", body, "the login page of the auth-server")
        # Sign-out from JavaScript: the session ends and the auth-server logout address is returned.
        browser = self.signed_in("kb-user")
        browser.open(self.web_base + "/api/me")
        status, _, body = browser.open(self.web_base + "/logout", data=b"", method="POST",
                                       headers={"Accept": "application/json", "X-XSRF-TOKEN": browser.cookie("XSRF-TOKEN")})
        self.assertEqual(200, status)
        self.assertIn("/protocol/openid-connect/logout", json.loads(body)["redirectUrl"])
        self.assertEqual(401, browser.api("GET", "/api/me")[0], "the session has ended")

    def test_2_full_chat_with_knowledge_confirmation_and_blocked_address(self):
        # The administrator fills the knowledge base through the web-server.
        status, theme = self.admin.api("POST", "/api/knowledge/themes", {"name": "HR-" + uuid.uuid4().hex[:6], "description": "People"})
        self.assertEqual(201, status, theme)
        body, content_type = multipart({"theme": str(theme["id"])}, "remote-work.md", REMOTE_WORK.encode())
        status, document = self.admin.api("POST", "/api/knowledge/documents", body, content_type)
        self.assertEqual(202, status, document)
        deadline = time.time() + 120
        while self.user.api("GET", "/api/knowledge/documents/{}".format(document["id"]))[1]["status"] == "processing" and time.time() < deadline:
            time.sleep(1)
        self.assertEqual("ready", self.user.api("GET", "/api/knowledge/documents/{}".format(document["id"]))[1]["status"])

        # A full chat with a knowledge search.
        status, conversation = self.user.api("POST", "/api/conversations", {})
        self.assertEqual(201, status)
        cid = conversation["id"]
        status, events = self.user.api("POST", "/api/conversations/{}/messages".format(cid), {"content": "How much is the telework allowance?"},
                                       accept="text/event-stream")
        self.assertEqual(200, status, events)
        names = [name for name, _ in events]
        self.assertIn("tool", names)
        message = dict(events)["message"]
        self.assertIn("35 euros", message["content"])
        self.assertEqual("remote-work.md", message["sources"][0]["title"])
        self.assertEqual("done", names[-1])

        # write_file: waits for the user's confirmation; only the owner can answer.
        status, events = self.user.api("POST", "/api/conversations/{}/messages".format(cid), {"content": "Please write a note"}, accept="text/event-stream")
        confirmation = dict(events)["confirmation"]
        self.assertEqual("write_file", confirmation["tool"])
        self.assertEqual("itest-note.md", confirmation["arguments"]["filename"])
        self.assertFalse(os.path.exists(os.path.join(self.code_folder, "itest-note.md")), "not written before the confirmation")
        self.assertEqual(409, self.user.api("POST", "/api/conversations/{}/messages".format(cid), {"content": "hello"})[0])
        self.assertEqual(403, self.admin.api("POST", "/api/confirmations/" + confirmation["id"], {"approved": True})[0])
        self.assertEqual(403, self.other.api("POST", "/api/confirmations/" + confirmation["id"], {"approved": True})[0])
        status, events = self.user.api("POST", "/api/confirmations/" + confirmation["id"], {"approved": True}, accept="text/event-stream")
        self.assertEqual(200, status)
        self.assertIn("message", [name for name, _ in events])
        with open(os.path.join(self.code_folder, "itest-note.md"), encoding="utf-8") as f:
            self.assertEqual("# Note from the itest\n", f.read())
        self.assertEqual(404, self.user.api("POST", "/api/confirmations/" + confirmation["id"], {"approved": True})[0], "answered only once")

        # An address the user did not write is blocked by the web-server.
        before = self.mcp_audit_count("read_url")
        status, events = self.user.api("POST", "/api/conversations/{}/messages".format(cid), {"content": "Summarise http://example.org/page"},
                                       accept="text/event-stream")
        tool_events = [data for name, data in events if name == "tool"]
        self.assertEqual("blocked", tool_events[0]["status"])
        self.assertIn("Blocked", dict(events)["message"]["content"])
        self.assertEqual(before, self.mcp_audit_count("read_url"), "the mcp-server was never asked")
        self.assertTrue(any("169.254.169.254" in line for line in self.web_audit("read_url blocked")))

        # The conversation is stored with its messages and sources; it is private.
        status, stored = self.user.api("GET", "/api/conversations/{}".format(cid))
        self.assertEqual(["user", "tool", "assistant"], [m["role"] for m in stored["messages"][:3]])
        self.assertTrue(any(s["title"] == "remote-work.md" for s in stored["sources"]))
        self.assertEqual("How much is the telework allowance?", stored["conversation"]["title"])
        self.assertEqual(404, self.other.api("GET", "/api/conversations/{}".format(cid))[0])
        self.assertEqual(403, self.other.api("GET", "/api/conversations?all=true")[0])
        status, everything = self.admin.api("GET", "/api/conversations?all=true")
        self.assertIn(cid, [c["id"] for c in everything])
        status, as_admin = self.admin.api("GET", "/api/conversations/{}".format(cid))
        self.assertTrue(as_admin["readOnly"])
        self.assertEqual(403, self.admin.api("POST", "/api/conversations/{}/messages".format(cid), {"content": "hi"})[0])

        # Administration: overview and audit log.
        status, overview = self.admin.api("GET", "/api/admin/overview")
        self.assertEqual(200, status)
        self.assertGreaterEqual(overview["blockedAddressesLast7d"], 1)
        status, audit = self.admin.api("GET", "/api/admin/audit?action=confirm%20write_file")
        self.assertEqual("approved", audit[0]["result"])
        self.assertTrue(any(r["action"] == "chat message" for r in self.admin.api("GET", "/api/admin/audit?user=kb-user")[1]))


if __name__ == "__main__":
    unittest.main()
