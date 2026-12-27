"""Sandbox-vet a pinned PyPI package and produce a hash-locked pylock.toml.

Operationalizes the workflow documented in this repo's whitepaper.md: name
verification, a cooldown check, a disposable Docker sandbox for the actual
install, pip-audit, a GuardDog malicious-behavior scan, and -- only if all
of that passes -- a hash-pinned pylock.toml you install yourself afterward.
"""

__version__ = "0.1.0"
