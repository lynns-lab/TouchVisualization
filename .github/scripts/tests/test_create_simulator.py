import contextlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class CreateSimulatorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.environment = Path(self.temporary.name) / "environment"
        self.script = Path(__file__).resolve().parents[1] / "create-simulator.py"
        self.runtime = "com.apple.CoreSimulator.SimRuntime.iOS-27-3"
        self.device_type = "com.apple.CoreSimulator.SimDeviceType.iPhone-18-Pro"

        def runtime(version, platform="iOS", available=True):
            return {
                "version": version, "name": f"{platform} {version}", "isAvailable": available,
                "identifier": f"com.apple.CoreSimulator.SimRuntime.{platform}-{version.replace('.', '-')}",
                "supportedDeviceTypes": [
                    {"identifier": self.device_type, "name": "iPhone 18 Pro", "productFamily": "iPhone"},
                    {"identifier": "other", "name": "iPhone 17", "productFamily": "iPhone"},
                ],
            }

        self.inventory = json.dumps({"runtimes": [
            runtime("26.5"), runtime("27.3"), runtime("27.4", available=False), runtime("28.0", platform="tvOS"),
        ]})

    def test_creation_keeps_runtime_selection_and_uses_the_template_api_only_when_advertised(self):
        for templates in (None, "", "/templates"):
            environment = {"GITHUB_ENV": str(self.environment)}
            if templates is not None:
                environment["XCODE_RUNNER_SIMULATOR_TEMPLATES"] = templates
            with self.subTest(templates=templates), patch.dict(os.environ, environment, clear=True), \
                    patch("subprocess.check_output", side_effect=[self.inventory, "owned\n"]) as command, \
                    contextlib.redirect_stdout(io.StringIO()):
                runpy.run_path(self.script)
            prefix = (["/Applications/XcodeHomeRunner.app/Contents/Helpers/xcode-runner", "pool", "create-simulator"]
                      if templates else ["xcrun", "simctl", "create"])
            self.assertEqual(command.call_args.args[0], [*prefix, "TouchVisualization CI", self.device_type, self.runtime])
            self.assertEqual(self.environment.read_text().splitlines()[-1], "SIMULATOR_UDID=owned")

    def test_template_creation_failure_propagates_without_creating_cleanup_state(self):
        with patch.dict(os.environ, {"GITHUB_ENV": str(self.environment), "XCODE_RUNNER_SIMULATOR_TEMPLATES": "/templates"}), \
                patch("subprocess.check_output", side_effect=[self.inventory, subprocess.CalledProcessError(7, "create")]) as command:
            with self.assertRaises(subprocess.CalledProcessError):
                runpy.run_path(self.script)
        self.assertEqual(command.call_count, 2)
        self.assertFalse(self.environment.exists())

    def test_clone_diagnostic_reaches_stderr_without_changing_the_owned_identifier(self):
        program = """
import json
import runpy
import subprocess
import sys
original_output = subprocess.check_output
def output(command, **options):
    if command[:4] == ["xcrun", "simctl", "list", "runtimes"]:
        return sys.argv[2]
    assert command[:3] == ["/Applications/XcodeHomeRunner.app/Contents/Helpers/xcode-runner", "pool", "create-simulator"]
    return original_output([sys.executable, "-c", "import sys; print('owned'); print('Cloned a clean Simulator template.', file=sys.stderr)"], **options)
subprocess.check_output = output
runpy.run_path(sys.argv[1])
"""
        result = subprocess.run(
            [sys.executable, "-c", program, str(self.script), self.inventory],
            env=dict(os.environ, GITHUB_ENV=str(self.environment), XCODE_RUNNER_SIMULATOR_TEMPLATES="/templates"),
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("owned", result.stdout)
        self.assertNotIn("Cloned a clean Simulator template.", result.stdout)
        self.assertEqual(result.stderr, "Cloned a clean Simulator template.\n")
        self.assertEqual(self.environment.read_text(), "SIMULATOR_UDID=owned\n")


if __name__ == "__main__":
    unittest.main()
