# Contributing to EpisodAI

Thank you for contributing to EpisodAI!

## Setup & Verification

```bash
git clone https://github.com/lalithbuilds/episodai.git
cd episodai
# Test minimal core tier (hash embedding fallback):
pip install -e ".[dev]"
python3 -m pytest -q

# Test full semantic tier:
pip install -e ".[all,v4,dev]"
python3 -m pytest -q
ruff check src/episodai tests/
```

## Rules for Contributors

- Use the canonical `episodai` package namespace (`src/episodai/`), not the deprecated `engram` shim.
- Keep both the minimal core tier (`mcp` + SQLite) and full `[all]` tier passing in CI.
- Include a regression test for every bug fix or feature.

## Good First Issues

1. Remove the `engram` compatibility shim (`src/engram/`) in the next major release after the deprecation window.
2. Add a dedicated CLI subcommand `episodai version` printing package and SQLite/sqlite-vec versions.
3. Add a unit test verifying `v4` optional extra isolation when `pyzmq` is absent.
