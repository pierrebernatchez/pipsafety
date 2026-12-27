"""Shared constants for the pipvet sandboxed-vetting tool."""

from pathlib import Path

SANDBOX_NAME = "pipvet-sandbox"
IMAGE = "python:3.12-slim"
DEFAULT_COOLDOWN_DAYS = 3

# The inner pipeline script, mounted read-only into the sandbox. It is
# deliberately self-contained (stdlib only) since the pipvet package itself
# is not installed inside the sandbox image -- only this one file is.
INNER_SCRIPT = Path(__file__).parent / "_inner.py"
