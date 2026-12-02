# ReelVault — Testing Strategy

## Principles
1. **Strict red → green → refactor.** For every backlog item: write acceptance criteria → write failing tests → confirm they fail *for the expected reason* (the failure output is recorded in the feature report) → write the minimum code → all green → refactor.
2. **A valid test is never weakened to pass a wrong implementation.** If a test turns out to be wrong, the change is called out explicitly in the feature report with the reason.
3. **No paid or external calls in the default suite.** Unit tests run with networking disabled (`pytest-socket`); all ports have in-memory fakes.
4. **Deterministic:** an injected `Clock` and `IdGenerator`, no sleeps (fake backoff timers), fixed seeds.

## Test layers

| Layer | Location | What | Infrastructure | Runs in CI |
|---|---|---|---|---|
| Unit | `tests/unit/` | domain rules, state machine, `Fact` provenance, URL canonicalization, use cases with fakes, handlers, embed builders, policies | none | ✅ every push |
| Contract | `tests/contract/` | (a) **Port contract suites**: one shared test class per port that both the fake and the real adapter must pass; (b) **provider response contracts**: adapters parse recorded real responses (Steam JSON, OpenAI payloads, yt-dlp info JSON) | none (`respx` replays HTTP) | ✅ |
| Integration | `tests/integration/` | repositories and migrations on real Postgres + pgvector, RQ with real Redis, FFmpeg on generated media, outbox delivery | Postgres and Redis service containers, ffmpeg binary | ✅ |
| Security | `tests/security/` | SSRF matrix (IPv4/IPv6/mapped/decimal/octal forms, redirects, DNS rebinding through an injected resolver), path traversal, upload spoofing, command-argument injection, prompt-injection fixtures, log redaction, authorization bypass attempts | mostly none | ✅ |
| Live (opt-in) | `tests/live/` marked `live` | one real call per provider to detect API drift | real keys from env | ❌ manual only: `pytest -m live` |
| Evals | `evals/` | AI accuracy and cost on the labeled sample set; produces a report, does not pass or fail CI | real keys | ❌ manual, per prompt or model change |

## Fixtures
- **Media:** generated at test time with `ffmpeg -f lavfi` (test patterns, a tone, silence, a static image, scene cuts, text overlays via `drawtext`). No copyrighted or downloaded media in git.
- **External responses:** recorded JSON in `tests/fixtures/<service>/`, scrubbed of personal data, with a README saying when and how each was captured.
- **Malicious inputs:** `tests/fixtures/security/` (HTML disguised as mp4, a zip bomb, injection captions, oversized headers).

## Coverage and quality gates (CI)
- Line coverage ≥ 90% on `domain`, `application` and `handlers`, ≥ 80% overall (branch coverage reported).
- ruff, mypy (strict on the core), import-linter (layer contracts), gitleaks — all must pass.
- Tests for each required area: business logic, classification policy, extraction, handlers, integrations, invalid input, edge cases, unavailable content, errors, security, duplicates, background jobs. RV items map to these in their acceptance criteria.

## Feature report template (posted per backlog item)
```
### RV-XXX <title>
What / Why / Acceptance criteria
Tests written (files, count) — red run output (summary)
Implementation changes (files)
Test results (green run, coverage delta)
Architectural implications
Known limitations
```
