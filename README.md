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

A companion tool, `pipvet`, automates this paper's whole vetting checklist
into one command. It lives in a separate, private repo — not published
here, since this repo is meant to be freely readable and the tool isn't
(yet) ready for that.
