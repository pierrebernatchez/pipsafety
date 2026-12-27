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
import re
import subprocess
import sys

BANNER = "=" * 70


def normalize_name(name: str) -> str:
    # PEP 503 normalization (lowercase, run of -_. collapsed to a single
    # "-") so "requests" matches pip-audit's/PyPI's own idea of the same
    # name regardless of punctuation differences.
    return re.sub(r"[-_.]+", "-", name.lower())


def version_sort_key(v: str) -> tuple:
    # Dependency-free, good-enough-not-exact version comparison: split on
    # dots, compare numeric segments as ints. Not full PEP 440, but this is
    # only used to order a short list of *known fix versions* for display,
    # not to gate anything -- approximate is fine here.
    return tuple(int(p) if p.isdigit() else p for p in v.split("."))


def run(cmd: list, merge_stderr: bool = True, show_stdout: bool = True) -> subprocess.CompletedProcess:
    # merge_stderr=True (the default) routes the child's stderr into the
    # same pipe as its stdout, so there is only ever one stream for this
    # command's output -- no possibility of stdout/stderr reordering once
    # it crosses the subprocess -> docker exec -> terminal boundary, which
    # is what caused pip's own "experimental command" warning to print
    # after our verdict banner despite running first. The one place this
    # must stay off is the GuardDog JSON scan below, whose stdout needs to
    # stay pure JSON for json.loads() -- merging would corrupt it with
    # GuardDog's own stderr diagnostics.
    print(f"$ {' '.join(cmd)}", flush=True)
    if merge_stderr:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if result.stdout and show_stdout:
            print(result.stdout, flush=True)
    else:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.stdout and show_stdout:
            print(result.stdout, flush=True)
        if result.stderr:
            print(result.stderr, file=sys.stderr, flush=True)
    return result


def verdict(passed: bool, pin: str, detail: str, lock_path: str = "") -> None:
    # Deliberately all stdout, all flushed, no sys.exit(message) anywhere in
    # this module: mixing a stderr-written exit message with stdout-written
    # subprocess output caused exactly the confusing, out-of-order terminal
    # interleaving this function exists to fix -- the verdict must be the
    # single, unambiguous, unmissable last thing printed.
    print(flush=True)
    print(BANNER, flush=True)
    if passed:
        print(f"VERDICT: PASSED -- {pin}", flush=True)
        print(
            f"Lockfile (sandbox-internal path, not directly usable on your "
            f"host): {lock_path}",
            flush=True,
        )
        print(
            "The real, usable path on your machine is printed next, "
            "outside the sandbox.",
            flush=True,
        )
    else:
        print(f"VERDICT: REFUSED -- {pin}", flush=True)
        print(detail, flush=True)
    print(BANNER, flush=True)
    sys.exit(0 if passed else 1)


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
        verdict(False, args.pin, "Not an exact pin (need name==version).")
    name, version = args.pin.split("==", 1)

    run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])

    install_cmd = [sys.executable, "-m", "pip", "install"]
    if not args.allow_sdist:
        install_cmd.append("--only-binary=:all:")
    install_cmd.append(args.pin)

    if run(install_cmd).returncode != 0:
        verdict(
            False,
            args.pin,
            "Could not install as a wheel. Re-run with --allow-sdist if a "
            "source build is genuinely expected.",
        )

    run([sys.executable, "-m", "pip", "install", "pip-audit"])
    # --format=json so fix versions are parseable; merge_stderr=False keeps
    # stdout pure JSON (pip-audit's human-readable "Found N known
    # vulnerabilities" summary goes to stderr separately); show_stdout=False
    # because the raw JSON blob is unreadable -- we print our own derived,
    # deduplicated summary below instead (the real JSON had each
    # vulnerability listed twice; pip-audit's own doing, not a parsing bug
    # here).
    audit = run(
        [sys.executable, "-m", "pip_audit", "--format=json"],
        merge_stderr=False,
        show_stdout=False,
    )

    fix_versions: set = set()
    try:
        parsed = json.loads(audit.stdout)
        for dep in parsed.get("dependencies", []):
            vulns = dep.get("vulns", [])
            if not vulns:
                continue
            print(f"  {dep.get('name')} {dep.get('version')}:", flush=True)
            seen_ids: set = set()
            for v in vulns:
                vid = v.get("id")
                if vid in seen_ids:
                    continue
                seen_ids.add(vid)
                dep_fix_versions = v.get("fix_versions", [])
                print(
                    f"    {vid} -- fix version(s): "
                    f"{', '.join(dep_fix_versions) or 'none published'}",
                    flush=True,
                )
                if normalize_name(dep.get("name", "")) == normalize_name(name):
                    fix_versions.update(dep_fix_versions)
    except (json.JSONDecodeError, TypeError, AttributeError):
        if audit.stdout:
            print(audit.stdout, flush=True)  # fall back to showing it raw

    if audit.returncode != 0:
        detail = "pip-audit found known vulnerabilities (see output above)."
        if fix_versions:
            ordered = sorted(fix_versions, key=version_sort_key)
            highest = ordered[-1]
            # Different vulnerabilities in the same package can have
            # different fix versions (confirmed in a real run: one CVE
            # fixed in 2.32.4, a separate one only fixed in 2.33.0) --
            # suggesting the lowest listed version would leave the package
            # still vulnerable to the other one. Only the highest is a
            # genuinely safe suggestion.
            detail += (
                f" Known fix version(s) for {name}: {', '.join(ordered)}. "
                f"A version >= {highest} should resolve everything found "
                f"here. Try: pipvet vet {name}=={highest}"
            )
        verdict(False, args.pin, detail)

    run([sys.executable, "-m", "pip", "install", "guarddog"])
    scan = run(
        ["guarddog", "pypi", "scan", name, "--version", version, "--output-format=json"],
        merge_stderr=False,  # stdout must stay pure JSON for json.loads() below
    )

    if scan.returncode != 0:
        verdict(False, args.pin, "GuardDog exited non-zero (see output above).")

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
        verdict(
            False,
            args.pin,
            f"GuardDog flagged real risks (risk_score label: {risk_label}) "
            "-- see JSON output above.",
        )
    if risk_label is None:
        print(
            "NOTE: could not confirm GuardDog's structured risk_score/risks fields "
            "from its output -- relying on its exit code only (0 here, meaning "
            "GuardDog itself did not refuse). Review the printed output above "
            "yourself; a non-empty 'issues' count alone is NOT grounds for "
            "refusal, it includes benign capability detections.",
            flush=True,
        )
    else:
        print(f"GuardDog risk assessment: {risk_label} (risks: {risks}).", flush=True)

    # PEP 751 named lock files must match ^pylock\.([^.]+)\.toml$ -- "pylock."
    # prefix, and the label between it and ".toml" may not itself contain a
    # dot (duplicated from common.lockfile_label: this module is deliberately
    # self-contained and can't import from the pipvet package).
    label = f"{name}-{version}".replace(".", "_")
    lock_path = f"/pipsafety-data/pylock.{label}.toml"
    lock = run([sys.executable, "-m", "pip", "lock", args.pin, "-o", lock_path])
    if lock.returncode != 0:
        verdict(
            False,
            args.pin,
            "pip lock failed (see output above) -- requires pip >= 26.1; "
            "check the sandbox image's pip version.",
        )

    verdict(True, args.pin, "", lock_path)


if __name__ == "__main__":
    main()
