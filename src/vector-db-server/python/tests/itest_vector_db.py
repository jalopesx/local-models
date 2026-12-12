"""Integration test of the vector-db-server initialisation (src/vector-db-server/config).

Starts a disposable pgvector container with the repository's init script and pg_hba.conf,
then checks the access rules of every database user. Needs Docker; uses only the standard library.

Run with: python -m unittest discover -s src/vector-db-server/python/tests -p "itest_*.py"
"""

import os
import secrets
import shutil
import subprocess
import sys
import time
import unittest
import uuid

# Tests of other images are imported from their folders; image versions come from the root pom.xml.
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
for _folder in ('k8s',):
    sys.path.insert(0, os.path.join(REPO, "src", _folder, "python", "tests"))

from project_images import image  # noqa: E402

CONFIG = os.path.join(REPO, "src", "vector-db-server", "config")
IMAGE = image("vector-db-server")
USERS = ("mcp", "webapp", "keycloak", "backup", "restore")
OWNED_DATABASES = {"mcp": "knowledge", "webapp": "webapp", "keycloak": "keycloak"}
DATABASES = ("knowledge", "webapp", "keycloak")


def docker_available():
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


@unittest.skipUnless(docker_available(), "Docker is not available")
class VectorDbInitTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.name = "itest-vector-db-" + uuid.uuid4().hex[:8]
        cls.passwords = {user: secrets.token_urlsafe(24) for user in USERS}
        env = ["-e", "POSTGRES_PASSWORD=" + secrets.token_urlsafe(24)]
        for user, password in cls.passwords.items():
            env += ["-e", "{}_DB_PASSWORD={}".format(user.upper(), password)]
        try:
            subprocess.run(
                ["docker", "run", "-d", "--name", cls.name, *env,
                 "-v", os.path.join(CONFIG, "initdb") + ":/docker-entrypoint-initdb.d:ro",
                 "-v", os.path.join(CONFIG, "pg_hba.conf") + ":/etc/postgresql/hba/pg_hba.conf:ro",
                 IMAGE, "-c", "hba_file=/etc/postgresql/hba/pg_hba.conf"],
                check=True, capture_output=True)
            cls.wait_until_ready()
        except BaseException:
            # tearDownClass does not run when setUpClass fails: remove the containers here.
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["docker", "rm", "-f", cls.name], capture_output=True)

    @classmethod
    def wait_until_ready(cls):
        # The temporary server used during initialisation does not listen on TCP,
        # so pg_isready on 127.0.0.1 only succeeds once the final server is up.
        deadline = time.time() + 120
        while time.time() < deadline:
            ready = subprocess.run(["docker", "exec", cls.name, "pg_isready", "-h", "127.0.0.1", "-q"], capture_output=True)
            if ready.returncode == 0:
                return
            state = subprocess.run(["docker", "inspect", "-f", "{{.State.Running}}", cls.name], capture_output=True, text=True)
            if state.stdout.strip() != "true":
                logs = subprocess.run(["docker", "logs", cls.name], capture_output=True, text=True)
                raise RuntimeError("vector-db container stopped:\n" + logs.stdout + logs.stderr)
            time.sleep(1)
        raise TimeoutError("vector-db container not ready after 120 s")

    def psql(self, user, database, sql, password=None):
        """Runs SQL over TCP (so pg_hba host rules apply). Returns the completed process."""
        password = self.passwords[user] if password is None else password
        return subprocess.run(
            ["docker", "exec", "-e", "PGPASSWORD=" + password, self.name,
             "psql", "-h", "127.0.0.1", "-U", user, "-d", database, "-v", "ON_ERROR_STOP=1", "-tAc", sql],
            capture_output=True, text=True)

    def assertSql(self, user, database, sql):
        result = self.psql(user, database, sql)
        self.assertEqual(0, result.returncode, "{}@{}: {}".format(user, database, result.stderr))
        return result.stdout.strip()

    def assertSqlFails(self, user, database, sql, expected):
        result = self.psql(user, database, sql)
        self.assertNotEqual(0, result.returncode, "{}@{} should fail: {}".format(user, database, sql))
        self.assertIn(expected, result.stderr)

    def test_owners_connect_only_to_their_own_database(self):
        for user, own in OWNED_DATABASES.items():
            self.assertEqual(user, self.assertSql(user, own, "SELECT current_user"))
            for other in DATABASES + ("postgres", "template1", "template_vector"):
                if other != own:
                    self.assertSqlFails(user, other, "SELECT 1", "no pg_hba.conf entry")

    def test_databases_are_owned_by_their_component(self):
        for user, own in OWNED_DATABASES.items():
            self.assertEqual(user, self.assertSql(user, own, "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database()"))

    def test_wrong_password_and_superuser_are_rejected(self):
        result = self.psql("mcp", "knowledge", "SELECT 1", password="wrong-password")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("password authentication failed", result.stderr)
        result = subprocess.run(
            ["docker", "exec", "-e", "PGPASSWORD=x", self.name, "psql", "-h", "127.0.0.1", "-U", "postgres", "-d", "postgres", "-tAc", "SELECT 1"],
            capture_output=True, text=True)
        self.assertNotEqual(0, result.returncode)
        self.assertIn("no pg_hba.conf entry", result.stderr)

    def test_vector_extension_is_available_in_knowledge(self):
        self.assertSql("mcp", "knowledge",
                       "CREATE TABLE itest_chunk (id int PRIMARY KEY, embedding vector(3));"
                       "CREATE INDEX ON itest_chunk USING hnsw (embedding vector_cosine_ops);"
                       "INSERT INTO itest_chunk VALUES (1, '[1,0,0]'), (2, '[0,1,0]');")
        nearest = self.assertSql("mcp", "knowledge", "SELECT id FROM itest_chunk ORDER BY embedding <=> '[0.9,0.1,0]' LIMIT 1")
        self.assertEqual("1", nearest)
        self.assertSql("mcp", "knowledge", "DROP TABLE itest_chunk")

    def test_backup_reads_every_database_and_cannot_write(self):
        for user, own in OWNED_DATABASES.items():
            self.assertSql(user, own, "CREATE TABLE itest_backup (value text); INSERT INTO itest_backup VALUES ('{}')".format(own))
            try:
                self.assertEqual(own, self.assertSql("backup", own, "SELECT value FROM itest_backup"))
                self.assertSqlFails("backup", own, "SET transaction_read_only = off; INSERT INTO itest_backup VALUES ('x')", "permission denied")
                self.assertSqlFails("backup", own, "SET transaction_read_only = off; CREATE TABLE itest_other (id int)", "permission denied")
                self.assertSqlFails("backup", own, "SET transaction_read_only = off; CREATE TEMP TABLE itest_temp (id int)", "permission denied")
            finally:
                self.assertSql(user, own, "DROP TABLE itest_backup")
        self.assertSqlFails("backup", "postgres", "SELECT 1", "no pg_hba.conf entry")

    def test_restore_recreates_the_knowledge_database_with_vector(self):
        # A restore drops and recreates the databases; pgvector is not a trusted extension,
        # so "knowledge" is recreated from the template_vector template.
        self.assertSql("restore", "postgres", "DROP DATABASE knowledge WITH (FORCE)")
        self.assertSql("restore", "postgres", "CREATE DATABASE knowledge OWNER mcp TEMPLATE template_vector")
        self.assertSql("restore", "postgres", "REVOKE ALL ON DATABASE knowledge FROM PUBLIC; GRANT CONNECT ON DATABASE knowledge TO backup, restore")
        self.assertEqual("vector", self.assertSql("mcp", "knowledge", "SELECT extname FROM pg_extension WHERE extname = 'vector'"))
        self.assertSql("restore", "postgres", "DROP DATABASE webapp WITH (FORCE)")
        self.assertSql("restore", "postgres", "CREATE DATABASE webapp OWNER webapp")
        self.assertSql("restore", "postgres", "REVOKE ALL ON DATABASE webapp FROM PUBLIC; GRANT CONNECT ON DATABASE webapp TO backup, restore")
        self.assertEqual("webapp", self.assertSql("webapp", "webapp", "SELECT current_user"))


if __name__ == "__main__":
    unittest.main()
