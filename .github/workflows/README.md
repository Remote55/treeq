# Workflows

Each one runs on pushes to `main` and on pull requests, but only when files it covers have changed. CodeQL is the exception: it runs on every PR to `main` and once a week.

| Workflow | What it checks |
|---|---|
| `ci-web.yml` | lint, types, tests and build for `apps/web` and `packages/` |
| `ci-api.yml` | ruff, mypy and pytest for `services/api`, then builds the Docker image and analyses a point cloud through it |
| `ci-ml.yml` | ruff and the full pytest suite for `services/ml`, plus the tests that keep the README and docs in step with the measured figures |
| `codeql.yml` | security scan for the TypeScript and Python code |

Editing `README.md` or some files under `docs/` starts `ci-ml.yml` too, because the figures in them are tested. The full list is in the `paths:` block of each file.

No secrets are needed. The web build uses placeholder Supabase values.
