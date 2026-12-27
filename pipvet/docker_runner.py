"""Orchestrates the disposable Docker sandbox the vetting pipeline runs
inside. Two modes: a fully ephemeral `docker run --rm` for vetting one
package, and a long-lived named container (start/exec/stop) for vetting
several packages without paying the container-startup cost each time.
"""

import subprocess
import sys

from pipvet.common import DATA_DIR, IMAGE, INNER_SCRIPT, SANDBOX_NAME


def _run(docker_cmd: list, args: list, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run([*docker_cmd, *args], **kwargs)


def _data_mount_args() -> list:
    # Created on the host first, as the invoking user -- not left for
    # Docker to auto-create as root on first bind-mount, which would leave
    # the host directory owned by root afterward.
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return ["-v", f"{DATA_DIR}:/pipsafety-data"]


def is_sandbox_running(docker_cmd: list, name: str = SANDBOX_NAME) -> bool:
    result = _run(
        docker_cmd,
        ["ps", "--filter", f"name=^{name}$", "--format", "{{.Names}}"],
        capture_output=True,
        text=True,
    )
    return result.returncode == 0 and name in result.stdout.split()


def start_sandbox(docker_cmd: list, name: str = SANDBOX_NAME) -> None:
    if is_sandbox_running(docker_cmd, name):
        print(f"Sandbox '{name}' is already running.")
        return
    _run(docker_cmd, ["rm", "-f", name], capture_output=True)  # clear any stale, stopped container
    result = _run(
        docker_cmd,
        [
            "run", "-d", "--name", name,
            *_data_mount_args(),
            "-v", f"{INNER_SCRIPT}:/pipvet_inner.py:ro",
            IMAGE, "sleep", "infinity",
        ],
    )
    if result.returncode != 0:
        sys.exit(f"Failed to start sandbox '{name}'.")
    print(f"Sandbox '{name}' started; lockfiles will land in {DATA_DIR}.")


def stop_sandbox(docker_cmd: list, name: str = SANDBOX_NAME) -> None:
    if not is_sandbox_running(docker_cmd, name):
        print(f"Sandbox '{name}' is not running -- nothing to tear down.")
        return
    result = _run(docker_cmd, ["rm", "-f", name])
    if result.returncode != 0:
        sys.exit(f"Failed to remove sandbox '{name}'.")
    print(f"Sandbox '{name}' removed.")


def run_in_persistent_sandbox(
    docker_cmd: list, inner_args: list, name: str = SANDBOX_NAME
) -> int:
    if not is_sandbox_running(docker_cmd, name):
        sys.exit(f"Sandbox '{name}' is not running. Run 'pipvet setup' first.")
    result = _run(docker_cmd, ["exec", name, "python3", "/pipvet_inner.py", *inner_args])
    return result.returncode


def run_in_ephemeral_sandbox(docker_cmd: list, inner_args: list) -> int:
    result = _run(
        docker_cmd,
        [
            "run", "--rm",
            *_data_mount_args(),
            "-v", f"{INNER_SCRIPT}:/pipvet_inner.py:ro",
            IMAGE, "python3", "/pipvet_inner.py", *inner_args,
        ],
    )
    return result.returncode
