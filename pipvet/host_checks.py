"""Read-only checks that run on the host, before anything touches the
sandbox -- confirming the package name is real and applying the cooldown
policy, both from whitepaper.md. Neither of these executes the package's
own code, so they don't need isolation.
"""

import json
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone


def verify_package_exists(name: str) -> str:
    """Confirms `name` exists on the index and returns the latest version
    pip resolves for it -- callers decide whether to actually use "latest"
    or just wanted the existence check.
    """
    result = subprocess.run(
        ["pip", "index", "versions", name], capture_output=True, text=True
    )
    if result.returncode != 0:
        sys.exit(
            f"Refusing to vet '{name}': pip could not find it on the index.\n"
            f"{result.stderr.strip()}\n"
            "This is exactly the typosquatting/slopsquatting check -- "
            "double-check the name before trying again."
        )
    print(result.stdout.strip(), flush=True)

    match = re.match(rf"^{re.escape(name)} \(([^)]+)\)", result.stdout.strip())
    if not match:
        sys.exit(f"Could not parse the latest version of '{name}' from pip's output.")
    return match.group(1)


def check_cooldown(name: str, version: str, cooldown_days: int, skip: bool) -> None:
    url = f"https://pypi.org/pypi/{name}/json"
    with urllib.request.urlopen(url, timeout=15) as resp:
        data = json.load(resp)

    files = data.get("releases", {}).get(version)
    if not files:
        sys.exit(f"Refusing to vet: no release files found for {name}=={version}.")

    upload_time = datetime.fromisoformat(files[0]["upload_time"]).replace(
        tzinfo=timezone.utc
    )
    age = datetime.now(timezone.utc) - upload_time
    cooldown = timedelta(days=cooldown_days)

    if age < cooldown and not skip:
        sys.exit(
            f"Refusing to vet: {name}=={version} was published {age} ago, "
            f"under the {cooldown_days}-day cooldown window.\n"
            "Re-run with --skip-cooldown if you consciously want to proceed anyway."
        )
    print(f"{name}=={version} published {upload_time.isoformat()} ({age} ago) -- cooldown OK.")
