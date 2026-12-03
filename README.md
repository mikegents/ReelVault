# ReelVault

A self-hosted, AI-powered personal content assistant: submit anything, then ReelVault understands it, organizes it and takes useful action.

**Status:** Phase 1 in progress. The project skeleton and CI are in place (RV-010); features land one backlog item per pull request.

| Document | Purpose |
|---|---|
| [SYSTEM_SPECIFICATION.md](SYSTEM_SPECIFICATION.md) | Source of truth (draft) |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Architecture, diagrams, domain model |
| [docs/phase0/FEASIBILITY_AND_RISKS.md](docs/phase0/FEASIBILITY_AND_RISKS.md) | External platform research and risk register |
| [docs/BACKLOG.md](docs/BACKLOG.md) | MVP definition and prioritized backlog |
| [docs/TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md) | Test-driven development rules and test layers |
| [docs/phase0/DECISIONS.md](docs/phase0/DECISIONS.md) | Open decisions awaiting owner approval |

## Development

Requires [uv](https://docs.astral.sh/uv/). uv installs Python 3.12 from `.python-version` if needed.

```bash
uv sync                      # create .venv with runtime and dev dependencies
uv run pytest                # all tests; the network is blocked, integration tests skip without services
uv run ruff check . && uv run ruff format --check .
uv run mypy                  # strict type checking
uv run lint-imports          # hexagonal layer contracts (docs/ARCHITECTURE.md §1)
```

Test layers live in `tests/unit`, `tests/contract`, `tests/security` and `tests/integration` (see [docs/TESTING_STRATEGY.md](docs/TESTING_STRATEGY.md)). Unit, contract and security tests cannot open sockets; integration tests can, and in CI they run against Postgres (pgvector) and Redis service containers addressed by `REELVAULT_TEST_POSTGRES_ADDR` and `REELVAULT_TEST_REDIS_ADDR`.

CI (`.github/workflows/ci.yml`) runs lint, format, mypy, import-linter, the test layers with coverage (80% minimum), integration tests and a gitleaks secret scan on every push to `main` and every pull request.
