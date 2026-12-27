#!/usr/bin/env python3
"""Runs INSIDE the disposable sandbox, never on the host: install one
pinned package, audit and scan it, and -- only if both pass -- lock it.

Self-contained (standard library only) deliberately: the pipvet package
itself is not installed in the sandbox image, only this one file is
mounted in, so it cannot import anything from pipvet's other modules.

Usage: _inner.py <name>==<version> [--allow-sdist]
"""

import argparse
import json
import subprocess
import sys


def run(cmd: list) -> subprocess.CompletedProcess:
    print(f"$ {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pin", help="exact pin, e.g. requests==2.32.3")
    parser.add_argument(
        "--allow-sdist",
        action="store_true",
        help="allow building from source if no wheel exists (default: refuse)",
    )
    args = parser.parse_args()

    if "==" not in args.pin:
        sys.exit(f"Refusing: '{args.pin}' is not an exact pin (need name==version).")
    name, version = args.pin.split("==", 1)

    run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])

    install_cmd = [sys.executable, "-m", "pip", "install"]
    if not args.allow_sdist:
        install_cmd.append("--only-binary=:all:")
    install_cmd.append(args.pin)

    if run(install_cmd).returncode != 0:
        sys.exit(
            f"REFUSED: could not install {args.pin} as a wheel. "
            "Re-run with --allow-sdist if a source build is genuinely expected."
        )

    run([sys.executable, "-m", "pip", "install", "pip-audit"])
    if run(["pip-audit"]).returncode != 0:
        sys.exit("REFUSED: pip-audit found known vulnerabilities (see output above).")

    run([sys.executable, "-m", "pip", "install", "guarddog"])
    scan = run(
        ["guarddog", "pypi", "scan", name, "--version", version, "--output-format=json"]
    )

    if scan.returncode != 0:
        sys.exit("REFUSED: GuardDog exited non-zero (see output above).")

    # The top-level "issues" count includes benign capability detections
    # (e.g. "this code can read files") alongside actual flagged risks --
    # it is NOT itself a verdict. The "risks" list and "risk_score.label"
    # are: confirmed against a real scan of requests==2.34.2, which reported
    # issues=3 (three harmless capability hits) but risks=[] and
    # risk_score.label="no_risks_detected". Gate on risks/risk_score, not
    # the raw issues count.
    risks = None
    risk_label = None
    try:
        parsed = json.loads(scan.stdout)
        if isinstance(parsed, dict):
            risks = parsed.get("risks")
            risk_label = parsed.get("risk_score", {}).get("label")
    except (json.JSONDecodeError, TypeError, AttributeError):
        pass

    if risks:
        sys.exit(
            f"REFUSED: GuardDog flagged real risks (risk_score label: {risk_label}) "
            "-- see JSON output above."
        )
    if risk_label is None:
        print(
            "NOTE: could not confirm GuardDog's structured risk_score/risks fields "
            "from its output -- relying on its exit code only (0 here, meaning "
            "GuardDog itself did not refuse). Review the printed output above "
            "yourself; a non-empty 'issues' count alone is NOT grounds for "
            "refusal, it includes benign capability detections."
        )
    else:
        print(f"GuardDog risk assessment: {risk_label} (risks: {risks}).")

    lock_path = f"/pipsafety-data/{name}-{version}.pylock.toml"
    lock = run([sys.executable, "-m", "pip", "lock", args.pin, "-o", lock_path])
    if lock.returncode != 0:
        sys.exit(
            "pip lock failed (see output above) -- requires pip >= 26.1; "
            "check the sandbox image's pip version."
        )

    print(f"PASSED inside the sandbox. Lockfile written to {lock_path}.")


if __name__ == "__main__":
    main()
