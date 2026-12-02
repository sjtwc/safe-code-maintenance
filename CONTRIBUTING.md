# Contributing

## Commit messages

All commits MUST follow the [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/)
specification:

```text
<type>[optional scope][!]: <description>
```

Permitted types: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`,
`chore`, `revert`.

Breaking changes MUST use `!` before the colon and include a `BREAKING CHANGE:` footer:

```text
feat(api)!: drop legacy endpoint

BREAKING CHANGE: clients must migrate to /v2/items.
```

Descriptions MUST be imperative and no longer than 72 characters.

## Local hooks

Install [pre-commit](https://pre-commit.com/) once per checkout:

```bash
python -m pip install pre-commit
pre-commit install
```

`pre-commit install` reads `default_install_hook_types` from `.pre-commit-config.yaml` and
installs both hooks:

- `commit-msg` — rejects non-conforming messages at commit time.
- `pre-push` — re-checks every commit on the branch before pushing.

Hooks can be bypassed with `--no-verify`, but CI enforces the same rules.

## CI

The `Commit messages` workflow validates pull request titles, all commits in a pull request,
and commits pushed to `main`. Once the repository is hosted on GitHub, mark the
`conventional-commits` check as required in branch protection.
