# ReelVault — System Specification

| | |
|---|---|
| Version | 0.1.0 (draft) |
| Status | **DRAFT. Awaiting owner approval.** Items marked ⚑ depend on the open decisions in `docs/phase0/DECISIONS.md`. |
| Last updated | 2026-12-02 |

This document is the **source of truth** for ReelVault. If an implementation contradicts it, development stops, the contradiction is explained, a resolution is proposed, and the owner approves it before the change is made. Every change to this document is recorded in §14.

Companion documents: `docs/ARCHITECTURE.md` (structure and diagrams), `docs/phase0/FEASIBILITY_AND_RISKS.md`, `docs/BACKLOG.md`, `docs/TESTING_STRATEGY.md`.

---

## 1. Purpose and scope

ReelVault is a self-hosted assistant. Users submit social media posts or other content, and ReelVault **retrieves → understands → organizes → acts**, then stores the result in a searchable personal library.

- **Initial channel:** Discord. **Initial source focus:** Instagram Reels and posts, plus direct uploads.
- **Non-goals for the MVP:** a web UI, Instagram DMs, TikTok, YouTube, Reddit, Telegram, Mealie or Vikunja integration, semantic search, price monitoring.

## 2. Glossary

| Term | Meaning |
|---|---|
| Submission | One request to process one piece of content. It has a lifecycle status. |
| ContentItem | The library entry produced from a submission. Owned by a user. |
| SourceReference | The canonical identity of external content (platform, external ID, canonical URL) or an uploaded file's hash |
| Fact | An extracted value with its provenance, evidence and confidence |
| Handler | Category-specific logic: validate, enrich, produce results, propose actions |
| Action | A registered, application-controlled operation that may have side effects |
| Port / Adapter | An interface the core defines, and its implementation for an external system |

## 3. Functional requirements

### FR-1 Ingestion
- **FR-1.1** The Discord bot monitors one configured inbox channel per configured guild. Messages elsewhere are ignored.
- **FR-1.2** Supported inputs: Instagram reel or post URLs (`/reel/`, `/reels/`, `/p/`, `/tv/`, with or without a username prefix); video attachments (mp4, mov, webm); image attachments (jpeg, png, webp); plain text; several supported URLs in one message, with **one submission per URL**.
- **FR-1.3** Text that accompanies a link or upload is stored as **user context** and passed to analysis, marked as untrusted user-provided input.
- **FR-1.4** Every channel adapter converts its input into a platform-agnostic `SubmissionRequest` (§6.1). The application layer never receives Discord objects.
- **FR-1.5** The bot acknowledges acceptance within 3 seconds (a reaction plus a short reply containing a reference number). Duplicates and rejections are acknowledged with a reason.
- **FR-1.6** Unsupported URLs are rejected with a list of what is supported. Non-allowlisted hosts are never fetched (§9.3).

### FR-2 Submission lifecycle
- **FR-2.1** Statuses: `RECEIVED, QUEUED, RETRIEVING, ANALYZING, ENRICHING, COMPLETED, NEEDS_REVIEW, FAILED`. Allowed transitions are those in `docs/ARCHITECTURE.md` §4. Any other transition is an error.
- **FR-2.2** Every transition is recorded as a status event (timestamp, from, to, reason code).
- **FR-2.3** `NEEDS_REVIEW` carries a **reason code**: `LOW_CONFIDENCE`, `AMBIGUOUS_MATCH`, `MEDIA_UNAVAILABLE_AWAITING_UPLOAD`, `CONFLICTING_INFORMATION`. ⚑D-03
- **FR-2.4** `FAILED` carries an error code (§8.2) and a user-safe message. Internal details go to the logs only.
- **FR-2.5** The user is notified on `COMPLETED`, `NEEDS_REVIEW` and `FAILED`. Intermediate statuses can be seen with `/status`.

### FR-3 Retrieval
- **FR-3.1** Retrieval runs a configurable **retriever chain**. The first retriever that succeeds wins. The MVP chain is: user attachment → yt-dlp (opt-in, ⚑D-01) → metadata-only.
- **FR-3.2** Retrieved data (when available): video, audio, images, caption, creator handle and name, hashtags, canonical URL, post timestamp, duration.
- **FR-3.3** If media is unavailable (private, deleted, login required, unsupported, extractor failure), the submission goes to `NEEDS_REVIEW/MEDIA_UNAVAILABLE_AWAITING_UPLOAD`. The user is told why in plain language and invited to reply with an upload, which resumes the **same** submission.
- **FR-3.4** Uploaded and retrieved files are validated (§9.4) before processing.

### FR-4 Media processing
- **FR-4.1** Extract audio as mono 16 kHz audio for transcription. Skip transcription if there is no audio stream or the audio is silent (below a configurable loudness threshold).
- **FR-4.2** Frame sampling: combine scene-change detection with uniform sampling, remove near-duplicates by perceptual hash, then cap at `MAX_FRAMES_PER_ANALYSIS` (default 8), downscaled to `FRAME_MAX_EDGE_PX` (default 768). Every frame's timestamp is kept as evidence.
- **FR-4.3** Media longer than `MAX_MEDIA_DURATION_S` (default 180) is rejected. Transcription covers at most `MAX_TRANSCRIPTION_S` (default 180).
- **FR-4.4** Temporary media is deleted after processing plus `MEDIA_RETENTION_HOURS` (default 24). A maintenance job removes anything older.

### FR-5 AI analysis
- **FR-5.1** Step 1, **general analysis**: one structured call with the frames, transcript, caption, hashtags, metadata and user context. It returns an `AnalysisResult` (§6.3).
- **FR-5.2** Visible text is read by the vision model from the sampled frames (no separate OCR engine in the MVP; ⚑D-06) and returned as `onScreenText` with frame timestamps.
- **FR-5.3** Step 2, **category extraction**: a handler may request a second structured call with its own schema (for example `RecipeExtraction` or `GameCandidates`). The model tier escalates when step-1 confidence is below `ESCALATION_THRESHOLD`.
- **FR-5.4** AI output that fails schema validation is retried once with the validation error included, then the submission fails with `ANALYSIS_INVALID_OUTPUT`.
- **FR-5.5** If the primary category's confidence is below `REVIEW_THRESHOLD` (default 0.60 ⚑D-14), the submission goes to `NEEDS_REVIEW/LOW_CONFIDENCE` with the top category suggestions offered as a select menu.
- **FR-5.6** The analysis is cached by input hash (media hash + prompt version + model), so a duplicate input never pays twice.

### FR-6 Classification and handlers
- **FR-6.1** Categories: `VIDEO_GAME, RECIPE, FUNNY_CONTENT, TRAVEL, PRODUCT, DIY_PROJECT, EDUCATIONAL, TECHNOLOGY, FITNESS, MUSIC, MOVIE_OR_TV, UNKNOWN`. Each item has one primary category and zero or more secondary categories.
- **FR-6.2** Handlers are registered in a `HandlerRegistry` by category. Categories without a dedicated handler use the **GenericHandler** (store the summary, tags and entities; route to the mapped channel, otherwise `#uncategorized`). Adding a category means adding an enum value, a handler and a registration, without changing the existing handlers.
- **FR-6.3** The primary category's handler always runs. Secondary handlers run when their confidence is at least `SECONDARY_HANDLER_THRESHOLD` (default 0.70). A failing secondary handler does not fail the submission.

### FR-7 Video game handler (MVP)
- **FR-7.1** Takes the game candidates from analysis (name plus evidence: caption, transcript, on-screen text, visual).
- **FR-7.2** Verification: Steam store search with `cc=CA`, then normalized title matching. With **exactly one strong match** (similarity ≥ 0.90 and no other candidate within 0.05), fetch app details and mark the identity `VERIFIED`.
- **FR-7.3** With **several plausible matches**, go to `NEEDS_REVIEW/AMBIGUOUS_MATCH` and offer up to 5 candidates as a select menu. With **no match**, the identity stays `INFERRED` and is labelled "Not found on Steam".
- **FR-7.4** Retrieved details when available: title, app ID, store URL (**built from the app ID**, never taken from AI output), short description, CAD price, discount percentage, release date and "coming soon" flag, developers, publishers, genres, multiplayer categories, platforms, Steam Deck compatibility (optional, may be unknown), header image.
- **FR-7.5** Steam data is cached for `STEAM_CACHE_TTL_H` (default 12) and requests are limited to 1 per second.
- **FR-7.6** Buttons: Open on Steam (wishlist there) ⚑D-07, Save to library, Not this game (opens correction or candidate selection), Ignore.
- **FR-7.7** No Steam credentials are stored and no Steam account is automated.

### FR-8 Recipe handler (MVP)
- **FR-8.1** Extracts: name, description, ingredients (name, quantity, unit, preparation note), prep, cook and total time, servings, temperatures (value plus unit), equipment, ordered steps, substitutions, source URL, creator.
- **FR-8.2** Every quantity, time, temperature and serving count is a `Fact`. Values not stated in the content are **left empty** (`UNKNOWN`), never estimated, unless clearly labelled as an AI suggestion (`INFERRED`) in a separate "suggestions" section.
- **FR-8.3** Ingredients only *suggested* by the AI (not seen or heard in the content) are listed separately as suggestions.
- **FR-8.4** The embed lists unknown fields explicitly (for example "Quantities not stated in the video").
- **FR-8.5** Buttons: View full recipe, Copy ingredients (sent to the user only, as plain text), Save, Original post, Correct (a modal that edits a field and records a `UserCorrection`). A grocery list for a single recipe is MVP; across several recipes is Phase 3.

### FR-9 Funny content handler (MVP)
- **FR-9.1** Stores the URL, a 1–2 sentence description, creator, tags, format (video, image, text) and submission date. No step-2 extraction call.
- **FR-9.2** Can be found by keyword search in the MVP (FR-11.2), and by natural-language search in Phase 3.

### FR-10 Other handlers (later phases)
Travel (FR-10.1), Product (FR-10.2) and DIY (FR-10.3) follow the original requirements §11–13: location and product identification marked `INFERRED` until verified, map and product links only from verified sources, and CAD pricing preferred. They are specified in detail before their phase starts.

### FR-11 Library
- **FR-11.1** Every `COMPLETED` or `NEEDS_REVIEW` submission produces a ContentItem owned by the submitter. Libraries are **per user** ⚑D-08.
- **FR-11.2** MVP: list recent items, filter by category, keyword full-text search over title, summary, tags, transcript and caption (Postgres `tsvector`), delete an item (removes derived data and media), reprocess an item.
- **FR-11.3** Phase 2–3: collections, manual recategorization, export (JSON), semantic search with pgvector, natural-language questions.

### FR-12 Deduplication
- **FR-12.1** Dedup key per user: `SourceReference` (platform + external ID, for example an Instagram shortcode) for URLs, and the SHA-256 of file contents for uploads.
- **FR-12.2** A duplicate submission does not reprocess. It replies with a link to the existing item and offers "Reprocess".
- **FR-12.3** If the existing item is still being processed, the duplicate is attached to it and no new job starts.

### FR-13 Actions
- **FR-13.1** Actions are code-registered in an `ActionRegistry` with a type, description, `has_side_effects` flag, required permission and parameter schema.
- **FR-13.2** AI-suggested actions are mapped to registered action types. Unknown suggestions are dropped and logged.
- **FR-13.3** Actions with external side effects run only on an explicit user click or an enabled automation rule (Phase 4). MVP actions are internal only: `SAVE_TO_LIBRARY`, `IGNORE`, `MARK_INCORRECT`, `SELECT_CANDIDATE`, `CORRECT_FIELD`, `GENERATE_GROCERY_LIST`. Link buttons are navigation, not actions.
- **FR-13.4** Every action execution is recorded (who, when, parameters, result, idempotency key).

### FR-14 Discord UX
- **FR-14.1** Results are posted to the channel mapped to the primary category (configured mapping, default `#uncategorized`), with a link back to the original inbox message.
- **FR-14.2** MVP slash commands: `/status [ref]`, `/retry <ref>`, `/recent [category]`, `/search <query>`, `/delete <ref>`, `/help`. Later: `/saved`, `/games`, `/recipes`, `/correct`, `/submit`.
- **FR-14.3** Messages contain no stack traces, internal IDs beyond the short reference, or provider names unless relevant.
- **FR-14.4** Buttons keep working after a bot restart (persistent views).

### FR-15 Corrections
- **FR-15.1** The user can change the category, the game selection and recipe fields. A correction sets that field's provenance to `USER_PROVIDED`, is recorded as a `UserCorrection`, and is never overwritten by reprocessing.

## 4. Business rules

| ID | Rule |
|---|---|
| BR-1 | Information is never presented as confirmed unless its provenance is `EXPLICIT`, `VERIFIED` or `USER_PROVIDED`. |
| BR-2 | `INFERRED` values are visibly labelled ("AI guess", "Not stated") everywhere they are shown. |
| BR-3 | A confidence score is never treated as proof. Only external verification or explicit content upgrades provenance. |
| BR-4 | Recipe quantities, temperatures and times are never invented (FR-8.2). |
| BR-5 | External URLs shown to users are built from verified identifiers or come from the original submission, never copied from AI output. |
| BR-6 | Content (captions, transcripts, on-screen text, user context) is untrusted data and can never change instructions, permissions or the set of actions. |
| BR-7 | A paid AI call is made only after the budget check passes (§9.7). |
| BR-8 | Only allowlisted users can submit, and only in configured channels. |
| BR-9 | User corrections take precedence over AI output and survive reprocessing. |
| BR-10 | A duplicate submission never triggers paid processing unless the user explicitly asks to reprocess. |

## 5. Data model (relational)

All tables have `id` (UUID v7, time-ordered), `created_at` and `updated_at` (UTC). JSONB is used only where marked, for flexible provider payloads.

| Table | Key fields | Notes |
|---|---|---|
| `users` | display_name, is_active, role (`OWNER`/`MEMBER`) | |
| `user_identities` | user_id, provider (`DISCORD`, …), external_id | unique(provider, external_id). Decouples users from Discord. |
| `source_references` | platform (`INSTAGRAM`, `UPLOAD`, `TEXT`, …), external_id, canonical_url, content_sha256 | unique(platform, external_id) |
| `submissions` | user_id, channel (`DISCORD`…), channel_message_ref, source_reference_id, user_context, status, status_reason, error_code, short_ref, content_item_id | index(user_id, status) |
| `submission_status_events` | submission_id, from_status, to_status, reason, at | append-only |
| `processing_jobs` | submission_id, stage, attempt, status, queue_job_id, started_at, finished_at, error_code | stage checkpoints |
| `content_items` | user_id, source_reference_id, title, summary, primary_category, content_format, creator_handle, search_vector (tsvector), embedding (vector, Phase 3) | unique(user_id, source_reference_id) |
| `source_metadata` | content_item_id, caption, hashtags (text[]), creator_name, posted_at, duration_s, raw (JSONB) | |
| `transcripts` | content_item_id, text, language, provider, model, segments (JSONB) | |
| `media_assets` | content_item_id, kind, storage_key, sha256, bytes, mime, duration_s, expires_at | storage_key is relative and validated |
| `analysis_runs` | content_item_id, step (`GENERAL`, `CATEGORY:<x>`), provider, model, prompt_version, input_hash, output (JSONB, validated), confidence, cost_usd | immutable |
| `category_assignments` | content_item_id, category, is_primary, confidence, origin (`AI`/`USER`) | |
| `tags`, `content_tags` | name (normalized), origin | |
| `entities`, `content_entities` | type, name, normalized_name; provenance, evidence | |
| `external_references` | content_item_id, service (`STEAM`, …), external_id, url, payload (JSONB), fetched_at | |
| `game_records` | content_item_id, steam_app_id, title, identity_provenance, price_cad_cents, discount_pct, release_date_text, is_released, deck_compat, snapshot_at | |
| `game_candidates` | game_record_id, steam_app_id, title, score, rank | |
| `recipes` | content_item_id, name, description, servings, prep_min, cook_min, total_min (each value with a `*_provenance` column), equipment (text[]) | |
| `recipe_ingredients` | recipe_id, position, name, quantity (numeric, null), unit, note, provenance, is_suggestion | |
| `recipe_steps` | recipe_id, position, text, temperature_value, temperature_unit, provenance | |
| `action_requests` | content_item_id, user_id, action_type, params (JSONB), status, idempotency_key, result | unique(idempotency_key) |
| `user_corrections` | content_item_id, user_id, field_path, old_value, new_value | |
| `collections`, `collection_items` | Phase 3 | |
| `usage_records` | submission_id, provider, model, operation, input_units, output_units, cost_usd, at | used by the budget ledger |
| `notifications` | submission_id, kind, payload (JSONB), created_at, delivered_at, attempts | outbox |

## 6. Integration contracts

### 6.1 SubmissionRequest (channel → core)
```python
class SubmissionRequest(BaseModel):
    channel: Channel                  # DISCORD, …
    channel_user_id: str
    channel_message_ref: str          # opaque, used to reply
    text: str | None                  # max 4000 chars
    urls: list[HttpUrl]               # already extracted
    attachments: list[AttachmentRef]  # name, declared mime, size, fetch handle
```
`SubmitContent.execute(request) -> list[SubmissionOutcome]`, where each outcome is `Accepted(ref) | Duplicate(ref, item_ref) | Rejected(reason_code, user_message)`.

### 6.2 Ports (application layer, `typing.Protocol`)
| Port | Contract |
|---|---|
| `MediaRetriever` | `supports(source) -> bool`; `retrieve(source, workdir) -> RetrievedMedia`; raises `MediaUnavailable(reason)` |
| `MediaProcessor` | `probe(path)`, `extract_audio(path)`, `sample_frames(path, policy) -> list[Frame]` |
| `Transcriber` | `transcribe(audio_path, max_seconds) -> Transcript` (+ usage) |
| `ContentAnalyzer` | `analyze(AnalysisInput, schema: type[T], tier) -> (T, Usage)` |
| `Embedder` | Phase 3 |
| `GameCatalog` | `search(term) -> list[GameSearchHit]`; `details(app_id) -> GameDetails`; `deck_compat(app_id) -> DeckCompat` |
| `NotificationSink` | `enqueue(notification)` (outbox write) |
| `BudgetLedger` | `reserve(estimate) -> Reservation`; `commit(reservation, actual)`; raises `BudgetExceeded` |
| `RateLimiter` | `check(key, limit, window)` |
| `BlobStore` | `workdir(submission_id)`, `put`, `delete_expired(now)` |
| `Clock`, `IdGenerator` | injectable for deterministic tests |

### 6.3 AnalysisResult (AI → core, step 1)
```jsonc
{
  "primaryCategory": "VIDEO_GAME",            // enum
  "secondaryCategories": [{"category": "TECHNOLOGY", "confidence": 0.4}],
  "confidence": 0.96,                          // 0..1
  "title": "Satisfactory",                     // ≤ 120 chars
  "summary": "…",                              // ≤ 600 chars
  "tags": ["automation"],                      // ≤ 15, normalized lowercase
  "entities": [{"type": "VIDEO_GAME", "name": "Satisfactory",
                "evidence": [{"source": "ON_SCREEN_TEXT", "excerpt": "SATISFACTORY", "frameTs": 3.2}]}],
  "onScreenText": [{"text": "…", "frameTs": 3.2}],
  "suggestedActions": ["FIND_STEAM_PAGE", "SAVE_TO_LIBRARY"],   // closed enum
  "uncertainties": ["Game name only shown briefly"],
  "contentFormat": "VIDEO"
}
```
Evidence `source` ∈ `CAPTION, TRANSCRIPT, ON_SCREEN_TEXT, VISUAL, METADATA, USER_CONTEXT`. Unknown enum values fail validation (FR-5.4). The Pydantic models use snake_case with camelCase aliases.

### 6.4 External services
| Service | Endpoint(s) | Status | Limits and handling |
|---|---|---|---|
| Discord | Gateway + REST via discord.py | Official | Message Content intent enabled |
| OpenAI | Responses/Chat API with JSON schema; audio transcriptions | Official | Retry on 429/5xx with exponential backoff (3 attempts) |
| Steam store | `/api/storesearch`, `/api/appdetails?cc=ca`, deck compatibility report | **Unofficial** | 1 req/s, 12 h cache, tolerant parsing |
| Instagram | via yt-dlp (opt-in) | **Unofficial, ToS risk** | Low rate, cookie file read-only mount, pinned version |

## 7. Architecture
See `docs/ARCHITECTURE.md`. Normative points:
- **AR-1** `domain` imports nothing outside the standard library and Pydantic. `application` imports only `domain`. Enforced by import-linter in CI.
- **AR-2** Processes: `bot`, `worker`, `api`, `postgres`, `redis`. All long work runs in `worker`.
- **AR-3** The worker reaches users through the notification outbox only.
- **AR-4** All dependency wiring is in `bootstrap.py`.
- **AR-5** Python 3.12, SQLAlchemy 2.x, Alembic, Pydantic v2, RQ, httpx, discord.py 2.x, FastAPI.

## 8. Non-functional requirements

### 8.1 Performance and capacity
- Acknowledgement in under 3 s. End-to-end for a 60 s reel in under 90 s (p50) when retrieval succeeds.
- Default worker concurrency 2 (`WORKER_CONCURRENCY`). The bot event loop is never blocked by more than 100 ms of work.

### 8.2 Reliability
- Retries: external calls use exponential backoff with jitter (base 2 s, max 3 attempts). The job as a whole retries up to 2 times for transient error codes only.
- Timeouts: retrieval 120 s, FFmpeg per operation 60 s, AI call 90 s, whole job 10 min.
- Error codes: `URL_NOT_SUPPORTED, MEDIA_UNAVAILABLE, MEDIA_INVALID, MEDIA_TOO_LARGE, MEDIA_TOO_LONG, RATE_LIMITED, BUDGET_EXCEEDED, ANALYSIS_INVALID_OUTPUT, PROVIDER_UNAVAILABLE, TIMEOUT, INTERNAL`. Each has a user message template.
- Recovery: on worker start, jobs stuck in a running stage longer than the job timeout are re-queued, resuming from their checkpoints.
- Health: `/health/live` and `/health/ready` (database and Redis). Docker health checks for every service.

### 8.3 Maintainability
- Type-checked (mypy strict on `domain` and `application`), linted (ruff), tested (§12). CI runs on every push.

### 8.4 Observability
- JSON structured logs with `submission_id`, `stage` and `user_id` (internal ID only). Secrets are redacted by a logging filter. AI usage and cost are recorded per submission.

## 9. Security requirements

- **9.1 Authorization:** users on an allowlist (Discord user IDs mapped to `users`); configured guild and channel IDs; role `OWNER` for admin commands. Default: deny.
- **9.2 Rate limits:** per user, 20 submissions per hour and 3 in flight (configurable). Rejected with `RATE_LIMITED`.
- **9.3 SSRF:**
  - Submitted URLs must be `https`, port 443, with the host in `SUPPORTED_SOURCE_HOSTS` (`instagram.com`, `www.instagram.com`, and later others). Userinfo is stripped; IDN and punycode are normalized.
  - The application's own fetches go through `SafeHttpClient`: resolve DNS → reject loopback, private, link-local (including `169.254.169.254`), CGNAT, multicast, reserved and IPv6 ULA ranges and IPv4-mapped forms → connect to the **resolved IP** (no second lookup) → follow redirects manually (max 5), re-validating every hop → enforce response size and time limits.
  - yt-dlp makes its own network requests. It runs in the worker with `--no-playlist` and a fixed format selection, only on already-validated allowlisted URLs. Deployment docs specify an **egress-restricted Docker network** (no route to LAN ranges) as defense in depth.
- **9.4 Uploads and media:** maximum bytes `MAX_UPLOAD_BYTES` (default 100 MB); magic-byte sniffing must match the allowed types; ffprobe must succeed with acceptable codecs, maximum resolution 4096×4096 and maximum duration; filenames are never used as paths (storage keys are generated); every path is resolved under the media root.
- **9.5 Command injection:** subprocesses are called with argument lists, never `shell=True`; user values are never placed in an argument position that could be read as an option.
- **9.6 SQL injection:** ORM and bound parameters only; no string-built SQL.
- **9.7 Cost abuse:** the budget ledger enforces `DAILY_AI_BUDGET_USD` (default 1.00), `MONTHLY_AI_BUDGET_USD` (default 15.00) and `PER_SUBMISSION_MAX_USD` (default 0.10). Estimates are reserved before each call; over budget means `BUDGET_EXCEEDED`.
- **9.8 Prompt injection:** content goes inside delimited data blocks with a system instruction that it is data; the model is given no tools or functions; output is strictly schema-validated; actions come from a closed enum; no fetch of AI-provided URLs (BR-5, BR-6).
- **9.9 Secrets:** environment or Docker secrets only, loaded as `SecretStr`; `.env` is git-ignored; secret scanning in CI (gitleaks).
- **9.10 Least privilege:** containers run as non-root with read-only root filesystems where practical; Postgres and Redis are not published to the host; Redis requires a password; the database user has no superuser rights; the Discord bot requests only the permissions it needs.
- **9.11 Error handling:** user-facing messages come from error-code templates; exceptions are logged with context but without secrets or raw media content.
- **9.12 Data retention:** temporary media per FR-4.4; transcripts and analyses kept until the item is deleted; `/delete` removes the item and its derived rows.

## 10. Configuration (all via environment, validated at startup)
`DISCORD_BOT_TOKEN`, `DISCORD_GUILD_IDS`, `DISCORD_INBOX_CHANNEL_ID`, `DISCORD_CATEGORY_CHANNELS` (JSON map), `ALLOWED_DISCORD_USER_IDS`, `DATABASE_URL`, `REDIS_URL`, `OPENAI_API_KEY`, `AI_MODEL_FAST`, `AI_MODEL_STRONG`, `AI_TRANSCRIBE_MODEL`, `REVIEW_THRESHOLD`, `ESCALATION_THRESHOLD`, `SECONDARY_HANDLER_THRESHOLD`, `MAX_FRAMES_PER_ANALYSIS`, `FRAME_MAX_EDGE_PX`, `MAX_MEDIA_DURATION_S`, `MAX_TRANSCRIPTION_S`, `MAX_UPLOAD_BYTES`, `MEDIA_ROOT`, `MEDIA_RETENTION_HOURS`, `DAILY_AI_BUDGET_USD`, `MONTHLY_AI_BUDGET_USD`, `PER_SUBMISSION_MAX_USD`, `USER_SUBMISSIONS_PER_HOUR`, `USER_MAX_IN_FLIGHT`, `WORKER_CONCURRENCY`, `RETRIEVER_CHAIN`, `YTDLP_ENABLED`, `YTDLP_COOKIE_FILE`, `STEAM_CACHE_TTL_H`, `LOG_LEVEL`. Startup fails with a clear message if a required value is missing or invalid.

## 11. Deployment
Docker Compose with services `postgres` (pgvector image), `redis`, `migrate` (one-shot Alembic), `bot`, `worker`, `api`. Named volumes for the database, Redis and media. Restart policy `unless-stopped`. Health checks on all services. Non-root UID. No public ports; the API binds to `127.0.0.1` or a LAN address by default. Backup and restore with `pg_dump`/`pg_restore` scripts documented in `docs/OPERATIONS.md` (delivered with RV-015).

## 12. Testing
See `docs/TESTING_STRATEGY.md`. Normative points: strict red-green-refactor; no network in unit tests (enforced); paid APIs are mocked; tests that call live services are opt-in (`-m live`) and never run in CI.

## 13. Known limitations
- **L-1** No supported official API retrieves third-party Instagram media. Automatic retrieval is best effort and may stop working at any time (FEASIBILITY §1).
- **L-2** Discord's upload size limit may block the manual fallback for longer or high-resolution videos.
- **L-3** Steam integration uses unofficial endpoints that may change.
- **L-4** Game identification from gameplay alone is unreliable without text or speech cues.
- **L-5** AI output may still be wrong. Provenance labels and review flows reduce harm but cannot eliminate it.
- **L-6** Discord link buttons cannot add a game to a Steam wishlist directly.

## 14. Change log
| Version | Date | Change | Approved |
|---|---|---|---|
| 0.1.0 | 2026-12-02 | Initial draft from the project brief and Phase 0 findings | pending |
