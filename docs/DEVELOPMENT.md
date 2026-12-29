# Development checks

The repository uses Ruff for Python linting. The authoritative settings are in
`pyproject.toml`; CI installs the pinned Ruff version and runs the same lint
command on pull requests.

## Run locally

From the repository root:

```sh
python3 -m pip install ruff==0.14.10
ruff check .
```

To inspect formatting without changing files:

```sh
ruff format --check .
```

To apply Ruff formatting intentionally:

```sh
ruff format .
```

Review the diff before committing formatting changes. Do not combine a large
format-only rewrite with functional or network-safety changes unless the review
can clearly distinguish the two.

## Current lint scope

The initial enforced rules are Ruff's pycodestyle error families E4/E7/E9 and
Pyflakes F, including F601 for duplicate literal dictionary keys. This catches
syntax/import/name and common correctness defects while
avoiding an unreviewed mass-reformat of the existing codebase. Expand the rule
set in deliberate follow-up changes after reviewing and fixing existing findings.

CI lint success is necessary but does not replace unit tests, Debian package
builds, or live Debian 13 network/routing acceptance tests.
