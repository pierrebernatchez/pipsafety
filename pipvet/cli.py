"""pipvet -- sandbox-vet a pinned PyPI package and produce a hash-locked
pylock.toml, operationalizing whitepaper.md's checklist.

Two modes:
  pipvet vet <name>==<version>        one-shot: spin up an ephemeral
                                       sandbox, vet, tear it down
  pipvet setup / check / teardown     vet several packages against one
                                       long-lived sandbox without paying
                                       the container-startup cost each time

Either way, passing lockfiles accumulate in one central store --
$XDG_DATA_HOME/pipsafety, or ~/.local/share/pipsafety if that's unset --
named <name>-<version>.pylock.toml, so vetting a package once is reusable
across every project, not just the directory you happened to run this in.

Nothing installs the result for you -- that's left as your own, deliberate
final step: pip install -r <path printed at the end of a passing run>
"""

import argparse
import sys

from pipvet import common, docker_runner, host_checks
from pipvet.common import DEFAULT_COOLDOWN_DAYS


def _docker_cmd(rootless: bool) -> list:
    return ["docker"] if rootless else ["sudo", "docker"]


def _host_gate(pin: str, cooldown_days: int, skip_cooldown: bool) -> str:
    """Verifies the package/version to vet and returns the fully-resolved
    name==version pin -- `pin` may already be exact, or just a bare name,
    in which case it resolves to the latest version pip finds.
    """
    if "==" in pin:
        name, version = pin.split("==", 1)
    else:
        name, version = pin, None

    latest = host_checks.verify_package_exists(name)

    if version is None:
        version = latest
        print(f"No version given -- resolved '{name}' to the latest: {name}=={version}")
        print(
            "(the latest release is also the one most likely to still be "
            "inside the cooldown window below -- that's expected, not a bug; "
            "pin an older version explicitly, or pass --skip-cooldown, if you "
            "want to proceed anyway)"
        )

    resolved_pin = f"{name}=={version}"
    host_checks.check_cooldown(name, version, cooldown_days, skip_cooldown)
    return resolved_pin


def _inner_args(pin: str, allow_sdist: bool) -> list:
    args = [pin]
    if allow_sdist:
        args.append("--allow-sdist")
    return args


def _report_and_exit(resolved_pin: str, rc: int) -> None:
    if rc == 0:
        name, version = resolved_pin.split("==", 1)
        path = common.lockfile_path(name, version)
        print(f"\nReal path on your machine: {path}")
        print(f"Next, deliberately: pip install -r {path}")
        print(
            "(the pip you run that with also needs to be >= 26.1 -- a fresh "
            "venv's bundled pip usually isn't; `pip install --upgrade pip` "
            "first if you hit 'Invalid requirement: lock-version = ...')"
        )
    sys.exit(rc)


def cmd_vet(args: argparse.Namespace) -> None:
    resolved_pin = _host_gate(args.pin, args.cooldown_days, args.skip_cooldown)
    rc = docker_runner.run_in_ephemeral_sandbox(
        _docker_cmd(args.rootless), _inner_args(resolved_pin, args.allow_sdist)
    )
    _report_and_exit(resolved_pin, rc)


def cmd_setup(args: argparse.Namespace) -> None:
    docker_runner.start_sandbox(_docker_cmd(args.rootless))


def cmd_check(args: argparse.Namespace) -> None:
    resolved_pin = _host_gate(args.pin, args.cooldown_days, args.skip_cooldown)
    rc = docker_runner.run_in_persistent_sandbox(
        _docker_cmd(args.rootless), _inner_args(resolved_pin, args.allow_sdist)
    )
    _report_and_exit(resolved_pin, rc)


def cmd_teardown(args: argparse.Namespace) -> None:
    docker_runner.stop_sandbox(_docker_cmd(args.rootless))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pipvet",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    rootless_parent = argparse.ArgumentParser(add_help=False)
    rootless_parent.add_argument(
        "--rootless",
        action="store_true",
        help="use 'docker' directly instead of 'sudo docker' (rootless Docker or Podman)",
    )

    vet_parent = argparse.ArgumentParser(add_help=False, parents=[rootless_parent])
    vet_parent.add_argument(
        "pin",
        help="package to vet: an exact pin (requests==2.32.3), or a bare name "
        "(requests) to auto-resolve the latest version -- which the cooldown "
        "check below will often then refuse, as intended",
    )
    vet_parent.add_argument(
        "--allow-sdist",
        action="store_true",
        help="allow building from source if no wheel exists (default: refuse)",
    )
    vet_parent.add_argument(
        "--cooldown-days",
        type=int,
        default=DEFAULT_COOLDOWN_DAYS,
        help=f"minimum days since publication before vetting (default: {DEFAULT_COOLDOWN_DAYS})",
    )
    vet_parent.add_argument(
        "--skip-cooldown",
        action="store_true",
        help="proceed even if the version is newer than --cooldown-days",
    )

    p_vet = sub.add_parser(
        "vet", parents=[vet_parent], help="one-shot: vet a single package end to end"
    )
    p_vet.set_defaults(func=cmd_vet)

    p_setup = sub.add_parser(
        "setup", parents=[rootless_parent], help="start the long-lived sandbox"
    )
    p_setup.set_defaults(func=cmd_setup)

    p_check = sub.add_parser(
        "check", parents=[vet_parent], help="vet one package against the running sandbox"
    )
    p_check.set_defaults(func=cmd_check)

    p_teardown = sub.add_parser(
        "teardown", parents=[rootless_parent], help="stop and remove the long-lived sandbox"
    )
    p_teardown.set_defaults(func=cmd_teardown)

    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
