# Bhookh

## Setup

```bash
uv sync --extra dev
```

## Static Checks & Pre-Commit Hooks

This repo uses `pre-commit` with Ruff (lint + format), `ty` (type checking), `pydoclint`, file hygiene hooks, `uv-lock`, and `gitleaks`.

```bash
# Install git pre-commit hook (one-time per clone)
uv run pre-commit install

# Run all static checks across the entire repo
uv run pre-commit run --all-files
```
