"""Consistency checks for the raw Kubernetes manifests in src/infra/k8s.

Run with: python -m unittest discover -s src/python  (needs PyYAML)
"""

import os
import unittest

import yaml

K8S_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "infra", "k8s")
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


class K8sManifestsTest(unittest.TestCase):

    def setUp(self):
        self.mcp = load("mcp-server")
        self.llm = load("llm-server")

    def test_everything_in_one_namespace(self):
        for docs in (self.mcp, self.llm):
            self.assertIn(("Namespace", NAMESPACE), docs)
            for (kind, _), doc in docs.items():
                if kind != "Namespace":
                    self.assertEqual(NAMESPACE, doc["metadata"]["namespace"])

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


if __name__ == "__main__":
    unittest.main()
