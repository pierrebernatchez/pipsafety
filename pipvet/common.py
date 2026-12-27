"""Shared constants for the pipvet sandboxed-vetting tool."""

import os
from pathlib import Path

SANDBOX_NAME = "pipvet-sandbox"
IMAGE = "python:3.12-slim"
DEFAULT_COOLDOWN_DAYS = 3

# The inner pipeline script, mounted read-only into the sandbox. It is
# deliberately self-contained (stdlib only) since the pipvet package itself
# is not installed inside the sandbox image -- only this one file is.
INNER_SCRIPT = Path(__file__).parent / "_inner.py"

# Where vetted lockfiles accumulate -- one central store rather than
# scattered per-project directories, since the point of vetting is "trust
# this package everywhere," not just in whatever directory you happened to
# run pipvet from. XDG_DATA_HOME is data (generated/reusable), not config,
# so this deliberately follows that variable, not XDG_CONFIG_HOME.
XDG_DATA_HOME = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
DATA_DIR = XDG_DATA_HOME / "pipsafety"


def lockfile_label(name: str, version: str) -> str:
    # PEP 751 requires a named lock file to match ^pylock\.([^.]+)\.toml$ --
    # "pylock." prefix (not suffix), and the label between it and ".toml"
    # may not itself contain a dot. A bare f"{name}-{version}" violates
    # both: wrong position, and the version's own dots break the regex.
    # Confirmed the hard way -- pip's own `pip lock` warned
    # "is not a valid lock file name" on the original <name>-<version>
    # suffix scheme.
    return f"{name}-{version}".replace(".", "_")


def lockfile_path(name: str, version: str) -> Path:
    # Version is part of the label, not just the name: the whole point of
    # a central store is that vetting a new version must not silently
    # clobber an older version's lockfile that some other project still
    # pins to.
    return DATA_DIR / f"pylock.{lockfile_label(name, version)}.toml"
