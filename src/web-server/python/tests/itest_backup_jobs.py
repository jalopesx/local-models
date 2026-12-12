"""Integration test of the backup and restore Job scripts of the web-server (src/web-server/java/resources/backup).

Starts a disposable vector-db-server (repository init script and pg_hba.conf), fills the three databases,
runs backup.sh as the read-only "backup" user, changes the data, runs restore.sh as the "restore" user
(not a superuser) and checks that the data, the owners and the access rules are back. Needs Docker.

Run with: python -m unittest discover -s src/web-server/python/tests -p "itest_*.py"
"""

import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

# Tests of other images are imported from their folders; image versions come from the root pom.xml.
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
for _folder in ('vector-db-server',):
    sys.path.insert(0, os.path.join(REPO, "src", _folder, "python", "tests"))

from itest_vector_db import CONFIG, IMAGE, USERS, docker_available  # noqa: E402

SCRIPTS = os.path.join(REPO, "src", "web-server", "java", "resources", "backup")
FOLDER = "backup-20261211-120000"


@unittest.skipUnless(docker_available(), "Docker is not available")
class BackupJobsTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        suffix = uuid.uuid4().hex[:8]
        cls.network = "itest-backup-" + suffix
        cls.db = "itest-backup-db-" + suffix
        cls.folder = tempfile.mkdtemp(prefix="itest-backups-")
        cls.passwords = {user: secrets.token_urlsafe(24) for user in USERS}
        env = ["-e", "POSTGRES_PASSWORD=" + secrets.token_urlsafe(24)]
        for user, password in cls.passwords.items():
            env += ["-e", "{}_DB_PASSWORD={}".format(user.upper(), password)]
        try:
            subprocess.run(["docker", "network", "create", cls.network], check=True, capture_output=True)
            subprocess.run(
                ["docker", "run", "-d", "--name", cls.db, "--network", cls.network, *env,
                 "-v", os.path.join(CONFIG, "initdb") + ":/docker-entrypoint-initdb.d:ro",
                 "-v", os.path.join(CONFIG, "pg_hba.conf") + ":/etc/postgresql/hba/pg_hba.conf:ro",
                 IMAGE, "-c", "hba_file=/etc/postgresql/hba/pg_hba.conf"],
                check=True, capture_output=True)
            cls.wait_until_ready()
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        # The job containers write as root: remove the files from a container before removing the folder.
        subprocess.run(["docker", "run", "--rm", "-v", cls.folder + ":/backups", "--entrypoint", "sh", IMAGE, "-c", "rm -rf /backups/* /backups/.[!.]*"],
                       capture_output=True)
        shutil.rmtree(cls.folder, ignore_errors=True)
        subprocess.run(["docker", "rm", "-f", cls.db], capture_output=True)
        subprocess.run(["docker", "network", "rm", cls.network], capture_output=True)

    @classmethod
    def wait_until_ready(cls):
        deadline = time.time() + 120
        while time.time() < deadline:
            if subprocess.run(["docker", "exec", cls.db, "pg_isready", "-h", "127.0.0.1", "-q"], capture_output=True).returncode == 0:
                return
            time.sleep(1)
        raise TimeoutError("vector-db container not ready after 120 s")

    @classmethod
    def psql(cls, user, database, sql):
        result = subprocess.run(
            ["docker", "exec", "-e", "PGPASSWORD=" + cls.passwords[user], cls.db,
             "psql", "-h", "127.0.0.1", "-U", user, "-d", database, "-v", "ON_ERROR_STOP=1", "-tAc", sql],
            capture_output=True, text=True)
        return result

    @classmethod
    def ok(cls, user, database, sql):
        result = cls.psql(user, database, sql)
        if result.returncode != 0:
            raise AssertionError("{}@{}: {}\n{}".format(user, database, sql, result.stderr))
        return result.stdout.strip()

    @classmethod
    def job(cls, kind, password_user, extra_env):
        env = ["-e", "PGHOST=" + cls.db, "-e", "PGPASSWORD=" + cls.passwords[password_user]]
        for key, value in extra_env.items():
            env += ["-e", "{}={}".format(key, value)]
        return subprocess.run(
            ["docker", "run", "--rm", "--network", cls.network, *env, "-v", cls.folder + ":/backups",
             "-v", os.path.join(SCRIPTS, kind + ".sh") + ":/job.sh:ro", "--entrypoint", "sh", IMAGE, "/job.sh"],
            capture_output=True, text=True)

    def test_backup_and_restore(self):
        # Data in the three databases, created by their owners.
        self.ok("mcp", "knowledge", "CREATE TABLE chunks (id int PRIMARY KEY, text text, embedding vector(3));"
                                    "INSERT INTO chunks VALUES (1, 'first', '[1,0,0]'), (2, 'second', '[0,1,0]')")
        self.ok("webapp", "webapp", "CREATE TABLE conversations (id int PRIMARY KEY, title text); INSERT INTO conversations VALUES (1, 'kept')")
        self.ok("keycloak", "keycloak", "CREATE TABLE user_entity (id text PRIMARY KEY); INSERT INTO user_entity VALUES ('admin')")

        backup = self.job("backup", "backup", {"BACKUP_FOLDER": FOLDER, "BACKUP_KIND": "manual", "BACKUP_REQUESTED_BY": "root",
                                               "BACKUP_REQUESTED_AT": "2026-12-11T12:00:00Z"})
        self.assertEqual(0, backup.returncode, backup.stdout + backup.stderr)
        target = os.path.join(self.folder, FOLDER)
        self.assertEqual(["backup.json", "keycloak.dump", "knowledge.dump", "webapp.dump"], sorted(os.listdir(target)))
        with open(os.path.join(target, "backup.json"), encoding="utf-8") as f:
            metadata = json.load(f)
        self.assertEqual("manual", metadata["kind"])
        self.assertEqual("root", metadata["requested_by"])
        self.assertEqual(["knowledge", "webapp", "keycloak"], metadata["databases"])
        self.assertEqual([FOLDER], [n for n in os.listdir(self.folder)], "no partial folder is left")

        # Changes after the backup, which the restore must undo.
        self.ok("mcp", "knowledge", "DELETE FROM chunks WHERE id = 1; CREATE TABLE extra (x int)")
        self.ok("webapp", "webapp", "UPDATE conversations SET title = 'changed'")
        self.ok("keycloak", "keycloak", "DROP TABLE user_entity")

        restore = self.job("restore", "restore", {"BACKUP_FOLDER": FOLDER})
        self.assertEqual(0, restore.returncode, restore.stdout + restore.stderr)

        self.assertEqual("2", self.ok("mcp", "knowledge", "SELECT count(*) FROM chunks"))
        self.assertEqual("1", self.ok("mcp", "knowledge", "SELECT id FROM chunks ORDER BY embedding <-> '[1,0,0]' LIMIT 1"))
        self.assertEqual("0", self.ok("mcp", "knowledge", "SELECT count(*) FROM pg_tables WHERE tablename = 'extra'"))
        self.assertEqual("kept", self.ok("webapp", "webapp", "SELECT title FROM conversations"))
        self.assertEqual("admin", self.ok("keycloak", "keycloak", "SELECT id FROM user_entity"))
        # Owners can still write; the access rules are back.
        self.ok("mcp", "knowledge", "INSERT INTO chunks VALUES (3, 'third', '[0,0,1]')")
        self.assertEqual("mcp", self.ok("mcp", "knowledge", "SELECT tableowner FROM pg_tables WHERE tablename = 'chunks'"))
        self.assertEqual("webapp", self.ok("webapp", "webapp", "SELECT pg_catalog.pg_get_userbyid(datdba) FROM pg_database WHERE datname = 'webapp'"))
        self.assertEqual("1", self.ok("backup", "webapp", "SELECT count(*) FROM conversations"))
        self.assertNotEqual(0, self.psql("backup", "webapp", "INSERT INTO conversations VALUES (2, 'x')").returncode, "backup stays read-only")
        self.assertNotEqual(0, self.psql("mcp", "webapp", "SELECT 1").returncode, "mcp cannot open webapp")
        self.assertEqual("f", self.ok("restore", "postgres", "SELECT has_database_privilege('public', 'webapp', 'CONNECT')"))

    def test_restore_refuses_an_incomplete_backup(self):
        os.makedirs(os.path.join(self.folder, "backup-20261211-130000"), exist_ok=True)
        result = self.job("restore", "restore", {"BACKUP_FOLDER": "backup-20261211-130000"})
        self.assertNotEqual(0, result.returncode)
        self.assertIn("missing", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
