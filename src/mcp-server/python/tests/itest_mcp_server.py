"""Integration test of the mcp-server image with the real knowledge database and auth-server.

Starts in disposable containers: the vector-db-server (repository init script), the auth-server
(realm local-models), a fake embedding-server (hashed words, 1024 dimensions) and the mcp-server.
Users sign in to Keycloak with the authorisation code flow of the web-server client, and their
access tokens are sent to the mcp-server, as the web-server will do. Checks (acceptance of P4):
- a user can search but cannot change the knowledge base; an administrator uploads documents;
- the ingestion worker extracts (including OCR), chunks, embeds and stores them; search finds them,
  filtered by theme and only from ready documents; a broken document gets status error;
- every call is in the audit log; the housekeeping deletes old audit records;
- write_file writes in the code folder; read_url refuses internal addresses.

Needs Docker; uses only the standard library on the host.
Run with: python -m unittest discover -s src/mcp-server/python/tests -p "itest_*.py"
"""

import base64
import hashlib
import http.cookiejar
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.parse
import urllib.request
import uuid

# Tests of other images are imported from their folders; image versions come from the root pom.xml.
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
for _folder in ('auth-server',):
    sys.path.insert(0, os.path.join(REPO, "src", _folder, "python", "tests"))

from itest_auth_server import (DB_IMAGE, REALM, LocalhostCookiePolicy, NoRedirect, build_auth_image, docker, docker_available,  # noqa: E402
                               form_action, free_port, navigate)
from itest_auth_server import IMAGE as AUTH_IMAGE  # noqa: E402

MCP_DIR = os.path.join(REPO, "src", "mcp-server")
MCP_IMAGE = "mcp-server:itest"
WEB_SERVER_URL = "http://localhost:8080"
VECTOR_DB_CONFIG = os.path.join(REPO, "src", "vector-db-server", "config")


def build_mcp_image(tag):
    """Builds the mcp-server image as src/mcp-server/build-mcp-server.ps1 does (context src/mcp-server)."""
    subprocess.run(["docker", "build", "-q", "-t", tag, "-f", os.path.join(MCP_DIR, "docker", "Dockerfile"), MCP_DIR], check=True, capture_output=True)

# Fake embedding-server: the same POST /embed interface as Text Embeddings Inference. Every word
# adds 1 to one of 1024 dimensions, so texts that share words are close (cosine similarity).
FAKE_EMBEDDINGS = r'''
import http.server, json, math, re, zlib
def embed(text):
    v = [0.0] * 1024
    for word in re.findall(r"\w{3,}", text.lower()):
        v[zlib.crc32(word.encode()) % 1024] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        data = json.dumps([embed(t) for t in body["inputs"]]).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
http.server.ThreadingHTTPServer(("0.0.0.0", 8080), H).serve_forever()
'''

REMOTE_WORK = ("# Remote work policy\n\nEmployees working remotely at least eight days per month receive a monthly "
               "telework allowance of 35 euros, paid with the salary.\n\n## Equipment\n\nThe company lends a laptop and a headset.\n")
CALIBRATION = "O procedimento QP-07 define a calibração anual dos equipamentos de medição e o arquivo dos registos durante cinco anos."


def scanned_pdf(text):
    """A one-page PDF that is only an image of the text, built with the mcp-server image's PyMuPDF."""
    script = ("import pymupdf,sys\nsrc=pymupdf.open(); p=src.new_page(width=595,height=842)\n"
              "p.insert_textbox(pymupdf.Rect(50,50,545,800), sys.argv[1], fontsize=13, fontname='helv')\n"
              "png=p.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY).tobytes('png')\n"
              "out=pymupdf.open(); q=out.new_page(width=595,height=842); q.insert_image(q.rect, stream=png)\n"
              "sys.stdout.buffer.write(out.tobytes())\n")
    return subprocess.run(["docker", "run", "--rm", "--entrypoint", "python", MCP_IMAGE, "-c", script, text], check=True, capture_output=True).stdout


def multipart(fields, file_name, data):
    boundary = "----itest-" + uuid.uuid4().hex
    parts = ['--{}\r\nContent-Disposition: form-data; name="{}"\r\n\r\n{}\r\n'.format(boundary, k, v).encode() for k, v in fields.items()]
    parts.append('--{}\r\nContent-Disposition: form-data; name="file"; filename="{}"\r\nContent-Type: application/octet-stream\r\n\r\n'
                 .format(boundary, file_name).encode() + data + b"\r\n")
    parts.append("--{}--\r\n".format(boundary).encode())
    return b"".join(parts), "multipart/form-data; boundary=" + boundary


@unittest.skipUnless(docker_available(), "Docker is not available")
class McpServerIntegrationTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        suffix = uuid.uuid4().hex[:8]
        cls.network = "itest-mcp-" + suffix
        cls.db = "itest-mcp-db-" + suffix
        cls.keycloak = "itest-mcp-kc-" + suffix
        cls.embedding = "itest-mcp-emb-" + suffix
        cls.mcp = "itest-mcp-srv-" + suffix
        cls.kc_port = free_port()
        cls.kc_base = "http://localhost:{}".format(cls.kc_port)
        cls.mcp_port = free_port()
        cls.base = "http://127.0.0.1:{}".format(cls.mcp_port)
        cls.passwords = {user: secrets.token_urlsafe(24) for user in ("mcp", "webapp", "keycloak", "backup", "restore")}
        cls.bootstrap_password = secrets.token_urlsafe(24)
        cls.client_secret = secrets.token_urlsafe(24)
        cls._tmp = tempfile.TemporaryDirectory()
        cls.code_folder = os.path.join(cls._tmp.name, "code")
        os.makedirs(cls.code_folder)
        try:
            build_auth_image(AUTH_IMAGE)
            build_mcp_image(MCP_IMAGE)
            docker("network", "create", cls.network)
            env = ["-e", "POSTGRES_PASSWORD=" + secrets.token_urlsafe(24)]
            for user, password in cls.passwords.items():
                env += ["-e", "{}_DB_PASSWORD={}".format(user.upper(), password)]
            docker("run", "-d", "--name", cls.db, "--network", cls.network, *env,
                   "-v", os.path.join(VECTOR_DB_CONFIG, "initdb") + ":/docker-entrypoint-initdb.d:ro",
                   "-v", os.path.join(VECTOR_DB_CONFIG, "pg_hba.conf") + ":/etc/postgresql/hba/pg_hba.conf:ro",
                   DB_IMAGE, "-c", "hba_file=/etc/postgresql/hba/pg_hba.conf")
            docker("run", "-d", "--name", cls.embedding, "--network", cls.network, "python:3.12-slim-trixie", "python", "-c", FAKE_EMBEDDINGS)
            cls.wait_for_database()
            docker("run", "-d", "--name", cls.keycloak, "--network", cls.network, "-p", "127.0.0.1:{}:8080".format(cls.kc_port),
                   "-e", "KC_DB_URL=jdbc:postgresql://{}:5432/keycloak".format(cls.db), "-e", "KC_DB_USERNAME=keycloak",
                   "-e", "KC_DB_PASSWORD=" + cls.passwords["keycloak"], "-e", "KC_HOSTNAME=" + cls.kc_base, "-e", "KC_HTTP_ENABLED=true",
                   "-e", "KC_HOSTNAME_BACKCHANNEL_DYNAMIC=true", "-e", "KC_CACHE=local",
                   "-e", "KC_BOOTSTRAP_ADMIN_USERNAME=itest", "-e", "KC_BOOTSTRAP_ADMIN_PASSWORD=" + cls.bootstrap_password,
                   "-e", "WEB_SERVER_URL=" + WEB_SERVER_URL, "-e", "WEB_SERVER_CLIENT_SECRET=" + cls.client_secret,
                   "-e", "AUTH_FIRST_ADMIN_USERNAME=first-admin", "-e", "AUTH_FIRST_ADMIN_PASSWORD=Tmp-" + secrets.token_urlsafe(16) + "7a",
                   AUTH_IMAGE)
            cls.write_mcp_config()
            docker("run", "-d", "--name", cls.mcp, "--network", cls.network, "-p", "127.0.0.1:{}:5000".format(cls.mcp_port),
                   "-e", "MCP_CONFIG=/app/config/config.yaml", "-e", "KNOWLEDGE_DB_PASSWORD=" + cls.passwords["mcp"],
                   "-v", os.path.join(cls._tmp.name, "config") + ":/app/config:ro", "-v", cls.code_folder + ":/app/code_folder", MCP_IMAGE)
            cls.wait_for(cls.kc_base + "/realms/" + REALM, cls.keycloak, 240)
            cls.wait_for(cls.base + "/health/ready", cls.mcp, 120)
            master = cls.password_grant("master", "itest", cls.bootstrap_password)
            cls.create_user(master, "kb-admin", "administrator")
            cls.create_user(master, "kb-user", None)
            cls.admin_token = cls.sign_in("kb-admin")
            cls.user_token = cls.sign_in("kb-user")
        except BaseException:
            # tearDownClass does not run when setUpClass fails: remove the containers here.
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        for name in (cls.mcp, cls.keycloak, cls.embedding, cls.db):
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        subprocess.run(["docker", "network", "rm", cls.network], capture_output=True)
        cls._tmp.cleanup()

    # --- environment -----------------------------------------------------------------------------

    @classmethod
    def write_mcp_config(cls):
        with open(os.path.join(MCP_DIR, "config", "config.yaml"), encoding="utf-8") as f:
            config = f.read()
        replacements = {
            "host: vector-db-server.local-models.svc.cluster.local": "host: " + cls.db,
            "url: http://embedding-server.local-models.svc.cluster.local:8080": "url: http://{}:8080".format(cls.embedding),
            "issuer: http://localhost:8180/realms/local-models": "issuer: {}/realms/{}".format(cls.kc_base, REALM),
            "jwks-url: http://auth-server.local-models.svc.cluster.local:8180/": "jwks-url: http://{}:8080/".format(cls.keycloak),
            "poll-seconds: 5": "poll-seconds: 1",
        }
        for old, new in replacements.items():
            assert old in config, old
            config = config.replace(old, new)
        os.makedirs(os.path.join(cls._tmp.name, "config"))
        with open(os.path.join(cls._tmp.name, "config", "config.yaml"), "w", encoding="utf-8") as f:
            f.write(config)

    @classmethod
    def wait_for_database(cls):
        deadline = time.time() + 60
        while time.time() < deadline:
            # The init script runs on a temporary server first; wait for the final one with the databases.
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
    def password_grant(cls, realm, username, password):
        data = urllib.parse.urlencode({"grant_type": "password", "client_id": "admin-cli", "username": username, "password": password}).encode()
        with urllib.request.urlopen(urllib.request.Request("{}/realms/{}/protocol/openid-connect/token".format(cls.kc_base, realm), data=data), timeout=10) as r:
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
    def sign_in(cls, username):
        """Authorisation code flow with PKCE of the web-server client, as the web-server does."""
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        redirect_uri = WEB_SERVER_URL + "/login/oauth2/code/keycloak"
        browser = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar(policy=LocalhostCookiePolicy())), NoRedirect)
        query = urllib.parse.urlencode({"client_id": "web-server", "response_type": "code", "scope": "openid", "redirect_uri": redirect_uri,
                                        "state": secrets.token_urlsafe(8), "code_challenge": challenge, "code_challenge_method": "S256"})
        kind, page = navigate(browser, "{}/realms/{}/protocol/openid-connect/auth?{}".format(cls.kc_base, REALM, query))
        login = urllib.parse.urlencode({"username": username, "password": cls.user_password(username)}).encode()
        kind, location = navigate(browser, form_action(page, "kc-form-login"), data=login)
        assert kind == "redirect", "sign-in of {} did not redirect".format(username)
        code = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)["code"][0]
        data = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri, "client_id": "web-server",
                                       "client_secret": cls.client_secret, "code_verifier": verifier}).encode()
        with urllib.request.urlopen(urllib.request.Request("{}/realms/{}/protocol/openid-connect/token".format(cls.kc_base, REALM), data=data), timeout=10) as r:
            return json.load(r)["access_token"]

    # --- helpers ---------------------------------------------------------------------------------

    def http(self, method, path, token, body=None, content_type=None):
        headers = {"Authorization": "Bearer " + token} if token else {}
        data = body
        if isinstance(body, dict):
            data, content_type = json.dumps(body).encode(), "application/json"
        if content_type:
            headers["Content-Type"] = content_type
        if path.startswith("/mcp"):
            headers["Accept"] = "application/json, text/event-stream"
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=60) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        return status, json.loads(raw) if raw else None

    def tool(self, token, name, arguments):
        status, response = self.http("POST", "/mcp/", token, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})
        self.assertEqual(200, status, response)
        result = response["result"]
        text = result["content"][0]["text"]
        return (True, text) if result.get("isError") else (False, json.loads(text))

    def upload(self, token, theme_id, file_name, data):
        body, content_type = multipart({"theme": str(theme_id)}, file_name, data)
        return self.http("POST", "/admin/api/documents", token, body, content_type)

    def wait_until_processed(self, document_id, seconds=180):
        deadline = time.time() + seconds
        while time.time() < deadline:
            document = self.http("GET", "/admin/api/documents/{}".format(document_id), self.admin_token)[1]
            if document["status"] != "processing":
                return document
            time.sleep(1)
        self.fail("document {} still processing".format(document_id))

    def sql(self, query):
        return subprocess.run(["docker", "exec", "-u", "postgres", self.db, "psql", "-U", "postgres", "-d", "knowledge", "-tAc", query], check=True, capture_output=True, text=True).stdout.strip()

    # --- tests -----------------------------------------------------------------------------------

    def test_knowledge_base_acceptance(self):
        # A user cannot change the knowledge base.
        status, body = self.http("POST", "/admin/api/themes", self.user_token, {"name": "Forbidden"})
        self.assertEqual(403, status, body)

        # The administrator creates themes and uploads a Markdown file and a scanned PDF (OCR).
        status, hr = self.http("POST", "/admin/api/themes", self.admin_token, {"name": "Human Resources", "description": "Policies"})
        self.assertEqual(201, status, hr)
        quality = self.http("POST", "/admin/api/themes", self.admin_token, {"name": "Quality"})[1]
        self.assertEqual(403, self.upload(self.user_token, hr["id"], "remote-work.md", REMOTE_WORK.encode())[0])
        status, policy = self.upload(self.admin_token, hr["id"], "remote-work.md", REMOTE_WORK.encode())
        self.assertEqual(202, status, policy)
        self.assertEqual(409, self.upload(self.admin_token, hr["id"], "copy.md", REMOTE_WORK.encode())[0])
        procedure = self.upload(self.admin_token, quality["id"], "qp-07-scan.pdf", scanned_pdf(CALIBRATION))[1]
        broken = self.upload(self.admin_token, quality["id"], "broken.pdf", b"%PDF-1.7 this is not a real PDF")[1]

        self.assertEqual("ready", self.wait_until_processed(policy["id"])["status"])
        ocr = self.wait_until_processed(procedure["id"])
        self.assertEqual("ready", ocr["status"], ocr.get("error_message"))
        failed = self.wait_until_processed(broken["id"])
        self.assertEqual("error", failed["status"])
        self.assertIn("PDF", failed["error_message"])
        self.assertEqual("0", self.sql("select count(*) from chunks where document_id = {}".format(broken["id"])))

        # The user searches: the right document, with its theme and section; the theme filter is respected.
        error, found = self.tool(self.user_token, "search_knowledge", {"query": "monthly telework allowance euros"})
        self.assertFalse(error, found)
        best = found["results"][0]
        self.assertEqual(("remote-work.md", "Human Resources", "Remote work policy"), (best["document"], best["theme"], best["section"]))
        self.assertIn("35 euros", best["text"])
        error, found = self.tool(self.user_token, "search_knowledge", {"query": "calibração anual equipamentos medição", "themes": ["Quality"]})
        self.assertEqual("qp-07-scan.pdf", found["results"][0]["document"])
        self.assertEqual(1, found["results"][0]["page"])
        self.assertTrue(all(r["theme"] == "Quality" and r["document"] != "broken.pdf" for r in found["results"]))
        error, themes = self.tool(self.user_token, "list_themes", {})
        self.assertIn({"name": "Human Resources", "description": "Policies", "ready_documents": 1}, themes["themes"])

        # Removing a document removes its chunks; it is no longer found.
        self.assertEqual(204, self.http("DELETE", "/admin/api/documents/{}".format(policy["id"]), self.admin_token)[0])
        self.assertEqual("0", self.sql("select count(*) from chunks where document_id = {}".format(policy["id"])))
        error, found = self.tool(self.user_token, "search_knowledge", {"query": "monthly telework allowance euros", "themes": ["Human Resources"]})
        self.assertEqual([], found["results"])

        # Every call is in the audit log, with the user who made it.
        audit = self.sql("select user_name || ' ' || action || ' ' || split_part(result, ' ', 1) from mcp_audit_log order by id")
        for line in ("kb-user create_theme 403", "kb-admin create_theme 201", "kb-user upload_document 403", "kb-admin upload_document 202",
                     "kb-admin upload_document 409", "kb-user search_knowledge ok", "kb-admin delete_document 204"):
            self.assertIn(line, audit.splitlines())
        self.assertEqual("3", self.sql("select count(*) from mcp_audit_log where entry_point = 'system' and action = 'ingest_document'"))

    def test_write_file_and_read_url(self):
        error, result = self.tool(self.user_token, "write_file", {"filename": "generated/hello.py", "content": "print('hello')\n"})
        self.assertFalse(error, result)
        with open(os.path.join(self.code_folder, "generated", "hello.py"), encoding="utf-8") as f:
            self.assertEqual("print('hello')\n", f.read())
        error, message = self.tool(self.user_token, "read_url", {"url": "http://{}:5432/".format(self.db)})
        self.assertTrue(error)
        self.assertIn("private or internal", message)
        self.assertIn("kb-user read_url error: the address resolves to a private or internal network address",
                      self.sql("select user_name || ' ' || action || ' ' || result from mcp_audit_log where action = 'read_url'"))

    def test_token_checks(self):
        self.assertEqual(401, self.http("GET", "/admin/api/themes", None)[0])
        self.assertEqual(401, self.http("GET", "/admin/api/themes", self.user_token + "x")[0])
        self.assertEqual(200, self.http("GET", "/admin/api/themes", self.user_token)[0])

    def test_zz_housekeeping_deletes_old_audit_records(self):
        self.sql("insert into mcp_audit_log (\"timestamp\", entry_point, user_name, action, result) values (now() - interval '40 days', 'mcp', 'old', 'list_files', 'ok')")
        output = subprocess.run(["docker", "exec", self.mcp, "python", "-c",
                                 "from mcp_server.__main__ import build; from mcp_server.config import Config\n"
                                 "s = build(Config.load()); print(s.background[1].run_once())"], check=True, capture_output=True, text=True).stdout
        self.assertGreaterEqual(int(output.strip().splitlines()[-1]), 1)
        self.assertEqual("0", self.sql("select count(*) from mcp_audit_log where user_name = 'old'"))
        self.assertIn("deleted", self.sql("select result from mcp_audit_log where action = 'housekeeping'"))


if __name__ == "__main__":
    unittest.main()
