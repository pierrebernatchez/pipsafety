# pipsafety

A short white paper on staying safe when installing packages from the
public PyPI index — the consumer side of Python supply-chain security
(typosquatting, slopsquatting, compromised maintainers, build-time code
execution, and what actually mitigates each, as of December 2026).

This is a companion piece to, but independent of, the package-signing work
in `mypackageindex` — that project is about safely *publishing* a private
index; this one is about safely *installing* from the public one.

## Building the PDF

```
pandoc whitepaper.md -o whitepaper.pdf --pdf-engine=weasyprint
```

`whitepaper.pdf` is generated, not committed (see `.gitignore`).

## `pipvet` — the paper's checklist, as a tool

`pipvet` automates the whole "vet, then lock" sequence from the worked
example into one command, so the fast/rushed path is still the safe one.
Install it (same convention as `mypackageindex`'s `staticpypitools`):

```
flit build
flit install
```

**One-shot mode** — vets a single package in a fresh, disposable sandbox,
tears it down afterward, and writes a lockfile if (and only if) everything
passes:

```
pipvet vet requests==2.34.2
```

A bare name also works and resolves to the latest version pip finds:

```
pipvet vet requests
```

Worth knowing: the latest release is also the one most likely to still be
inside the cooldown window, so `pipvet vet <name>` with no version will
often get refused for exactly that reason — not a bug. Pin an older,
already-cooled version explicitly, or pass `--skip-cooldown`, if you want
the bleeding-edge release anyway.

**Multi-vet mode** — vet several packages without paying the
container-startup cost each time:

```
pipvet setup
pipvet check requests==2.34.2
pipvet check flask==3.1.0
pipvet teardown
```

Passing lockfiles accumulate in one central store —
`$XDG_DATA_HOME/pipsafety`, or `~/.local/share/pipsafety` if that's unset —
named `pylock.<name>-<version>.toml` (dots in the version are replaced with
underscores, e.g. `pylock.requests-2_34_2.toml`). This follows PEP 751's
required naming pattern for a named lock file,
`^pylock\.([^.]+)\.toml$` — `pip lock` itself will warn
`"... is not a valid lock file name"` if you don't match it, which is how
this convention was arrived at. The version is part of the label
deliberately, so vetting a newer release never clobbers an older one some
other project still pins to. That's a different place than a per-project
`pyproject.toml`-adjacent lockfile — the point here is "I vetted this once,
I trust it everywhere," not a project-scoped dependency snapshot.

Either way, `pipvet` never installs the result for you — that final step
stays deliberate and manual. A passing run prints the exact path and
command, e.g.:

```
pip install -r ~/.local/share/pipsafety/pylock.requests-2_34_2.toml
```

**The pip you run that install command with needs to be >= 26.1, separately
from whatever pip the sandbox used to create the lockfile.** A pip older
than that doesn't recognize `pylock.toml` at all and falls back to parsing
it as a classic `requirements.txt` — the symptom is a confusing
`Invalid requirement: 'lock-version = "1.0"'` error on the file's first
line, not anything about requests/dependencies. Fresh venvs often bundle an
older pip (confirmed: a plain `python3 -m venv` here produced pip 24.0) —
`pip install --upgrade pip` in whatever environment you're installing into
if you hit this.

What it checks, matching the paper's checklist exactly: the name is real
(`pip index versions`), a cooldown has passed since publication, the
install is wheel-only (`--only-binary=:all:`, override with
`--allow-sdist`), `pip-audit` is clean, and GuardDog finds nothing. Any
failure refuses to produce a lockfile — it does not warn-and-continue.

`sudo` is required for the underlying `docker` calls unless you pass
`--rootless` (for rootless Docker or Podman) — see the "Sandboxed vetting
workflow" section of `whitepaper.md` for why.

**Not yet tested against a real Docker daemon** — written carefully against
documented `docker run`/`exec` behavior, and the host-side checks (name
verification, cooldown, argument handling) are verified working, but the
sandbox-orchestration path itself wants a real run-through with Docker
permissions before you trust it fully.
