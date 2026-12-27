---
title: "Staying Safe When Installing from the Public PyPI Index"
---

*A short practical paper on the consumer side of Python supply-chain
security — December 2026.*

## Why this matters

`pip install` is not a download. For a package distributed as a wheel, it's
close to one — a wheel is just files, unpacked into place. But the moment
pip has to build something from a source distribution (an `sdist`), or
invoke a [PEP 517](https://peps.python.org/pep-0517/) build backend, it is
running arbitrary Python on your machine, with your user's privileges,
before you have ever `import`ed a single line of the package you asked for.

It is easy to not notice this distinction, because most of the time it
doesn't matter — the ecosystem is overwhelmingly benign, and most popular
packages ship wheels. But "most of the time" is exactly the gap an
attacker needs. Anyone who has spent time around software-cracking
communities knows how thin the line is between a workstation and a
motivated, technically capable adversary. `pip install <name>` from a
typed-in or copy-pasted package name deserves the same scrutiny as running
a downloaded binary — because, in the cases that matter, that's what it is.

This paper covers the real mechanisms of attack against *installing from*
the public PyPI index, and the concrete, currently available mitigations
for each — not hypothetical defenses, but what actually exists and works
today.

## The threat model

### Typosquatting

The oldest trick: publish a package with a name one keystroke away from a
popular one (`reqeusts`, `python-dateutil` vs. `dateutil`) and wait for
someone to mistype. Mitigated almost entirely by *not typing package names
from memory* — copy them from the project's actual documentation, or from
a lockfile you already vetted once.

### Slopsquatting

A 2026-fresh variant of the same idea, created by AI coding assistants.
Large language models occasionally hallucinate plausible-sounding package
names that do not exist. Attackers have started pre-registering those
hallucinated names on public indexes, betting that someone will copy an
AI-suggested `pip install` command without checking that the package is
real. This is directly relevant to anyone pair-programming with an AI
assistant day to day: **never trust a package name an AI suggests —
including this one's author — without independently confirming the
package exists, has a real history, and has a reasonable number of other
users.**

### Account takeover / compromised maintainer

Here the package name is correct and the package has a real history — but
a release was poisoned after the fact, via a stolen maintainer credential,
a compromised CI pipeline, or a hijacked build environment. This is the
hardest category to defend against as a consumer, because nothing about
the package's *name* or *reputation* looks wrong; only the specific release
is bad. The honest limitation: if the maintainer's own build machine is
compromised, no signing scheme that lives on that same machine protects
you either — this is a reminder that signing bounds a different risk
("was this file tampered with downstream of signing") than "is the signer
trustworthy and uncompromised."

### Dependency confusion

If an organization publishes internal/private packages under a given name
on a private index, and that same name is also published publicly on PyPI
with a higher version number, a misconfigured resolver can be tricked into
preferring the public (attacker-controlled) package — the classic
"dependency confusion" attack. This happens because `pip install
--extra-index-url <private> <name>` checks both indexes and normally
prefers whichever serves the **highest matching version**, with no
awareness that the public one might be impersonating a private package it
was never meant to resolve to. As a consumer, the mitigation is the same
as everywhere else in this paper: **pin exact versions**, and be
deliberate about which index is actually expected to serve a given
package name.

### Build-time code execution

Revisit the distinction from the introduction: a wheel is inert at install
time. An `sdist` is not — building one runs `setup.py` or a PEP 517 build
backend's code directly. A malicious package doesn't need you to use it;
`pip install` alone can be enough if it has to build from source.

## Defense in depth: what actually mitigates each

No single one of the following is sufficient alone. Each closes a gap the
others cannot.

### Hash-pinned lockfiles

[PEP 751](https://peps.python.org/pep-0751/) standardized a lock file
format, `pylock.toml`, which is now **Final**. Unlike a loose
`requirements.txt`, it requires a cryptographic hash for every package.
pip added experimental lockfile generation in 25.1 (April 2025) and
experimental installation *from* a lockfile in 26.1 (April 2026):

```
pip lock                                    # generate pylock.toml
pip install -r pylock.toml                  # install from it
```

Or, with the older but still-supported hash-checking mode directly:

```
pip install --require-hashes -r requirements.txt
```

Either way, pip refuses to install anything whose hash doesn't match what
was locked — this closes the "the artifact was swapped after I last
checked it" gap completely. It does **not** help if the package was
already malicious the day you first locked it.

### Prefer binary installs

```
pip install --only-binary=:all: <package>
```

Forces wheel-only installs, refusing to fall back to building from source.
This sidesteps most build-time code execution outright, and fails loudly
for anything that's sdist-only — which is itself a useful signal about a
package worth a closer look.

### Known-vulnerability auditing

```
pip-audit
```

or `uv audit`. Important limitation, stated plainly in `pip-audit`'s own
documentation: this checks for *known, disclosed* vulnerabilities (CVEs),
not malicious intent. A brand-new malicious package has no CVE yet. Don't
mistake a clean `pip-audit` run for "safe."

### Malicious-behavior scanning

A distinct, newer tool category from CVE auditing: tools like **Socket**
and **GuardDog** perform static and behavioral analysis of package code
itself — looking for patterns like obfuscation, unexpected network calls,
or suspicious install-time hooks — rather than checking against a database
of already-known issues. This is the layer that has a chance of catching
something genuinely new.

### Cooldown policy

A simple, cheap practice: don't immediately adopt a freshly published
version. Most malicious releases that do get caught are caught within days
of publication, by the community, automated scanners, or the index's own
malware checks. Waiting even a short, deliberate window before upgrading
to "the latest" meaningfully reduces exposure to zero-day malicious
releases, at near-zero cost.

### Sandboxed vetting workflow

The highest-leverage practice for anyone who, like the author, is careful
to keep sensitive material off of exposed surfaces: **never let the first
install of an unfamiliar dependency land directly on a machine that holds
anything sensitive.** Vet it first in a disposable container or VM —
install it there, run `pip-audit` and a behavior scanner there, read what
it actually pulled in — and only promote it (pinned, hashed, reviewed) to
the real machine once it's passed that scrutiny. This is a workflow
discipline, not a tool, and it's the one practice that still helps even
against a brand-new, nobody's-seen-it-yet malicious package.

**A plain Python virtual environment (`venv`) is not a sandbox and does not
belong in this step.** A `venv` isolates installed *packages* from your
global site-packages — nothing more. Code that runs during a build or an
import still executes as your own user, with full access to your
filesystem (SSH keys, browser cookies, dotfiles) and the network
(exfiltration is one HTTP request away). None of that is restricted by a
`venv`. The actual isolation boundary is a disposable **container** (shares
the host kernel, but gives a separate filesystem/process/network
namespace — the practical default) or a **VM** (a real hypervisor
boundary, worth it for anything higher-stakes than routine vetting). Use
one of those two for this step, every time — not a venv alone.

## A practical checklist

1. Never type or trust a package name from memory or an AI suggestion —
   verify it exists, has real history, and has plausible usage.
2. Vet any *new* dependency in a disposable sandbox before it touches a
   machine with sensitive material.
3. Lock with hashes (`pylock.toml` / `--require-hashes`); never resolve
   unpinned in a context that matters.
4. Prefer `--only-binary=:all:` where the package ecosystem allows it.
5. Run `pip-audit` (or `uv audit`) routinely — and remember it is not
   malware defense, only known-CVE defense.
6. Add a malicious-behavior scan (Socket, GuardDog, or similar) for
   anything going into a context you actually care about.
7. Apply a cooldown before adopting freshly published versions of
   anything you depend on.
8. Pin exact versions everywhere, partly against drift, partly against
   dependency confusion.

None of this is exotic. All of it is available today, with tools already
installed or a single `pip install` away. The gap, almost always, is habit
— not tooling.

## Worked example: vetting `requests` end to end

Everything above is abstract until it's a sequence of real commands. Here is
the full checklist applied to one familiar, genuinely safe package —
[`requests`](https://pypi.org/project/requests/) — not because it needs this
scrutiny, but because using a package everyone already recognizes makes it
easy to see the *mechanics* clearly, so you can apply the same sequence to
something you don't already trust.

**1. Confirm the name is real before touching it.**

```
pip index versions requests
```

This queries PyPI directly and lists real, published versions — confirming
the package exists and has an actual history, without installing anything.
Also worth a glance: the project page itself,
`https://pypi.org/project/requests/`, for maintainer activity and download
counts — a brand-new or single-release project is a signal to slow down.

**2. Do the first install in a disposable container, not your real
machine.**

```
sudo docker run --rm -it python:3.12-slim bash
```

(`sudo` is required on a typical Docker install, because `dockerd` runs as
root and its socket is owned by `root:docker`. Resist the common workaround
of adding your user to the `docker` group to avoid typing `sudo` — that
group is effectively root-equivalent, since anyone in it can mount the
host's filesystem into a container and get full root with no further
prompt, which defeats the point of a vetting step like this one. If you
want to drop the `sudo` *without* that tradeoff, use a rootless runtime
instead — Docker's own rootless mode, or Podman, which has no privileged
daemon at all.)

This is the step that actually matters, and it's worth being precise about
why: a `venv` does **not** belong here. A `venv` only separates installed
packages from your global site-packages — code that runs during a build or
an import still executes as your own user, with full filesystem and
network access either way. The container is what actually provides a
separate filesystem, process, and network namespace; `--rm` means it (and
anything it touched) disappears the moment you exit. Once inside the
container, creating a `venv` is still fine, normal practice — it's just not
a substitute for the container itself:

```
python3 -m venv /tmp/vet-requests && source /tmp/vet-requests/bin/activate
```

**3. Install pinned, and binary-only.**

```
pip install --only-binary=:all: requests==2.34.2
```

`--only-binary=:all:` means this either installs a wheel or fails outright —
it never falls back to running a build backend's code.

**4. Audit for known vulnerabilities.**

```
pip install pip-audit
pip-audit
```

Run with no arguments, `pip-audit` checks what's *actually installed* in the
active environment — avoiding the "resolving a requirements file is
equivalent to installing it" trap its own documentation warns about.

**5. Scan for malicious behavior, not just known CVEs.**

```
pip install guarddog
guarddog pypi scan requests --version 2.34.2
```

GuardDog inspects the package's actual source for suspicious patterns
(obfuscation, unexpected network calls, risky install hooks) rather than
checking it against a database of already-known issues.

**6. Once it passes, lock it with hashes.**

```
pip lock requests==2.34.2 -o pylock.toml
```

(or, with the more established `pip-tools`:
`pip-compile --generate-hashes --output-file=requirements.txt requirements.in`
where `requirements.in` contains `requests==2.34.2`).

**7. Only now does it touch the real machine — installed from the locked,
hashed file, not re-resolved from the index.**

```
pip install -r pylock.toml
```

or, with the `pip-tools` output: `pip install --require-hashes -r requirements.txt`.

**8. Before ever repeating this for a freshly published version, apply a
cooldown.**

```
curl -s https://pypi.org/pypi/requests/json \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['releases']['2.34.2'][0]['upload_time'])"
```

Compare that upload timestamp against today's date — if it's only hours or a
couple of days old, consider waiting before adopting it, per the cooldown
rationale above.

Eight steps, each mapping directly to one item on the checklist — none of it
exotic, all of it runnable today.

**A real example of step 4 earning its keep**: an earlier draft of this
paper used `requests==2.32.3` throughout this worked example. Running the
actual vetting pipeline against it caught two real, disclosed
vulnerabilities (`PYSEC-2026-1872`, `PYSEC-2026-2275`) and correctly
refused to produce a lockfile — which is why the version shown above was
changed to `2.34.2` instead. This is also the reason no example version is
a permanent recommendation: `pip-audit` only knows about vulnerabilities
disclosed *so far*, so re-run step 4 yourself before trusting any fixed
version number, including this one.

## Sources

- [PyPI's Sigstore-powered attestations are now generally available](https://blog.sigstore.dev/pypi-attestations-ga/) — Sigstore Blog
- [The 2026 State of Package Registry Provenance: Who Is Signing What?](https://zenn.dev/sqer/articles/e4df3d397f5651?locale=en)
- [Signing and Attestations Across Package Registries](https://nesbitt.io/2026/10/30/signing-and-attestations-across-package-registries.html)
- [Defense in Depth: A Practical Guide to Python Supply Chain Security](https://bernat.tech/posts/securing-python-supply-chain/) — Bernát Gábor
- [Python supply chain security tools in 2026: cooldowns, uv audit, pip-audit, GuardDog, Socket](https://dev.to/eyalsec/python-supply-chain-security-tools-in-2026-cooldowns-uv-audit-pip-audit-guarddog-socket-5cem) — DEV Community
- [Slopsquatting](https://en.wikipedia.org/wiki/Slopsquatting) — Wikipedia
- [What is PEP 751?](https://pydevtools.com/handbook/explanation/what-is-pep-751/)
- [PEP 751 — pylock.toml](https://peps.python.org/pep-0751/)
- [PEP 458 — Surviving a Compromise of PyPI](https://legacy.python.org/dev/peps/pep-0458/)
