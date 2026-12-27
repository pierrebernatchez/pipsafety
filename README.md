# pipsafety

A short white paper on staying safe when installing packages from the
public PyPI index — the consumer side of Python supply-chain security
(typosquatting, slopsquatting, compromised maintainers, build-time code
execution, and what actually mitigates each, as of December 2026).

This is deliberately scoped to the consumer side only — safely
*installing* from the public index. Safely *publishing* your own private
index is a related but separate concern, not covered here.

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

If/when it's distributed, it'll be through a private package index, not
public PyPI:

```
pip install --extra-index-url https://to-be-determined/simple pipvet
```

Left as a placeholder deliberately — `pipvet` hasn't been vetted or
hardened in any way itself yet, so it isn't pointed at a real, live index
until that's actually true. Update this once it is.
