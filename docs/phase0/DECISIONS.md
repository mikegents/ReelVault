# Decisions Requiring Owner Approval

Reply with the decision ID and your choice (for example "D-01: B, D-08: per-user"). Anything not answered is taken as **approve recommendation** only after you explicitly approve the plan as a whole.

| ID | Question | Options | Recommendation |
|---|---|---|---|
| **D-01** | How should Instagram media be retrieved? | **A.** Manual upload only (ToS-safe, more friction). **B.** yt-dlp opt-in using cookies from a *dedicated throwaway Instagram account*, manual upload as fallback. **C.** yt-dlp without cookies only (likely low success). | **B**, decided finally after spike RV-001. You accept the Instagram ToS risk for personal use; never use your main account's cookies. |
| **D-02** | Re-scope the MVP to include persistence, worker, status tracking, dedup, retries, cost tracking and the security baseline (originally Phase 2)? | Yes / No | **Yes.** Phase 1 cannot meet "non-blocking, status updates, failure handling, safe URL fetching" without them. |
| **D-03** | How to represent "retrieval failed, waiting for the user's upload"? | **A.** `NEEDS_REVIEW` + reason `MEDIA_UNAVAILABLE_AWAITING_UPLOAD` (keeps your 8 statuses). **B.** Add a ninth status `AWAITING_MEDIA`. | **A** |
| **D-04** | Package layout | `src/reelvault/` vs `app/` | **`src/reelvault/`** (see ARCHITECTURE §6) |
| **D-05** | Role of the FastAPI service in the MVP | Minimal (health and read-only endpoints, LAN or localhost only) / full CRUD API now | **Minimal.** It grows with the web UI and iOS Share Sheet in Phase 4. |
| **D-06** | On-screen text extraction | Vision model reads frames (no extra dependency) / Tesseract OCR as well | **Vision model** in the MVP; revisit if RV-002 shows misses. |
| **D-07** | Steam buttons: "Open Steam" and "Open Steam to wishlist" can only point to the same store page (Discord link buttons can't open `steam://`, and there is no wishlist URL) | One button "Open on Steam (wishlist there)" / two identical-target buttons | **One button.** |
| **D-08** | Library scope for multiple allowlisted users | Per-user private libraries / one shared household library | **Per-user**, with sharing through collections later. |
| **D-09** | Default limits | Max media 180 s; transcription 180 s; 8 frames at 768 px; 100 MB upload; 20 submissions per user per hour, 3 in flight; AI budget $1/day, $15/month, $0.10/submission | **Approve as defaults** (all configurable; RV-002 may tune them). |
| **D-10** | AI models | Fast tier for step 1, strong tier on escalation, `gpt-4o-mini-transcribe` for audio; exact model IDs set in config after RV-002 measures accuracy and cost | **Approve approach**; models are confirmed with numbers after RV-002. |
| **D-11** | Tooling | Python 3.12, `uv` for dependencies, ruff, mypy, pytest, import-linter, gitleaks | **Approve** |
| **D-12** | Discord upload limit (10 MB for non-Nitro at last check) blocks larger manual uploads | Accept for MVP and document / add a LAN-only upload endpoint in the MVP | **Accept for MVP**; LAN or Tailscale upload endpoint in Phase 4 together with the iOS Share Sheet. |
| **D-13** | How worker results reach Discord | DB outbox polled by the bot / worker calls the Discord REST API directly | **Outbox** (ADR A3) |
| **D-14** | Confidence thresholds | Review below 0.60; escalate model below 0.75; secondary handler at 0.70 or above | **Approve as defaults** |
| **D-15** | Git workflow | Commit directly to `main` / feature branch plus pull request per backlog item | **Branch + PR per item**: CI runs before merge, and each PR doubles as the feature report. You merge, or authorize me to merge once green. |
| **D-16** | Items you need to provide for the spikes | 20–30 Instagram URLs covering the RV-001 scenarios; 10–15 labeled reels for RV-002 (kept off git); OpenAI API key (for RV-002 only; set via the environment's secrets, never pasted in chat) | — |
