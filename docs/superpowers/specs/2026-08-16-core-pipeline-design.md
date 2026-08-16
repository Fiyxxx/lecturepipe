# Core Pipeline Design (Sub-project A)

Date: 2026-08-16
Status: Approved for planning

## Goal

Turn a Panopto lecture recording (link only, download disabled) into a
concise-yet-detailed markdown notes file: structured, screenshot-illustrated,
timestamp-linked. CLI-first — no UI in this sub-project. Frontend dashboard
(sub-project B, separate spec) consumes this pipeline's output later.

## Scope decisions from brainstorming

- **Users:** single user, local machine, right now. Design modularly (plain
  data-in/data-out module interfaces, manifest.json instead of ad-hoc state)
  so a future hosted/multi-user version can wrap this without a rewrite.
- **Video acquisition:** paste a Panopto link, pipeline auto-downloads.
  Cookie handling via a semi-automated Playwright helper (see below) — not
  manual `cookies.txt` export, not stored credentials.
- **Transcription:** cloud Whisper API (OpenAI or Groq), not local
  faster-whisper. No local compute burden; costs per-minute, accepted
  tradeoff.
- **BYOK scope:** one BYOK LLM key used for both the synthesis step (turning
  keyframes+transcript into notes) and later chat-with-notes (sub-project B).
  No hardcoded API key/cost path anywhere in the app.
- **Notes granularity:** topic-grouped. A second LLM pass clusters
  consecutive keyframes belonging to the same topic/slide-sequence into one
  section, rather than one section per raw keyframe.
- **Test data:** synthetic fixtures only for CI (generated frames/video, no
  real Panopto link or live API calls). Real-lecture threshold tuning is a
  manual step you run yourself, whenever convenient, after the pipeline
  works end-to-end.

## Panopto acquisition — cookie method

Problem: Panopto's download button is disabled, but the video is still
served as an authenticated HLS/mp4 stream once you're logged in via your
institution's SSO. `yt-dlp` has a native Panopto extractor and can pull the
stream directly if given valid session cookies — the missing piece is
getting those cookies without storing your password or fighting MFA.

Options considered:
1. Read cookies live from your local browser (`yt-dlp
   --cookies-from-browser`) — zero setup, but ties every run to your own
   machine having a logged-in browser open. Doesn't survive moving to a
   hosted server later.
2. **Chosen: semi-automated Playwright cookie-refresh helper.** A script
   opens a real, visible browser window; you log in and complete
   SSO/MFA yourself; the script detects when the browser lands on a Panopto
   page and dumps the resulting session cookies to `cookies.txt` (Netscape
   format) automatically. No credentials are ever stored — only the
   resulting session cookie, same as manually exporting via a browser
   extension, minus the manual export step. Portable: `cookies.txt` is just
   a file, works the same on a future hosted server.
3. Storing your institution username/password and driving a fully headless
   SSO login — rejected. Breaks under MFA/Duo/Okta push (near-universal
   now), and unattended login attempts commonly trip identity-provider
   bot-detection, risking an account flag/lockout. Bigger secret to protect
   at rest for no real benefit over option 2.
4. Panopto's public API — rejected as inaccessible; requires an
   admin-provisioned API key for the institution's tenant, which a student
   / individual user won't have.

`cookies.txt` expires when your institution's SSO session times out
(institution-dependent, hours to days). When `yt-dlp` fails with an auth
error, the pipeline halts with a message telling you to re-run
`lecturepipe auth refresh` — no silent retry loop, no guessing.

## Architecture

Python package, stage-based. Each stage is a separate module with a plain
data-in/data-out interface (dict/dataclass), independently unit-testable,
and swappable later without touching downstream stages (e.g. swap the
acquisition module for a server-side variant when hosting).

```
lecturepipe/
  acquisition/
    cookie_helper.py   # Playwright: visible login -> cookies.txt
    download.py        # yt-dlp wrapper: panopto url + cookies.txt -> video.mp4
  audio/
    transcribe.py       # ffmpeg extract audio -> cloud Whisper API -> transcript.json
  visual/
    keyframes.py        # frame sampling + baseline-diff/settle-detect -> keyframes/*.png
    diff.py              # pHash diff, PiP masking
  align/
    align.py            # keyframes.json + transcript.json -> ordered aligned list
  synthesis/
    group.py            # text-only LLM pass: cluster keyframes into topics
    write.py             # per-topic LLM pass (images + transcript) -> notes.md
  config.py              # thresholds, BYOK key resolution, paths, .env loading
  pipeline.py             # orchestrator: runs stages in order, updates manifest.json
  cli.py                  # `lecturepipe run <url>`, `lecturepipe auth refresh`
```

Each run gets its own output directory:

```
runs/<run-id>/
  video.mp4
  audio.wav
  transcript.json
  keyframes/
    <timestamp>.png
    manifest.json        # [{timestamp, path}]
  manifest.json           # run-level: stage statuses, timestamps, errors
  notes.md                # final output
```

`manifest.json` is the only structured metadata (no DB yet) — deliberately,
so a future hosted backend can index these run directories into a real
database without changing the pipeline itself.

## Component details

**Acquisition:** `cookie_helper.py` launches Playwright non-headless, waits
for you to complete SSO/MFA, detects landing on a Panopto domain, writes
`cookies.txt`. `download.py` runs `yt-dlp --cookies cookies.txt
<panopto-url>` → `video.mp4`.

**Audio:** ffmpeg extracts `audio.wav`. Sent to cloud Whisper API (provider
configurable: OpenAI or Groq) → `transcript.json` with segment-level
timestamps.

**Visual:** ffmpeg samples frames at low fps (default ~1 per 2s,
configurable). Baseline-diff + settle-detect state machine:

```python
baseline = first_frame
dirty = False
stable_count = 0
prev = first_frame

for frame, ts in sampled_frames:
    d_baseline = phash_diff(mask(frame), mask(baseline))
    d_prev = phash_diff(mask(frame), mask(prev))
    if d_baseline > DIRTY_THRESHOLD:
        dirty = True
    if dirty:
        stable_count = stable_count + 1 if d_prev < SETTLE_THRESHOLD else 0
        if stable_count >= SETTLE_FRAMES:
            save_keyframe(frame, ts)
            baseline = frame
            dirty = False
            stable_count = 0
    prev = frame
```

Force a snapshot if `dirty` persists past ~20-30s without settling (embedded
video-clip edge case). Static PiP/webcam region is a hardcoded ROI in
config (single-user/local — no need for dynamic PiP detection; YAGNI).

**Align:** pure function, no I/O beyond reading the two manifests. For each
keyframe interval, pulls transcript segments whose midpoint falls in that
window. Output: ordered list of `{keyframe_path, timestamp, transcript_text}`.

**Synthesis:** two BYOK LLM passes (key/provider/model from config/env):
1. Topic-grouping pass — text-only call over the full aligned sequence
   (timestamps + transcript, no images) → topic boundaries (which keyframe
   indices belong together).
2. Writing pass — for each topic group, keyframe image(s) + transcript
   chunk sent to the LLM in one continuous conversation (preserves
   continuity across topics) → streams the final `notes.md`: headers,
   embedded screenshot references (relative paths into `keyframes/`),
   `[HH:MM:SS]` timestamp links.

## Error handling

- Every stage writes status (`pending`/`running`/`done`/`failed` + error
  message) into the run's `manifest.json`. The orchestrator checks this
  before running a stage, so a failed pipeline can be resumed from the
  failed stage (`--resume <run-id>`) instead of redoing everything —
  important since acquisition/transcription cost time and money.
- API failures (Whisper, LLM): retry once with backoff, then fail loud. No
  silent partial notes.
- BYOK key missing/invalid: validated at pipeline start, before any stage
  runs — fails fast instead of failing mid-run after you've already paid for
  transcription.

## Testing strategy

- **Unit tests (pytest):**
  - `visual/`: settle-detect state machine against synthetic frame
    sequences (solid-color slide swaps, simulated gradual whiteboard fill,
    static PiP region) — deterministic, no video or network needed.
  - `align/`: fixed keyframe + transcript manifests, assert correct
    windowing.
  - `synthesis/`: topic-grouping logic with the LLM call boundary mocked
    (inject fixed fake responses, assert grouping handles them correctly).
- **Integration test:** one synthetic short mp4 (generated via ffmpeg from
  static images, no real lecture needed) run through the full pipeline
  end-to-end, asserting `notes.md` is produced with the expected structure.
  LLM calls stubbed here too — CI stays free and deterministic.
- No automated e2e test against real Panopto or live cloud APIs (needs live
  cookies, costs money). That's a manual smoke test you run yourself before/
  after changes, against a real lecture link.

## CLI & config

```
lecturepipe run <panopto-url> [--out runs/] [--resume <run-id>]
lecturepipe auth refresh        # launches the cookie helper
```

```
# .env
LLM_PROVIDER=anthropic          # or openai
LLM_API_KEY=<byok, from env>
LLM_MODEL=claude-...            # configurable
WHISPER_PROVIDER=openai         # or groq
WHISPER_API_KEY=<byok>
PIP_MASK_ROI=x,y,w,h            # optional, per-layout
DIRTY_THRESHOLD / SETTLE_THRESHOLD / SETTLE_FRAMES   # tunable
```

## Out of scope (deferred to sub-project B or later)

- Frontend dashboard, auth, hosting, multi-user storage.
- Highlighting notes / chat-with-notes UI (BYOK key plumbing for chat is
  the same key/config mechanism, but the chat feature itself is sub-project
  B).
- Dynamic PiP region detection (hardcoded ROI is enough for single-user/
  local use).
- Real-lecture threshold tuning (manual step, post-build).
