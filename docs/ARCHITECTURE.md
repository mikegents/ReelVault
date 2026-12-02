# ReelVault — Architecture

Status: **proposed** (Phase 0). The normative rules are in `SYSTEM_SPECIFICATION.md`; this document explains the structure and the reasoning behind it.

## 1. Style: modular monolith, ports and adapters

- **One codebase, several processes.** The same Python package runs as the Discord bot, the worker and the API. Each process is a different entry point that composes the same application services.
- **Hexagonal layering.** `domain` (pure business rules) ← `application` (use cases and **ports**, which are `typing.Protocol` interfaces) ← adapters (`integrations`, `persistence`, `infrastructure`, `ingestion/discord`). Dependencies point inward only, and an import-linter check in CI enforces it.
- **Why not microservices:** one user on a homelab gains nothing from network boundaries and pays for them in operational cost. The module boundaries and ports keep a later split possible. The retriever, for example, could become its own service with its own network policy.
- **Why ports for everything external:** Instagram, Steam and AI providers are unreliable or replaceable. Ports let unit tests use in-memory fakes, so no network calls and no API credits are spent in tests.

## 2. System context and containers

```mermaid
flowchart LR
    user([User on Discord])
    subgraph homelab["Homelab — Docker Compose"]
        bot["bot<br/>discord.py gateway client<br/>ingestion + notification delivery"]
        worker["worker (RQ)<br/>pipeline: retrieve → media → analyze → handle"]
        api["api (FastAPI)<br/>health, read-only, LAN only"]
        pg[("PostgreSQL + pgvector")]
        redis[("Redis<br/>job queue, rate limits")]
        media[/"media volume<br/>temporary files, retention"/]
    end
    discord[(Discord API)]
    ig[(Instagram / CDN)]
    ai[(AI provider<br/>OpenAI first)]
    steam[(Steam store)]

    user <--> discord
    bot <-- "outbound gateway + REST" --> discord
    bot --> pg
    bot -- enqueue --> redis
    worker -- dequeue --> redis
    worker --> pg
    worker --> media
    worker -- "egress-restricted" --> ig
    worker --> ai
    worker --> steam
    api --> pg
    api --> redis
```

No inbound internet ports. The API is published only on a LAN or `127.0.0.1` binding.

## 3. Processing pipeline

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant B as bot (ingestion adapter)
    participant S as SubmitContent use case
    participant Q as Redis/RQ
    participant W as worker: ProcessSubmission
    participant R as MediaRetriever chain
    participant M as MediaProcessor (FFmpeg)
    participant T as Transcriber
    participant A as ContentAnalyzer
    participant H as Handler registry
    participant O as Outbox (DB)

    U->>B: message in #inbox (link / upload / text)
    B->>S: SubmissionRequest (platform-agnostic)
    S->>S: authorize, rate-limit, validate URL, dedupe
    S->>Q: enqueue(submission_id)  [status QUEUED]
    S-->>B: Accepted(submission_id) / Duplicate / Rejected
    B-->>U: acknowledgement (reaction + short reply)
    Q->>W: process(submission_id)
    W->>R: retrieve  [RETRIEVING]
    R-->>W: media + source metadata | Unavailable
    W->>M: extract audio, sample frames, dedupe
    W->>T: transcribe (budget checked)
    W->>A: analyze(frames, transcript, caption, metadata)  [ANALYZING]
    A-->>W: AnalysisResult (schema-validated)
    W->>H: handle(primary + secondary categories)  [ENRICHING]
    H-->>W: HandlerResult (facts with provenance, actions)
    W->>O: write notification  [COMPLETED / NEEDS_REVIEW / FAILED]
    B->>O: poll outbox
    B-->>U: embed + buttons in category channel
```

Each stage writes a checkpoint, so a retried job resumes from the last completed stage instead of paying for the AI call again.

## 4. Submission state machine

```mermaid
stateDiagram-v2
    [*] --> RECEIVED
    RECEIVED --> QUEUED
    QUEUED --> RETRIEVING
    RETRIEVING --> ANALYZING
    ANALYZING --> ENRICHING
    ENRICHING --> COMPLETED
    ENRICHING --> NEEDS_REVIEW
    ANALYZING --> NEEDS_REVIEW
    RETRIEVING --> NEEDS_REVIEW : media unavailable (awaiting upload)
    RECEIVED --> FAILED
    QUEUED --> FAILED
    RETRIEVING --> FAILED
    ANALYZING --> FAILED
    ENRICHING --> FAILED
    FAILED --> QUEUED : retry
    NEEDS_REVIEW --> QUEUED : reprocess / media supplied
    NEEDS_REVIEW --> COMPLETED : user resolves
    COMPLETED --> QUEUED : explicit reprocess
```

Transitions are enforced in the domain (`Submission.transition_to`). Any other transition raises `InvalidStatusTransition`.

## 5. Domain model

```mermaid
erDiagram
    USER ||--o{ USER_IDENTITY : "has"
    USER ||--o{ SUBMISSION : "makes"
    SUBMISSION }o--o| SOURCE_REFERENCE : "points to"
    SUBMISSION ||--o{ STATUS_EVENT : "history"
    SUBMISSION ||--o{ PROCESSING_JOB : "runs"
    SUBMISSION |o--o| CONTENT_ITEM : "produces"
    USER ||--o{ CONTENT_ITEM : "owns"
    CONTENT_ITEM }o--|| SOURCE_REFERENCE : "of"
    CONTENT_ITEM ||--o{ MEDIA_ASSET : "temp files"
    CONTENT_ITEM ||--o| SOURCE_METADATA : "caption, creator, hashtags"
    CONTENT_ITEM ||--o{ TRANSCRIPT : ""
    CONTENT_ITEM ||--o{ ANALYSIS_RUN : "versioned AI output"
    CONTENT_ITEM ||--o{ CATEGORY_ASSIGNMENT : ""
    CONTENT_ITEM }o--o{ TAG : "content_tag"
    CONTENT_ITEM }o--o{ ENTITY : "content_entity"
    CONTENT_ITEM ||--o{ EXTERNAL_REFERENCE : "steam app, map, product page"
    CONTENT_ITEM ||--o| GAME_RECORD : ""
    GAME_RECORD ||--o{ GAME_CANDIDATE : "when ambiguous"
    CONTENT_ITEM ||--o| RECIPE : ""
    RECIPE ||--o{ RECIPE_INGREDIENT : ""
    RECIPE ||--o{ RECIPE_STEP : ""
    CONTENT_ITEM ||--o{ ACTION_REQUEST : ""
    CONTENT_ITEM ||--o{ USER_CORRECTION : ""
    USER ||--o{ COLLECTION : ""
    COLLECTION }o--o{ CONTENT_ITEM : "collection_item"
    SUBMISSION ||--o{ USAGE_RECORD : "AI cost"
    NOTIFICATION }o--|| SUBMISSION : "outbox"
```

Key domain concepts (full field lists are in the specification, §5):

- **Submission** is a *request* to process something and carries the lifecycle status. **ContentItem** is the resulting *library entry*. Several submissions of the same link resolve to one ContentItem per user.
- **SourceReference** holds the canonical identity of external content (`platform`, `external_id`, `canonical_url`) or the SHA-256 of an uploaded file. It is the basis for deduplication.
- **Fact[T]** is a value object for every extracted value: `value`, `provenance` (`EXPLICIT | VERIFIED | INFERRED | USER_PROVIDED | UNKNOWN`), `evidence` (source plus excerpt) and `confidence`. Recipe quantities, game identity, locations and similar values are stored as Facts, which makes "never present inferred data as confirmed" enforceable in code.
- **Category** is an enum, extensible by adding a value plus a handler registration.
- **AnalysisRun** is an immutable, versioned AI output (provider, model, prompt version, input hash, cost), so reprocessing never destroys history.

## 6. Module layout (refinement of the proposed tree)

```
ReelVault/
├── src/reelvault/
│   ├── domain/            # entities, value objects, state machine, Category, Fact, errors (no I/O)
│   ├── application/       # use cases (SubmitContent, ProcessSubmission, CorrectItem, …) + ports.py
│   ├── ingestion/         # SubmissionRequest model, URL canonicalization, source detection
│   │   └── discord/       # bot, views, slash commands, outbox delivery (adapter)
│   ├── media_processing/  # FFmpeg/ffprobe wrapper, frame sampling, dedupe, validation
│   ├── intelligence/      # analysis schemas, prompt templates, provider adapters (openai/…)
│   ├── handlers/          # registry + games/, recipes/, entertainment/, generic/
│   ├── actions/           # action registry, authorization policy (separate from handlers)
│   ├── integrations/      # instagram/ (yt-dlp retriever), steam/, later mealie/, vikunja/
│   ├── persistence/       # SQLAlchemy models, repositories, unit of work
│   ├── infrastructure/    # safe HTTP client, logging, rate limiter, budget ledger, clock, storage
│   ├── workers/           # RQ job entry points, scheduler/maintenance
│   ├── api/               # FastAPI app (health, read-only)
│   ├── configuration/     # pydantic-settings
│   └── bootstrap.py       # composition root: wires adapters to ports per process
├── tests/{unit,integration,contract,security,fixtures}/
├── evals/                 # labeled sample set for AI accuracy and cost (not run in CI)
├── migrations/            # Alembic
├── docker/                # Dockerfile(s), compose overrides
├── docs/
├── scripts/               # spikes, backup/restore
├── docker-compose.yml, .env.example, pyproject.toml
├── SYSTEM_SPECIFICATION.md, README.md
```

Changes from the original proposal, with reasons:
1. **`src/reelvault/`** instead of `app/`. A `src` layout stops tests from accidentally importing the working tree, and a unique package name avoids clashes with the generic `app` (D-04).
2. **`ingestion/discord/`** instead of `integrations/discord/`. Discord is an *input and output channel*, not an enrichment integration. Keeping it with ingestion makes it clear the core does not depend on it.
3. **A separate `actions/` module.** Classification and actions stay separate concerns (spec §16). Handlers *propose* actions, and the action registry and policy *authorize and execute* them.
4. **`bootstrap.py` composition root.** All dependency injection happens in one place, with no framework.
5. **`evals/`** for AI quality measurement, kept apart from deterministic tests.

## 7. Key architectural decisions (ADR summary)

| ADR | Decision | Reason |
|---|---|---|
| A1 | Modular monolith, hexagonal ports | Simple to run, testable, can be split later |
| A2 | Processes: bot, worker, api, plus postgres and redis | Long media work never blocks the gateway client |
| A3 | Worker results reach Discord through a **DB outbox** that the bot polls | Worker has no Discord dependency; delivery survives bot restarts; exactly-once with a `delivered_at` marker |
| A4 | One orchestrated RQ job per submission with persisted **stage checkpoints** | Idempotent retries that don't repeat paid AI calls; simpler than chaining jobs |
| A5 | **Two-step AI analysis**: (1) classify and summarize everything with a cheap model; (2) category-specific extraction (recipe, game candidates) using the handler's schema, with escalation to a stronger model on low confidence | Cost control; handlers own their schemas, so categories plug in |
| A6 | Separate ports: `Transcriber`, `ContentAnalyzer`, `Embedder`, `MediaRetriever`, `GameCatalog`, `NotificationSink`, `Clock`, `BlobStore` | Provider independence per capability |
| A7 | AI output is **data only**: Pydantic-validated, actions from a closed enum, URLs rebuilt from verified IDs | Prompt-injection containment |
| A8 | `Fact[T]` provenance value object | Makes the accuracy rules enforceable and testable |
| A9 | SSRF-safe HTTP client for all outbound fetches, plus a host allowlist for submitted URLs | Defense in depth, including against redirects and DNS rebinding |
| A10 | Postgres full-text search in the MVP, pgvector later | Covers keyword search now; the schema is ready for embeddings |
