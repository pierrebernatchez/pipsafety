"""pipvet -- sandbox-vet a pinned PyPI package and produce a hash-locked
pylock.toml, operationalizing whitepaper.md's checklist.

Two modes:
  pipvet vet <name>==<version>        one-shot: spin up an ephemeral
                                       sandbox, vet, tear it down, and
                                       write <name>pylock.toml
  pipvet setup / check / teardown     vet several packages against one
                                       long-lived sandbox without paying
                                       the container-startup cost each time

Either way, nothing installs the result for you -- that's left as your own,
deliberate final step: pip install -r <name>pylock.toml
"""

import argparse
import sys

from pipvet import docker_runner, host_checks
from pipvet.common import DEFAULT_COOLDOWN_DAYS


def _docker_cmd(rootless: bool) -> list:
    return ["docker"] if rootless else ["sudo", "docker"]


def _host_gate(pin: str, cooldown_days: int, skip_cooldown: bool) -> None:
    if "==" not in pin:
        sys.exit(f"Refusing: '{pin}' is not an exact pin (need name==version).")
    name, version = pin.split("==", 1)
    host_checks.verify_package_exists(name)
    host_checks.check_cooldown(name, version, cooldown_days, skip_cooldown)


def _inner_args(pin: str, allow_sdist: bool) -> list:
    args = [pin]
    if allow_sdist:
        args.append("--allow-sdist")
    return args


def cmd_vet(args: argparse.Namespace) -> None:
    _host_gate(args.pin, args.cooldown_days, args.skip_cooldown)
    rc = docker_runner.run_in_ephemeral_sandbox(
        _docker_cmd(args.rootless), _inner_args(args.pin, args.allow_sdist)
    )
    sys.exit(rc)


def cmd_setup(args: argparse.Namespace) -> None:
    docker_runner.start_sandbox(_docker_cmd(args.rootless))


def cmd_check(args: argparse.Namespace) -> None:
    _host_gate(args.pin, args.cooldown_days, args.skip_cooldown)
    rc = docker_runner.run_in_persistent_sandbox(
        _docker_cmd(args.rootless), _inner_args(args.pin, args.allow_sdist)
    )
    sys.exit(rc)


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
    vet_parent.add_argument("pin", help="exact pin to vet, e.g. requests==2.32.3")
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
