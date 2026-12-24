"""Exercise both shutdown scripts with a shell function in place of kubectl."""

import os
from pathlib import Path
import shutil
import subprocess
import unittest

from project_images import REPO

SCRIPTS = Path(REPO) / "src" / "k8s" / "bin-external"
WORKLOADS = (
    "deployment/web-server",
    "deployment/mcp-server",
    "deployment/llm-server",
    "deployment/embedding-server",
    "deployment/auth-server",
    "statefulset/vector-db-server",
)


def expected_calls(namespace):
    calls = []
    for workload in WORKLOADS:
        name = workload.split("/")[1]
        calls.append(f"kubectl -n {namespace} scale {workload} --replicas=0")
        calls.append(f"kubectl -n {namespace} wait --for=delete pods -l app.kubernetes.io/name={name} --timeout=600s")
    return calls


class StopAllTest(unittest.TestCase):
    def check_shutdown(self, command, namespace, failure):
        env = dict(os.environ, FAIL_COMMAND=failure)
        result = subprocess.run(command, cwd=SCRIPTS, env=env, capture_output=True, text=True, timeout=30)
        calls = [line for line in result.stdout.splitlines() if line.startswith("kubectl ")]
        expected = expected_calls(namespace)
        if failure:
            self.assertNotEqual(result.returncode, 0)
            expected = expected[:next(i for i, call in enumerate(expected) if failure in call) + 1]
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, expected)

    def check_scripts(self, command, namespace_option):
        self.check_shutdown(command, "local-models", "")
        for failure in ("", "scale deployment/mcp-server", "app.kubernetes.io/name=mcp-server"):
            with self.subTest(failure=failure):
                self.check_shutdown([*command, namespace_option, "test-models"], "test-models", failure)

    def test_powershell(self):
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if not shell:
            self.skipTest("PowerShell is unavailable")
        mock = """
        function kubectl {
            Write-Host "kubectl $args"
            $global:LASTEXITCODE = 0
            if ($env:FAIL_COMMAND -and "$args".Contains($env:FAIL_COMMAND)) { $global:LASTEXITCODE = 1 }
        }
        & ./stop-all.ps1"""
        self.check_scripts([shell, "-NoProfile", "-NonInteractive", "-Command", mock], "-Namespace")

    def test_bash(self):
        git_bash = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Git" / "bin" / "bash.exe"
        shell = str(git_bash) if git_bash.is_file() else shutil.which("bash")
        if not shell:
            self.skipTest("Bash is unavailable")
        mock = """
        kubectl() {
            echo "kubectl $*"
            if [[ -n "$FAIL_COMMAND" && "$*" == *"$FAIL_COMMAND"* ]]; then return 1; fi
        }
        source ./stop-all.sh "$@"
        """
        self.check_scripts([shell, "-c", mock, "stop-all.sh"], "--namespace")
