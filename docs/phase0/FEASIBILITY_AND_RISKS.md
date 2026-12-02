# Phase 0 — Feasibility and Risk Assessment

Date: 2026-12-02. Status: **for review**.

This document records what was checked against current external documentation, what remains unverified, and the risks that shape the architecture. Findings marked *unverified* must be confirmed by the spikes in `docs/BACKLOG.md` (RV-001, RV-002) before dependent work starts.

---

## 1. Instagram content retrieval (highest risk)

### 1.1 Official routes

| Route | What it gives | Usable for arbitrary reels the user did not post? |
|---|---|---|
| Instagram Graph API (Instagram API with Instagram/Facebook Login) | Media of **the authenticated professional account itself** | **No.** It cannot fetch other creators' reels. |
| Instagram Basic Display API | — | Retired by Meta in December 2024. |
| oEmbed / oEmbed Read | Embed HTML for a public post. Since late 2025 it no longer returns `thumbnail_url`, `author_name`, `author_url` ([Meta, Apr 2025](https://developers.facebook.com/blog/post/2025/04/08/oembed-updates/), [changelog](https://developers.facebook.com/docs/instagram-platform/changelog)). Requires app review. | **No media.** Useful only to confirm that a post exists and is public. |
| Instagram Messaging API (webhooks) | Documents shared reels arriving as `ig_reel` attachments with `title`, `url` and video id ([Meta docs](https://developers.facebook.com/docs/instagram-platform/webhooks/new)). Needs a professional account, a Live app, and app review for messaging permissions. | **Possibly**, if `url` is a fetchable media URL. One developer report shows reel shares arriving as `is_unsupported: true` ([thread](https://developers.facebook.com/community/threads/251833023990842/)). *Unverified.* Phase 4 item. |

**Conclusion:** no official, supported API lets a personal app download a third-party reel from its URL.

### 1.2 Unofficial route: yt-dlp

- yt-dlp has an Instagram extractor that is actively maintained but repeatedly breaks and gets fixed (for example the "Fix logged-in extraction" release notes, [yt-dlp releases](https://github.com/yt-dlp/yt-dlp/releases)).
- Community reports say it usually needs a **logged-in session cookie** and sometimes a browser-impersonation dependency ([Seal issue](https://github.com/JunkFood02/Seal/issues/2566)). This is community guidance, not official documentation.
- Instagram's terms prohibit automated collection without Meta's express permission and make no personal-use exception ([Instagram Help](https://help.instagram.com/581066165581870), [Meta Automated Data Collection terms](https://developers.facebook.com/documentation/development/terms-and-policies/automated-data-collection.md)).

**Consequences:**
1. Using yt-dlp against Instagram is a **terms-of-service risk the owner must explicitly accept**. Using a cookie from the user's main account risks that account being restricted.
2. Success rates will vary with IP reputation (a homelab residential IP will behave differently from this cloud container), so **feasibility must be measured on the homelab**, not here.
3. The extractor will break without warning, so retrieval must be isolated, versioned and replaceable, and yt-dlp must be easy to update independently of the app.

### 1.3 Recommendation

A **retriever chain** behind a `MediaRetriever` port:

1. **User-supplied media** (Discord attachment). Always available and always the fallback.
2. **yt-dlp retriever** (opt-in, disabled by default, needs a configured cookie file from a dedicated account). Best effort.
3. **Metadata-only fallback.** If media cannot be fetched, analyze the URL plus any text the user supplied, and ask for an upload.
4. (Phase 4) **Instagram DM retriever**, if the spike shows `ig_reel` URLs are fetchable.

This needs **decision D-01**. Spike **RV-001** measures the real success rate before dependent work.

---

## 2. Discord

- Reading message text in an inbox channel requires the **Message Content** privileged intent. Apps with fewer than 10,000 users can enable it in the Developer Portal without review ([Discord docs](https://docs.discord.com/developers/gateway/getting-started-with-privileged-intent-review)). **Feasible.**
- Slash commands, buttons, select menus and modals are all supported by discord.py 2.x.
- Link buttons accept only `http(s)` and Discord URLs. Steam has no public "add to wishlist" URL, so "Open Steam" and "Open Steam to wishlist" would point to the **same store page** (see D-07).
- **Upload size limit:** for users without Nitro, Discord's upload limit was 10 MB at last check (*verify*). A 60-second 1080p reel is often 10–25 MB. **This weakens manual upload as a fallback.** Mitigations: accept compressed or shorter clips, and add a LAN-only upload endpoint later (D-12).
- Bots receive no inbound connections; the gateway is outbound only. **No public ports are needed.**
- Persistent buttons must survive bot restarts. Use `custom_id`s that encode the item ID, plus persistent views registered at startup.

## 3. AI analysis

- **Transcription:** OpenAI lists `gpt-4o-mini-transcribe` at about $0.003/min and `gpt-4o-transcribe` at about $0.006/min ([OpenAI pricing](https://developers.openai.com/docs/pricing)). A 60-second reel costs under one cent to transcribe. Transcription models do not take images.
- **Vision plus structured output:** current multimodal models accept several images per request and support JSON-schema-constrained output. Cost is driven by frame count and resolution. With about 8 frames at reduced resolution, analysis should cost a few cents or less per reel (*estimate; RV-002 measures it*).
- **Identifying a game from gameplay footage alone is unreliable.** Accuracy depends heavily on captions, on-screen text, logos and spoken names. The design treats AI output as **candidates** and requires external verification (Steam) before anything is marked verified.
- **Provider independence:** transcription, multimodal analysis and embeddings are separate ports. Anthropic, for example, offers no transcription API, so a combined port would lock the app in.
- No GPU is needed with cloud providers.

## 4. Steam

- The store endpoints that provide CAD pricing are **unofficial and undocumented**: `store.steampowered.com/api/appdetails?appids=…&cc=ca` and `…/api/storesearch?term=…&cc=CA`. Community sources cite about 200 requests per 5 minutes per IP ([SteamDB](https://steamdb.info/blog/5)), and aggregators cite figures as low as 1 request per second. Treat **1 request per second** as the safe default, plus caching.
- Steam Deck compatibility is available from an undocumented endpoint, `store.steampowered.com/saleaction/ajaxgetdeckappcompatibilityreport?nAppID=…` ([GamingOnLinux](https://www.gamingonlinux.com/2023/07/valve-adds-ability-to-see-steam-deck-verification-in-desktop-steam/comment_id=247395)). It is optional and degrades gracefully.
- No Steam credentials are stored and no account automation is done. The user wishlists manually on the store page. **Feasible.**
- Risk: response shapes can change. Mitigations: an adapter behind a `GameCatalog` port, Pydantic parsing with tolerant optional fields, contract tests against recorded fixtures, and a 6–24 h cache.

## 5. Media processing

- FFmpeg handles audio extraction (`-vn`), scene-change sampling (`select='gt(scene,T)'`) and scaling. Duplicate frames can be removed with a perceptual difference hash computed with Pillow. **Feasible on CPU.**
- Risks: malicious or malformed media exploiting decoder bugs, and decompression bombs. Mitigations: validate with ffprobe before processing, cap size, duration and resolution, use subprocess with argument lists (never a shell), apply timeouts, run as a non-root container with resource limits, and keep FFmpeg patched.

---

## 6. Risk register

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | Instagram retrieval fails or breaks (login walls, extractor breakage, IP blocks) | **High** | High | Retriever chain, manual upload fallback, spike RV-001 on homelab, yt-dlp pinned but independently updatable |
| R2 | ToS violation and account restriction from yt-dlp with cookies | Medium | Medium | Opt-in only (D-01), dedicated throwaway account, low request rate |
| R3 | Manual upload blocked by Discord file-size limit | High | Medium | Document the limit, accept compressed clips, future LAN upload endpoint (D-12) |
| R4 | AI misidentifies content or fabricates details | High | High | Provenance on every extracted fact, external verification, confidence thresholds → NEEDS_REVIEW, user correction flows, an evaluation set (RV-002) |
| R5 | Prompt injection through captions, transcripts or on-screen text | Medium | Medium-High | Content treated as delimited data; model gets no tools; output schema validated; actions chosen from a closed registry; no URL from AI output is fetched directly |
| R6 | SSRF through submitted URLs, redirects or yt-dlp's own requests | Medium | High | Domain allowlist for submitted URLs, an SSRF-safe HTTP client (resolve-then-check, pinned IP, each redirect re-checked), retrieval worker on an egress-restricted network (§7 of the specification) |
| R7 | Unbounded AI spend (loops, abuse, large media) | Medium | Medium | Per-user rate limits, duration and frame caps, budget ledger checked **before** every paid call, daily and monthly caps |
| R8 | Unofficial Steam endpoints change or throttle | Medium | Low-Medium | Port and adapter, caching, contract fixtures, graceful "unverified" fallback |
| R9 | Malicious media files | Low | High | ffprobe validation, size, duration and resolution caps, sandboxed non-root worker, timeouts |
| R10 | Secrets leaked in logs or messages | Low | High | `SecretStr` settings, a log redaction filter, user-facing error codes instead of raw exceptions |
| R11 | Scope creep (40+ features across 4 phases) | High | Medium | Strict MVP (`docs/BACKLOG.md`), handler registry so categories are added independently |

## 7. Unclear or contradictory requirements found

1. **Phase ordering.** Phase 1 needs non-blocking processing, status updates and failure handling. Those require a job queue and persistent submission state, which the roadmap places in Phase 2. Phase 1 also fetches URLs, so SSRF protection cannot wait for Phase 2. → **D-02:** move persistence, workers, dedup and the security baseline into the MVP.
2. **"Official APIs and yt-dlp where permitted."** No official API retrieves third-party reels, and yt-dlp is not permitted by Instagram's terms. → **D-01.**
3. **"Open Steam" vs "Open Steam to wishlist."** Both buttons can only link to the same store page. → **D-07.**
4. **Retrieval failure status.** The status list has no state for "waiting for the user to upload media". → **D-03.**
5. **Multi-user scope.** "Authorized users" and the `Users` table imply several users, but it is unclear whether libraries are private or shared. → **D-08.**
6. **"Extract visible text."** This could mean a separate OCR engine (Tesseract adds a system dependency) or the vision model reading text from frames. → **D-06.**
7. **Backend API in the MVP.** Discord is the only interface, so the API has little to do at first. → **D-05:** keep it minimal (health and read-only), reachable on the LAN only.

Sources: linked inline above.
