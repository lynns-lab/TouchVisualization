"""Create an iPhone on the latest available iOS runtime for CI."""

import json
import os
from pathlib import Path
import subprocess


def simctl(*arguments):
    command = ["xcrun", "simctl", *arguments]
    if arguments[0] == "create" and os.environ.get("XCODE_RUNNER_SIMULATOR_TEMPLATES"):
        command = ["/Applications/XcodeHomeRunner.app/Contents/Helpers/xcode-runner",
                   "pool", "create-simulator", *arguments[1:]]
    return subprocess.check_output(command, text=True)


runtimes = json.loads(simctl("list", "runtimes", "--json"))["runtimes"]
runtime = max(
    (runtime for runtime in runtimes
     if runtime["isAvailable"] and ".iOS-" in runtime["identifier"]),
    key=lambda runtime: tuple(map(int, runtime["version"].split("."))),
)
device_type = next(
    device for device in runtime["supportedDeviceTypes"]
    if device["productFamily"] == "iPhone"
)
udid = simctl("create", "TouchVisualization CI", device_type["identifier"], runtime["identifier"]).strip()
with Path(os.environ["GITHUB_ENV"]).open("a") as environment:
    environment.write(f"SIMULATOR_UDID={udid}\n")
print(f"Created {device_type['name']} on iOS {runtime['version']}: {udid}")
