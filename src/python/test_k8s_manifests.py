"""Consistency checks for the raw Kubernetes manifests in src/infra/k8s.

Run with: python -m unittest discover -s src/python  (needs PyYAML)
"""

import os
import re
import shutil
import subprocess
import unittest

import yaml

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
K8S_DIR = os.path.join(REPO, "src", "infra", "k8s")
HELM_DIR = os.path.join(REPO, "src", "infra", "helm")
VECTOR_DB_CONFIG = os.path.join(REPO, "config", "vector-db-server")
VECTOR_DB_FILES = {"10-databases.sh": os.path.join("initdb", "10-databases.sh"), "pg_hba.conf": "pg_hba.conf"}
NAMESPACE = "local-models"


def load(service):
    docs = []
    folder = os.path.join(K8S_DIR, service)
    for name in sorted(os.listdir(folder)):
        if name.endswith(".yaml") and name != "kustomization.yaml":
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                docs.extend(d for d in yaml.safe_load_all(f) if d)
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

    def test_everything_in_one_namespace(self):
        self.assertEqual({("Namespace", NAMESPACE)}, set(load("namespace")))
        for docs in (self.mcp, self.llm, self.vector_db):
            for doc in docs.values():
                self.assertEqual(NAMESPACE, doc["metadata"]["namespace"])

    def test_service_kustomizations_never_include_the_namespace(self):
        # "kubectl delete -k <service>" deletes every object of the kustomization; if the
        # Namespace were one of them, the database volume and the Secrets would be deleted too.
        for service in ("mcp-server", "llm-server", "vector-db-server"):
            self.assertNotIn("Namespace", {kind for kind, _ in load(service)}, service)
            with open(os.path.join(K8S_DIR, service, "kustomization.yaml"), encoding="utf-8") as f:
                kustomization = yaml.safe_load(f)
            for resource in kustomization["resources"]:
                with open(os.path.join(K8S_DIR, service, resource), encoding="utf-8") as f:
                    kinds = {d["kind"] for d in yaml.safe_load_all(f) if d}
                self.assertNotIn("Namespace", kinds, "{}: {}".format(service, resource))

    def test_mcp_server_is_internal_and_mounts_code_folder(self):
        service = self.mcp[("Service", "mcp-server")]
        self.assertEqual("ClusterIP", service["spec"]["type"])
        self.assertEqual(5000, service["spec"]["ports"][0]["port"])

        deployment = self.mcp[("Deployment", "mcp-server")]
        volume = deployment["spec"]["template"]["spec"]["volumes"][0]
        self.assertEqual("/run/desktop/mnt/host/c/work/local-models/src", volume["hostPath"]["path"])
        env = {e["name"]: e.get("value") for e in container(deployment)["env"]}
        self.assertEqual(container(deployment)["volumeMounts"][0]["mountPath"], env["CODE_FOLDER"])
        self.assertEqual("0.0.0.0", env["MCP_HOST"])

    def test_llm_server_is_external_and_uses_gpu(self):
        service = self.llm[("Service", "llm-server")]
        self.assertEqual("LoadBalancer", service["spec"]["type"])
        self.assertEqual(8987, service["spec"]["ports"][0]["port"])

        vllm = container(self.llm[("Deployment", "llm-server")])
        self.assertEqual(1, vllm["resources"]["limits"]["nvidia.com/gpu"])
        self.assertEqual("Qwen/Qwen3-14B-AWQ", vllm["args"][0])
        self.assertIn("--port=8000", vllm["args"])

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
            for copy in (os.path.join(K8S_DIR, "vector-db-server", "files", name), os.path.join(HELM_DIR, "vector-db-server", "files", name)):
                self.assertEqual(original, read_bytes(copy), "{} differs from config/vector-db-server/{}".format(copy, source))
            self.assertNotIn(b"\r\n", original, name + " must use LF line endings")

    def test_kustomization_generates_the_mounted_config_maps(self):
        with open(os.path.join(K8S_DIR, "vector-db-server", "kustomization.yaml"), encoding="utf-8") as f:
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
        rendered = subprocess.run(["helm", "template", "vector-db-server", os.path.join(HELM_DIR, "vector-db-server"), "-n", NAMESPACE],
                                  check=True, capture_output=True, text=True).stdout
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


if __name__ == "__main__":
    unittest.main()
