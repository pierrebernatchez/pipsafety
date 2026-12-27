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

## Companion tool

A companion tool, `pipvet`, encapsulates this paper's whole vetting
checklist into one command — every step it takes maps directly to a step
in the checklist above. It lives in a separate, private repo, not
published here, since this repo is meant to be freely readable and the
tool isn't (yet) ready for that.

If/when it's distributed, it'll be through Pierre's own private package
index (the same one used for his other personal projects), not public
PyPI:

```
pip install --extra-index-url https://pypi-bernatchez-net-zone.b-cdn.net/simple/ pipvet
```

Not live yet as of this writing — `pipvet` hasn't actually been published
there.
