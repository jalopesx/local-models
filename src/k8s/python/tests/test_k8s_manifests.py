"""Consistency checks for the Kubernetes manifests (src/<image-name>/k8s) and Helm charts (src/<image-name>/helm)
of all the images, and for the cluster-wide objects in src/k8s/k8s.

Run with: python -m unittest discover -s src/k8s/python/tests  (needs PyYAML)
"""

import json
import os
import re
import shutil
import subprocess
import unittest

import yaml

from project_images import REPO, filtered, read_filtered

SRC = os.path.join(REPO, "src")
VECTOR_DB_CONFIG = os.path.join(SRC, "vector-db-server", "config")
VECTOR_DB_FILES = {"10-databases.sh": os.path.join("initdb", "10-databases.sh"), "pg_hba.conf": "pg_hba.conf"}
MCP_CONFIG = os.path.join(SRC, "mcp-server", "config", "config.yaml")
WEB_CONFIG = os.path.join(SRC, "web-server", "k8s", "files", "application.yaml")
WEB_DEFAULTS = os.path.join(SRC, "web-server", "java", "resources", "application.yaml")
NAMESPACE = "local-models"


def k8s_dir(service):
    """Raw manifests of an image (src/<image-name>/k8s); the namespace is cluster-wide (src/k8s/k8s/namespace)."""
    if service == "namespace":
        return os.path.join(SRC, "k8s", "k8s", "namespace")
    return os.path.join(SRC, service, "k8s")


def helm_dir(service):
    return os.path.join(SRC, service, "helm")


def helm_template(*args):
    """Renders a chart; the image placeholders get the pom.xml values, as in target/<image-name>/helm."""
    rendered = subprocess.run(["helm", "template", *args], check=True, capture_output=True, text=True).stdout
    return filtered(rendered)


def load(service):
    docs = []
    folder = k8s_dir(service)
    for name in sorted(os.listdir(folder)):
        if name.endswith(".yaml") and name != "kustomization.yaml":
            docs.extend(d for d in yaml.safe_load_all(read_filtered(os.path.join(folder, name))) if d)
    return {(d["kind"], d["metadata"]["name"]): d for d in docs}


def container(deployment):
    return deployment["spec"]["template"]["spec"]["containers"][0]


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def hba_rules():
    """Returns the pg_hba.conf rules as (type, databases, users, method) tuples."""
    rules = []
    with open(os.path.join(VECTOR_DB_CONFIG, "pg_hba.conf"), encoding="utf-8") as f:
        for line in f:
            fields = line.split("#", 1)[0].split()
            if not fields:
                continue
            method = fields[3] if fields[0] == "local" else fields[4]
            rules.append((fields[0], set(fields[1].split(",")), set(fields[2].split(",")), method))
    return rules


class K8sManifestsTest(unittest.TestCase):

    def setUp(self):
        self.mcp = load("mcp-server")
        self.llm = load("llm-server")
        self.vector_db = load("vector-db-server")
        self.embedding = load("embedding-server")
        self.auth = load("auth-server")

    def test_everything_in_one_namespace(self):
        self.assertEqual({("Namespace", NAMESPACE)}, set(load("namespace")))
        for docs in (self.mcp, self.llm, self.vector_db, self.embedding, self.auth):
            for doc in docs.values():
                self.assertEqual(NAMESPACE, doc["metadata"]["namespace"])

    def test_service_kustomizations_never_include_the_namespace(self):
        # "kubectl delete -k <service>" deletes every object of the kustomization; if the
        # Namespace were one of them, the database volume and the Secrets would be deleted too.
        for service in ("mcp-server", "llm-server", "vector-db-server", "embedding-server", "auth-server"):
            self.assertNotIn("Namespace", {kind for kind, _ in load(service)}, service)
            with open(os.path.join(k8s_dir(service), "kustomization.yaml"), encoding="utf-8") as f:
                kustomization = yaml.safe_load(f)
            for resource in kustomization["resources"]:
                with open(os.path.join(k8s_dir(service), resource), encoding="utf-8") as f:
                    kinds = {d["kind"] for d in yaml.safe_load_all(f) if d}
                self.assertNotIn("Namespace", kinds, "{}: {}".format(service, resource))

    def test_mcp_server_is_internal_and_mounts_code_folder_and_config(self):
        service = self.mcp[("Service", "mcp-server")]
        self.assertEqual("ClusterIP", service["spec"]["type"])
        self.assertEqual(5000, service["spec"]["ports"][0]["port"])

        deployment = self.mcp[("Deployment", "mcp-server")]
        volumes = {v["name"]: v for v in deployment["spec"]["template"]["spec"]["volumes"]}
        self.assertEqual("/run/desktop/mnt/host/c/work/local-models/src", volumes["code-folder"]["hostPath"]["path"])
        self.assertEqual("mcp-server-config", volumes["config"]["configMap"]["name"])
        mounts = {m["name"]: m["mountPath"] for m in container(deployment)["volumeMounts"]}
        with open(MCP_CONFIG, encoding="utf-8") as f:
            config = yaml.safe_load(f)
        self.assertEqual(config["code-folder"], mounts["code-folder"])
        self.assertEqual(config["server"]["port"], container(deployment)["ports"][0]["containerPort"])
        env = {e["name"]: e for e in container(deployment)["env"]}
        self.assertEqual(mounts["config"] + "/config.yaml", env["MCP_CONFIG"]["value"])
        self.assertEqual({"name": "vector-db-mcp", "key": "password"}, env["KNOWLEDGE_DB_PASSWORD"]["valueFrom"]["secretKeyRef"])

    def test_mcp_server_config_points_to_the_cluster_services(self):
        with open(MCP_CONFIG, encoding="utf-8") as f:
            config = yaml.safe_load(f)
        self.assertEqual("vector-db-server.{}.svc.cluster.local".format(NAMESPACE), config["database"]["host"])
        self.assertEqual(("knowledge", "mcp"), (config["database"]["name"], config["database"]["user"]))
        self.assertNotIn("password", config["database"])
        self.assertEqual("http://embedding-server.{}.svc.cluster.local:8080".format(NAMESPACE), config["embedding"]["url"])
        self.assertEqual("http://localhost:8180/realms/local-models", config["oidc"]["issuer"])
        self.assertTrue(config["oidc"]["jwks-url"].startswith("http://auth-server.{}.svc.cluster.local:8180/realms/local-models/".format(NAMESPACE)))
        self.assertEqual(20, config["upload"]["max-size-mb"])
        self.assertEqual(30, config["housekeeping"]["audit-retention-days"])
        self.assertEqual("por+eng", config["ocr"]["languages"])

    def test_mcp_server_config_copies_are_identical(self):
        original = read_bytes(MCP_CONFIG)
        for copy in (os.path.join(k8s_dir("mcp-server"), "files", "config.yaml"), os.path.join(helm_dir("mcp-server"), "files", "config.yaml")):
            self.assertEqual(original, read_bytes(copy), copy + " differs from src/mcp-server/config/config.yaml")

    def test_llm_server_is_internal_and_uses_gpu(self):
        service = self.llm[("Service", "llm-server")]
        self.assertEqual("ClusterIP", service["spec"]["type"])
        self.assertEqual(8000, service["spec"]["ports"][0]["port"])

        deployment = self.llm[("Deployment", "llm-server")]
        vllm = container(deployment)
        self.assertEqual("Qwen/Qwen3-14B-AWQ", vllm["args"][0])
        self.assertIn("--port=8000", vllm["args"])
        # Docker Desktop (WSL 2): the WSL GPU device and driver libraries from the node, not nvidia.com/gpu (issue #9, D27).
        self.assertNotIn("resources", vllm, "no nvidia.com/gpu: the device plugin finds no GPU on Docker Desktop")
        self.assertEqual({"privileged": True}, vllm["securityContext"], "/dev/dxg is only allowed for a privileged container")
        mounts = {m["name"]: m for m in vllm["volumeMounts"]}
        self.assertEqual("/dev/dxg", mounts["wsl-gpu"]["mountPath"])
        self.assertEqual(("/usr/lib/wsl", True), (mounts["wsl-lib"]["mountPath"], mounts["wsl-lib"]["readOnly"]))
        volumes = {v["name"]: v["hostPath"] for v in deployment["spec"]["template"]["spec"]["volumes"] if "hostPath" in v}
        self.assertEqual({"path": "/dev/dxg", "type": "CharDevice"}, volumes["wsl-gpu"])
        self.assertEqual({"path": "/usr/lib/wsl", "type": "Directory"}, volumes["wsl-lib"])
        env = {e["name"]: e["value"] for e in vllm["env"]}
        self.assertTrue(env["LD_LIBRARY_PATH"].startswith("/usr/lib/wsl/lib:"))
        self.assertEqual("Recreate", deployment["spec"]["strategy"]["type"], "one GPU: the old pod must stop first")

    def test_model_servers_run_offline_from_the_preloaded_cache(self):
        for docs, name in ((self.llm, "llm-server"), (self.embedding, "embedding-server")):
            deployment = docs[("Deployment", name)]
            server = container(deployment)
            env = {e["name"]: e for e in server["env"]}
            self.assertEqual("1", env["HF_HUB_OFFLINE"]["value"], name)
            self.assertNotIn("HF_TOKEN", env, name)
            image = server["image"]
            self.assertNotIn("latest", image, name)
            self.assertEqual("IfNotPresent", server["imagePullPolicy"], name)
            # The cache must already exist (preloaded) and is never written.
            volume = deployment["spec"]["template"]["spec"]["volumes"][0]
            self.assertEqual("Directory", volume["hostPath"]["type"], name)
            self.assertTrue(volume["hostPath"]["path"].startswith("/run/desktop/mnt/host/c/Users/"), name)
            mount = next(m for m in server["volumeMounts"] if m["name"] == volume["name"])
            self.assertTrue(mount["readOnly"], name)

    def test_embedding_server_is_internal_and_serves_bge_m3(self):
        service = self.embedding[("Service", "embedding-server")]
        self.assertEqual("ClusterIP", service["spec"]["type"])
        self.assertEqual(8080, service["spec"]["ports"][0]["port"])

        tei = container(self.embedding[("Deployment", "embedding-server")])
        self.assertTrue(tei["image"].startswith("ghcr.io/huggingface/text-embeddings-inference:cpu-"))
        self.assertIn("--model-id=BAAI/bge-m3", tei["args"])
        self.assertIn("--port=8080", tei["args"])
        self.assertNotIn("nvidia.com/gpu", tei["resources"].get("limits", {}))
        self.assertIn("memory", tei["resources"]["limits"])
        env = {e["name"]: e.get("value") for e in tei["env"]}
        mount = tei["volumeMounts"][0]["mountPath"]
        self.assertEqual(mount, env["HUGGINGFACE_HUB_CACHE"])

    def test_preload_scripts_use_the_deployed_images_and_models(self):
        vllm = container(self.llm[("Deployment", "llm-server")])
        tei = container(self.embedding[("Deployment", "embedding-server")])
        expected = {"llm-server": (vllm["image"], vllm["args"][0]), "embedding-server": (tei["image"], "BAAI/bge-m3")}
        for server, values in expected.items():
            for extension in ("ps1", "sh"):
                script = read_filtered(os.path.join(SRC, server, "bin-external", "preload-{}.{}".format(server, extension)))
                for value in values:
                    self.assertIn('"{}"'.format(value), script, "preload-{}.{}".format(server, extension))

    def test_llm_server_points_to_mcp_service(self):
        vllm = container(self.llm[("Deployment", "llm-server")])
        env = {e["name"]: e.get("value") for e in vllm["env"]}
        mcp_service = self.mcp[("Service", "mcp-server")]
        expected = "http://{}.{}.svc.cluster.local:{}".format(
            mcp_service["metadata"]["name"], NAMESPACE, mcp_service["spec"]["ports"][0]["port"])
        self.assertEqual(expected, env["MCP_SERVER_URL"])



class VectorDbManifestsTest(unittest.TestCase):

    def setUp(self):
        self.docs = load("vector-db-server")
        self.statefulset = self.docs[("StatefulSet", "vector-db-server")]
        self.postgres = container(self.statefulset)

    def test_service_is_internal(self):
        service = self.docs[("Service", "vector-db-server")]
        self.assertEqual("ClusterIP", service["spec"]["type"])
        self.assertEqual(5432, service["spec"]["ports"][0]["port"])
        self.assertEqual("vector-db-server", self.statefulset["spec"]["serviceName"])

    def test_data_is_on_a_persistent_volume(self):
        claims = self.statefulset["spec"]["volumeClaimTemplates"]
        self.assertEqual(["data"], [c["metadata"]["name"] for c in claims])
        self.assertEqual(["ReadWriteOnce"], claims[0]["spec"]["accessModes"])
        mounts = {m["name"]: m["mountPath"] for m in self.postgres["volumeMounts"]}
        self.assertEqual("/var/lib/postgresql", mounts["data"])

    def test_image_is_pinned_pgvector(self):
        image = self.postgres["image"]
        self.assertTrue(image.startswith("pgvector/pgvector:"), image)
        self.assertNotIn("latest", image)

    def test_passwords_come_only_from_secrets(self):
        with open(os.path.join(VECTOR_DB_CONFIG, "initdb", "10-databases.sh"), encoding="utf-8") as f:
            required = set(re.search(r"for name in ([A-Z_ ]+); do", f.read()).group(1).split())
        env = {e["name"]: e for e in self.postgres["env"]}
        self.assertEqual(required | {"POSTGRES_PASSWORD"}, set(env))
        for name, item in env.items():
            self.assertNotIn("value", item, name)
            self.assertEqual("password", item["valueFrom"]["secretKeyRef"]["key"])
            self.assertTrue(item["valueFrom"]["secretKeyRef"]["name"].startswith("vector-db-"))

    def test_runs_as_non_root_with_hba_file(self):
        pod = self.statefulset["spec"]["template"]["spec"]
        self.assertTrue(pod["securityContext"]["runAsNonRoot"])
        self.assertFalse(pod["automountServiceAccountToken"])
        self.assertFalse(self.postgres["securityContext"]["allowPrivilegeEscalation"])
        self.assertIn("hba_file=/etc/postgresql/hba/pg_hba.conf", self.postgres["args"])
        mounts = {m["name"]: m["mountPath"] for m in self.postgres["volumeMounts"]}
        self.assertEqual("/etc/postgresql/hba", mounts["hba"])
        self.assertEqual("/docker-entrypoint-initdb.d", mounts["initdb"])

    def test_config_copies_are_identical_to_config_folder(self):
        for name, source in VECTOR_DB_FILES.items():
            original = read_bytes(os.path.join(VECTOR_DB_CONFIG, source))
            for copy in (os.path.join(k8s_dir("vector-db-server"), "files", name), os.path.join(helm_dir("vector-db-server"), "files", name)):
                self.assertEqual(original, read_bytes(copy), "{} differs from src/vector-db-server/config/{}".format(copy, source))
            self.assertNotIn(b"\r\n", original, name + " must use LF line endings")

    def test_kustomization_generates_the_mounted_config_maps(self):
        with open(os.path.join(k8s_dir("vector-db-server"), "kustomization.yaml"), encoding="utf-8") as f:
            kustomization = yaml.safe_load(f)
        generated = {g["name"]: [os.path.basename(p) for p in g["files"]] for g in kustomization["configMapGenerator"]}
        self.assertEqual({"vector-db-server-initdb": ["10-databases.sh"], "vector-db-server-hba": ["pg_hba.conf"]}, generated)
        self.assertTrue(kustomization["generatorOptions"]["disableNameSuffixHash"])
        volumes = {v["name"]: v["configMap"]["name"] for v in self.statefulset["spec"]["template"]["spec"]["volumes"]}
        self.assertEqual({"initdb": "vector-db-server-initdb", "hba": "vector-db-server-hba"}, volumes)

    def test_pg_hba_gives_each_owner_only_its_own_database(self):
        rules = hba_rules()
        self.assertTrue(all(method != "trust" for _, _, _, method in rules))
        self.assertTrue(all(method == "scram-sha-256" for kind, _, _, method in rules if kind == "host"))
        hosts = {next(iter(users)): databases for kind, databases, users, _ in rules if kind.startswith("host")}
        self.assertEqual({"knowledge"}, hosts["mcp"])
        self.assertEqual({"webapp"}, hosts["webapp"])
        self.assertEqual({"keycloak"}, hosts["keycloak"])
        self.assertEqual({"knowledge", "webapp", "keycloak"}, hosts["backup"])
        self.assertEqual({"knowledge", "webapp", "keycloak", "postgres"}, hosts["restore"])
        self.assertNotIn("postgres", hosts, "the superuser must not have network access")
        self.assertTrue(all(len(users) == 1 and "all" not in users for kind, _, users, _ in rules if kind.startswith("host")))


@unittest.skipIf(shutil.which("helm") is None, "helm is not installed")
class VectorDbHelmChartTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        rendered = helm_template("vector-db-server", helm_dir("vector-db-server"), "-n", NAMESPACE)
        cls.helm = {(d["kind"], d["metadata"]["name"]): d for d in yaml.safe_load_all(rendered) if d}
        cls.raw = load("vector-db-server")

    def test_same_objects_as_raw_manifests(self):
        raw = set(self.raw)
        self.assertEqual(raw | {("ConfigMap", "vector-db-server-initdb"), ("ConfigMap", "vector-db-server-hba")}, set(self.helm))

    def test_same_container_settings_as_raw_manifests(self):
        helm = container(self.helm[("StatefulSet", "vector-db-server")])
        raw = container(self.raw[("StatefulSet", "vector-db-server")])
        for key in ("image", "args", "env", "volumeMounts", "securityContext", "resources", "ports"):
            self.assertEqual(raw[key], helm[key], key)
        self.assertEqual("ClusterIP", self.helm[("Service", "vector-db-server")]["spec"]["type"])

    def test_config_maps_contain_the_config_files(self):
        for map_name, name in (("vector-db-server-initdb", "10-databases.sh"), ("vector-db-server-hba", "pg_hba.conf")):
            content = self.helm[("ConfigMap", map_name)]["data"][name]
            original = read_bytes(os.path.join(VECTOR_DB_CONFIG, VECTOR_DB_FILES[name])).decode("utf-8")
            self.assertEqual(original.rstrip("\n"), content)



class AuthServerTest(unittest.TestCase):

    def setUp(self):
        self.docs = load("auth-server")
        self.keycloak = container(self.docs[("Deployment", "auth-server")])
        self.env = {e["name"]: e for e in self.keycloak["env"]}
        with open(os.path.join(SRC, "auth-server", "config", "realm-local-models.json"), encoding="utf-8") as f:
            self.realm_text = f.read()
        self.realm = json.loads(self.realm_text)

    def test_service_publishes_only_the_http_port_on_localhost(self):
        service = self.docs[("Service", "auth-server")]
        self.assertEqual("LoadBalancer", service["spec"]["type"])
        self.assertEqual([("http", 8180)], [(p["name"], p["port"]) for p in service["spec"]["ports"]])
        self.assertEqual("http://localhost:8180", self.env["KC_HOSTNAME"]["value"])

    def test_uses_the_keycloak_database_with_its_own_secret(self):
        self.assertTrue(self.env["KC_DB_URL"]["value"].endswith("vector-db-server.local-models.svc.cluster.local:5432/keycloak"))
        self.assertEqual("keycloak", self.env["KC_DB_USERNAME"]["value"])
        self.assertEqual("vector-db-keycloak", self.env["KC_DB_PASSWORD"]["valueFrom"]["secretKeyRef"]["name"])

    def test_every_realm_placeholder_is_set_and_secrets_come_from_secrets(self):
        placeholders = set(re.findall(r"\$\{([A-Z_]+)\}", self.realm_text))
        self.assertEqual({"WEB_SERVER_URL", "WEB_SERVER_CLIENT_SECRET", "AUTH_FIRST_ADMIN_USERNAME", "AUTH_FIRST_ADMIN_PASSWORD"}, placeholders)
        self.assertTrue(placeholders <= set(self.env))
        for name in ("WEB_SERVER_CLIENT_SECRET", "AUTH_FIRST_ADMIN_USERNAME", "AUTH_FIRST_ADMIN_PASSWORD", "KC_DB_PASSWORD"):
            self.assertNotIn("value", self.env[name], name)
            self.assertIn("secretKeyRef", self.env[name]["valueFrom"], name)

    def test_no_bootstrap_master_administrator(self):
        # The master realm has no administrator: the admin console of the master realm is unusable.
        self.assertFalse([name for name in self.env if name.startswith("KC_BOOTSTRAP_ADMIN")])

    def test_realm_roles_client_and_first_administrator(self):
        roles = {role["name"]: role for role in self.realm["roles"]["realm"]}
        self.assertEqual(["user"], roles["administrator"]["composites"]["realm"])
        self.assertIn("manage-users", roles["administrator"]["composites"]["client"]["realm-management"])
        self.assertEqual(["user"], roles[self.realm["defaultRole"]["name"]]["composites"]["realm"])
        client = next(c for c in self.realm["clients"] if c["clientId"] == "web-server")
        self.assertFalse(client["publicClient"])
        self.assertFalse(client["directAccessGrantsEnabled"])
        self.assertEqual("S256", client["attributes"]["pkce.code.challenge.method"])
        admin = self.realm["users"][0]
        self.assertEqual(["administrator"], admin["realmRoles"])
        self.assertTrue(admin["credentials"][0]["temporary"])
        self.assertIn("UPDATE_PASSWORD", admin["requiredActions"])

    def test_realm_security_settings(self):
        self.assertEqual("brainplay", self.realm["loginTheme"])
        self.assertTrue(self.realm["bruteForceProtected"])
        self.assertFalse(self.realm["registrationAllowed"])
        self.assertFalse(self.realm["resetPasswordAllowed"])
        self.assertEqual(30 * 24 * 3600, self.realm["eventsExpiration"])
        self.assertIn("length(12)", self.realm["passwordPolicy"])

    def test_login_theme_loads_no_external_resources(self):
        theme = os.path.join(SRC, "auth-server", "config", "themes", "brainplay", "login")
        with open(os.path.join(theme, "resources", "css", "brainplay.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertNotRegex(css, r"https?://")
        self.assertNotIn("@import", css)


class WebServerTest(unittest.TestCase):

    def setUp(self):
        self.web = load("web-server")
        self.deployment = self.web[("Deployment", "web-server")]
        self.pod = self.deployment["spec"]["template"]["spec"]
        self.config = yaml.safe_load(read_filtered(WEB_CONFIG))

    def test_published_on_localhost_8080_as_registered_in_the_realm(self):
        service = self.web[("Service", "web-server")]
        self.assertEqual("LoadBalancer", service["spec"]["type"])
        self.assertEqual([8080], [p["port"] for p in service["spec"]["ports"]])
        with open(os.path.join(SRC, "auth-server", "config", "realm-local-models.json"), encoding="utf-8") as f:
            realm = json.load(f)
        client = next(c for c in realm["clients"] if c["clientId"] == "web-server")
        self.assertEqual(["${WEB_SERVER_URL}/*"], client["redirectUris"])
        auth_env = {e["name"]: e.get("value") for e in container(load("auth-server")[("Deployment", "auth-server")])["env"]}
        self.assertEqual("http://localhost:8080", auth_env["WEB_SERVER_URL"])

    def test_secrets_come_only_from_secrets(self):
        env = {e["name"]: e for e in container(self.deployment)["env"]}
        self.assertEqual("vector-db-webapp", env["WEBAPP_DB_PASSWORD"]["valueFrom"]["secretKeyRef"]["name"])
        self.assertEqual("auth-server-web-client", env["WEB_SERVER_CLIENT_SECRET"]["valueFrom"]["secretKeyRef"]["name"])
        self.assertTrue(all("value" not in e for e in env.values()))
        text = read_bytes(WEB_CONFIG).decode("utf-8") + read_bytes(WEB_DEFAULTS).decode("utf-8")
        self.assertNotRegex(text, r"(?im)^\s*(password|client-secret|secret):[ \t]*(?!\$\{)\S")

    def test_role_allows_only_jobs_logs_and_restarting_two_deployments(self):
        rules = self.web[("Role", "web-server")]["rules"]
        resources = {(r["apiGroups"][0], res): set(r["verbs"]) for r in rules for res in r["resources"]}
        self.assertEqual({("batch", "jobs"), ("batch", "jobs/status"), ("", "pods"), ("", "pods/log"), ("apps", "deployments")}, set(resources))
        self.assertNotIn("update", resources[("apps", "deployments")])
        deployments = next(r for r in rules if "deployments" in r["resources"])
        self.assertEqual(["auth-server", "mcp-server"], deployments["resourceNames"])
        self.assertEqual("auth-server,mcp-server", self.config["local-models"]["backup"]["restart-deployments"])
        binding = self.web[("RoleBinding", "web-server")]
        self.assertEqual([{"kind": "ServiceAccount", "name": "web-server", "namespace": NAMESPACE}], binding["subjects"])

    def test_backup_folder_is_the_one_the_jobs_write(self):
        volume = next(v for v in self.pod["volumes"] if v["name"] == "backups")
        mount = next(m for m in container(self.deployment)["volumeMounts"] if m["name"] == "backups")
        backup = self.config["local-models"]["backup"]
        self.assertEqual(backup["host-folder"], volume["hostPath"]["path"])
        self.assertEqual(backup["folder"], mount["mountPath"])
        self.assertTrue(mount["readOnly"], "the web-server only reads the backups")
        # The jobs use the read-only backup user and the restore user (Java Job template).
        source = read_bytes(os.path.join(SRC, "web-server", "java", "main", "org", "jalopesx", "web", "backup", "KubernetesJobsClient.java")).decode("utf-8")
        self.assertIn('"vector-db-restore" : "vector-db-backup"', source)
        self.assertIn(load("vector-db-server")[("StatefulSet", "vector-db-server")]["spec"]["template"]["spec"]["containers"][0]["image"],
                      backup["database-image"])

    def test_points_to_the_cluster_services(self):
        settings = self.config["local-models"]
        self.assertEqual("http://localhost:8180/realms/local-models", settings["oidc"]["browser-url"])
        self.assertEqual("http://auth-server.local-models.svc.cluster.local:8180/realms/local-models", settings["oidc"]["internal-url"])
        self.assertEqual("http://llm-server.local-models.svc.cluster.local:8000/v1", settings["llm"]["url"])
        self.assertEqual("http://mcp-server.local-models.svc.cluster.local:5000", settings["mcp"]["url"])
        self.assertEqual("jdbc:postgresql://vector-db-server.local-models.svc.cluster.local:5432/webapp", self.config["spring"]["datasource"]["url"])

    def test_config_copies_are_identical(self):
        self.assertEqual(read_bytes(WEB_CONFIG), read_bytes(os.path.join(helm_dir("web-server"), "files", "application.yaml")))

    def test_hardened_container(self):
        security = container(self.deployment)["securityContext"]
        self.assertFalse(security["allowPrivilegeEscalation"])
        self.assertTrue(security["readOnlyRootFilesystem"])
        self.assertTrue(self.pod["securityContext"]["runAsNonRoot"])


@unittest.skipIf(shutil.which("helm") is None, "helm is not installed")
class ServiceHelmChartsTest(unittest.TestCase):
    """The Helm charts of the model servers and the auth-server render the same objects as the raw manifests."""

    def render(self, chart):
        rendered = helm_template(chart, helm_dir(chart), "-n", NAMESPACE)
        return {(d["kind"], d["metadata"]["name"]): d for d in yaml.safe_load_all(rendered) if d}

    def test_same_containers_and_services_as_raw_manifests(self):
        for chart in ("llm-server", "embedding-server", "auth-server", "mcp-server", "web-server"):
            helm = self.render(chart)
            raw = load(chart)
            generated = {("ConfigMap", chart + "-config")} if chart in ("mcp-server", "web-server") else set()  # kustomize configMapGenerator
            self.assertEqual(set(raw) | generated, set(helm), chart)
            helm_container = container(helm[("Deployment", chart)])
            raw_container = container(raw[("Deployment", chart)])
            for key in ("image", "args", "env", "volumeMounts", "resources", "ports", "startupProbe", "readinessProbe", "securityContext"):
                self.assertEqual(raw_container.get(key), helm_container.get(key), "{}: {}".format(chart, key))
            self.assertEqual(raw[("Service", chart)]["spec"]["type"], helm[("Service", chart)]["spec"]["type"], chart)
            self.assertEqual(raw[("Service", chart)]["spec"]["ports"], helm[("Service", chart)]["spec"]["ports"], chart)
            raw_volumes = raw[("Deployment", chart)]["spec"]["template"]["spec"].get("volumes")
            helm_volumes = helm[("Deployment", chart)]["spec"]["template"]["spec"].get("volumes")
            self.assertEqual(raw_volumes, helm_volumes, chart)

    def test_llm_server_on_a_cluster_with_the_device_plugin(self):
        rendered = helm_template("llm-server", helm_dir("llm-server"), "-n", NAMESPACE, "--set", "gpu.mode=devicePlugin")
        deployment = next(d for d in yaml.safe_load_all(rendered) if d and d["kind"] == "Deployment")
        vllm = container(deployment)
        self.assertEqual({"nvidia.com/gpu": 1}, vllm["resources"]["limits"])
        self.assertNotIn("securityContext", vllm, "not privileged with the device plugin")
        self.assertNotIn("LD_LIBRARY_PATH", [e["name"] for e in vllm["env"]])
        self.assertEqual({"hf-cache", "dshm"}, {v["name"] for v in deployment["spec"]["template"]["spec"]["volumes"]})
        wrong = subprocess.run(["helm", "template", "llm-server", helm_dir("llm-server"), "--set", "gpu.mode=other"], capture_output=True, text=True)
        self.assertNotEqual(0, wrong.returncode)
        self.assertIn("gpu.mode must be wsl or devicePlugin", wrong.stderr)

    def test_web_server_rbac_and_config_map(self):
        helm = self.render("web-server")
        raw = load("web-server")
        self.assertEqual(raw[("Role", "web-server")]["rules"], helm[("Role", "web-server")]["rules"])
        self.assertEqual(raw[("RoleBinding", "web-server")]["roleRef"], helm[("RoleBinding", "web-server")]["roleRef"])
        self.assertEqual("web-server", helm[("Deployment", "web-server")]["spec"]["template"]["spec"]["serviceAccountName"])
        content = helm[("ConfigMap", "web-server-config")]["data"]["application.yaml"]
        self.assertEqual(read_filtered(WEB_CONFIG).replace("\r\n", "\n").rstrip("\n"), content.replace("\r\n", "\n"))

    def test_mcp_server_config_map_contains_the_config_file(self):
        content = self.render("mcp-server")[("ConfigMap", "mcp-server-config")]["data"]["config.yaml"]
        self.assertEqual(read_bytes(MCP_CONFIG).decode("utf-8").replace("\r\n", "\n").rstrip("\n"), content.replace("\r\n", "\n"))


if __name__ == "__main__":
    unittest.main()
