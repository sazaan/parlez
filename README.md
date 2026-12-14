> **Project documentation:** See [Allo — Project Overview](docs/PROJECT_OVERVIEW.md)
> for the current product scope, Canadian immigration research, architecture,
> AI-provider comparison, pricing analysis, and roadmap. A formatted, printable
> version is available in [docs/PROJECT_OVERVIEW.html](docs/PROJECT_OVERVIEW.html).
> The older setup guide below contains historical product descriptions; the
> overview distinguishes implemented features from proposed functionality.

# Learning Chatbot - Powered by NVIDIA NIM

Allo is a self-study French-learning app for text-based tutoring and writing feedback. It defaults to NVIDIA NIM model `nvidia/nemotron-3.5-lightning-30b-a3b`; a same-origin admin console can switch the active provider and model among configured NVIDIA, Gemini, OpenRouter, and OpenCode Zen chat-completions endpoints.

## Features

- **Image Analysis** - JPG, PNG, GIF, WebP (understands visual content)
- **Video Analysis** - MP4, AVI, MOV, MKV, WebM (analyzes video content)
- **PDF Processing** - Extract and discuss document content
- **Text/Code Analysis** - Explain code, notes, articles
- **Text-based AI tutor** - Current chat and writing-correction requests send text to NVIDIA NIM; media input requires additional application support

## Quick Start

### Option 1: Docker (Recommended for local use)

```bash
# 1. Get API key from https://build.nvidia.com/
# 2. Edit .env with your key
nano .env

# 3. Run with Docker Compose
./run.sh
```

### Option 2: Local Installation

```bash
# 1. Get API key from https://build.nvidia.com/
# 2. Edit .env with your key
nano .env

# 3. Run local setup
./start-local.sh
```

### Option 3: Manual Docker

```bash
# Build and run with single command
./docker-run.sh
```

### Deploy to Vercel + Supabase + Redis (production)

See [VERCEL_DEPLOYMENT.md](VERCEL_DEPLOYMENT.md) for a complete, step-by-step guide.

## Setup

### 1. Get NVIDIA API Key

1. Go to https://build.nvidia.com/
2. Sign up or log in
3. Navigate to API Keys
4. Generate a new API key

### 2. Configure Environment

```bash
cp .env.example .env
nano .env
# Add your NVIDIA_API_KEY
```

### 3. Run the Application

```bash
# Docker (recommended)
./run.sh

# Or local
./start-local.sh
```

Server starts at `http://localhost:8000`

## Architecture

```
Frontend (HTML/JS)  →  Backend (FastAPI)  →  Active AI provider
                            ↓                 (default: NVIDIA Nemotron 3.5 Lightning)
                    Document Processing
                    - PDF extraction (PyPDF2)
                    - Image/Video base64 encoding
                    - Text parsing
```

## Current AI model

- **Default model ID**: `nvidia/nemotron-3.5-lightning-30b-a3b` ([NVIDIA Build](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b))
- **Model I/O**: text in, text out; the current Allo chat and writing-correction code sends text-only payloads
- **Bootstrap configuration**: `NVIDIA_MODEL` selects the NVIDIA default; the admin console can switch the active provider/model at runtime
- **Availability**: NVIDIA Build currently lists a free endpoint for this model; free-tier access and limits can change
- **Previous default**: `nvidia/nemotron-3-nano-30b-a3b` still has a partner endpoint, but its free endpoint is marked deprecated ([NVIDIA Build](https://build.nvidia.com/nvidia/nemotron-3-nano-30b-a3b))

Choosing a multimodal model ID does not itself add image, audio, or video support—the application must send those modalities in the request payload.

## Admin panel and provider management

The admin console is served by the same Allo backend at `/allo-admin` (override with `ADMIN_PATH` in `.env`). The path is not a security control; admin APIs require a dedicated username and bcrypt password, same-origin/CSRF-protected short-lived admin sessions, and optional authenticator-app MFA.

Run `./run.sh` from an interactive terminal to start Docker Compose. If `.env` does not exist, the script creates it from `.env.example`. On the first run—or whenever one of the three required admin settings is missing—it builds the app image and runs `scripts/generate_admin_credentials.py` inside that image. Setup asks only for an admin username and password; passwords must be at least 16 characters and no more than 72 UTF-8 bytes, and invalid or mismatched entries are re-prompted. A bcrypt hash and a separate session-signing key are generated into the ignored `.env` file, which is restricted to owner-only permissions. Sign in with username and password, then open the **Security** tab in the admin panel to enroll an authenticator app by QR code or manual key. MFA remains off until a code from that app is verified. Enabling, replacing, or disabling MFA requires the admin password (and the current authenticator code where applicable) and revokes all active admin sessions. TOTP secrets are encrypted in the configured database using a key derived from `ADMIN_SESSION_SECRET`; rotating that session secret while MFA is enabled requires server-side MFA recovery. Legacy `ADMIN_TOTP_SECRET` values are ignored and can be removed. If credential setup is cancelled or fails, `run.sh` reports the error and does not start Allo. Existing complete admin credentials are retained on later runs.

The admin **Users** tab displays the total registered learner count and a paginated account directory with names, usernames, email addresses, course levels, registration dates, and last-active dates. The API is admin-session protected and excludes password hashes and learner histories.

Add at least one provider key to `.env`: `NVIDIA_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, and/or `OPENCODE_ZEN_API_KEY`. The portal only permits selecting providers with a server-side key present; keys are never sent back to the browser. `OPENCODE_API_KEY` is also accepted as an alias. If no supported provider key is set, `run.sh` saves the admin credentials and then asks you to add a key before running it again. For manual setup outside Docker, install the app dependencies and run `python scripts/generate_admin_credentials.py --env-file .env`.

Set `COOKIE_SECURE=true` in production and serve the app over HTTPS. Then visit `https://your-host/allo-admin`. The portal tests a provider/model using a synthetic prompt before activation, keeps the ten most recent previous configurations, and can restore them without editing `.env`.

The selected provider/model and course publication flags are stored in the configured database. The `.env` file supplies secrets and bootstrap defaults; the web panel does not rewrite it. Provider endpoints are fixed in backend code rather than admin-editable URLs. Use database backups when operating the panel.

The course panel controls A2, B1, and B2 levels and individual modules. These levels are currently enabled as `published_unattested`: no reviewer name, qualification, or attestation is recorded for this owner-directed release. The app identifies the material as practice content, not CEFR/NCLC certification or an official test assessment. Publication controls are enforced at both the learner UI and course API.


## How It Works

1. **Upload a file** (image, video, PDF, or text)
2. **The configured AI provider/model processes** the text prompt through its chat-completions endpoint
3. **Ask questions** about the content - "Explain this", "Summarize", "What does X mean?"
4. **Get learning responses** - The chatbot provides educational explanations

## API Endpoints

- `POST /upload` - Upload a file and get analysis
- `POST /chat` - Send message with context
- `GET /history` - Get conversation history
- `DELETE /history` - Clear conversation history
- `GET /models` - Get model information

## Supported File Types

- **Images**: JPG, JPEG, PNG, GIF, WebP (omni-modal analysis)
- **Videos**: MP4, AVI, MOV, MKV, WebM (omni-modal analysis)
- **Documents**: PDF (text extraction + analysis)
- **Text**: TXT, MD, code files (direct analysis)

## Example Usage

1. Upload a math equation image → Ask "Solve this step by step"
2. Upload a lecture video → Ask "Summarize the key points"
3. Upload a textbook PDF → Ask "Explain this concept"
4. Upload code → Ask "What does this function do?"
5. Upload a scientific diagram → Ask "Describe the process shown"

## NVIDIA NIM vs OpenAI

| Feature | NVIDIA NIM | OpenAI |
|---------|-----------|--------|
| Model | Nemotron 3.5 Lightning (default) | GPT-4 Vision |
| Video in current Allo flow | Not sent by this app | API-dependent |
| Reasoning | Depends on selected model; no special reasoning budget is sent | Provider-dependent |
| Cost | Free tier available | Pay per token |
| Input modalities in current app | Text only | Text and image capabilities vary by API |

## Cost Considerations

- **NVIDIA NIM**: Free tier available, then pay-per-use
- **Typical session**: $0.05-0.20 (varies by usage)
- **Images**: ~$0.01-0.03 per analysis
- **Videos**: ~$0.05-0.15 per analysis
- **Text**: ~$0.01-0.05 per 1K tokens

Tip: Use the free tier for experimentation!

## Current model integration

- **Text chat completions**: The current app sends text-only messages to the active configured provider.
- **Model selection**: `NVIDIA_MODEL` is the NVIDIA fallback/default; the admin console can set the active provider/model at runtime.
- **Model-specific capabilities**: Reasoning and supported modalities depend on the selected endpoint; they are not enabled solely by changing the model ID.

## Limitations

- File size limit: 20MB per upload (NVIDIA NIM limit)
- PDF text extraction may not work for scanned documents
- No persistent storage - conversations reset on server restart
- Video processing may take longer for large files

## Docker Commands

```bash
# Start
docker compose up -d

# View logs
docker compose logs -f

# Stop
docker compose down

# Rebuild
docker compose build --no-cache
```

## Troubleshooting

### Common Issues

For Listen-button playback and microphone problems, see
[Voice troubleshooting](docs/VOICE_TROUBLESHOOTING.md).

1. **"NVIDIA API error: 401"**
   - Check your API key is valid
   - Ensure `.env` file has correct key

2. **"File too large"**
   - Maximum file size: 20MB
   - Compress files or extract portions

3. **"Could not extract text from PDF"**
   - PDF might be scanned (image-based)
   - Consider using image upload instead

4. **"Rate limit exceeded"**
   - Wait a few seconds and retry
   - Upgrade to paid tier for higher limits

5. **Docker issues**
   - Ensure Docker is running: `sudo systemctl start docker`
   - Check container status: `docker ps`

## Development

### Run in development mode

```bash
# Local development
./start-local.sh

# Or with Docker
docker compose up
```

### Docker data permissions

The container runs as a non-root `appuser`. Both Compose configurations run a
one-shot `data-init` service as root to give that user ownership of the bind-mounted
`./data` directory before the app starts. This fixes `sqlite3.OperationalError:
unable to open database file` caused by data created by older root-running
containers (or by Docker creating the host directory as root).

Use a current Docker Compose v2 release, then rebuild and start:

```bash
docker compose down
docker compose up --build -d
docker compose logs --tail=50 data-init chatbot
```

`data-init` exiting with code **0** is expected. Existing database contents are
preserved; do not delete `data/` or `allo.db` to resolve this error. Ownership of
`./data` on the host changes to the container user's numeric UID/GID, so host-side
file management may require `sudo`. Only the initializer runs as root; the app
continues to run as `appuser`.

The default database is `/app/data/allo.db` inside Docker. If you set
`DATABASE_URL` in `.env`, ensure it uses a valid **container** path with a writable
parent directory; this initializer only manages `/app/data`. For the default
SQLite database, omit `DATABASE_URL` or use
`DATABASE_URL=sqlite:////app/data/allo.db`.

**Resetting the database:** `./data` is a host **bind mount**, so
`docker compose down -v` removes named volumes but **keeps `./data/allo.db`**.
Accounts therefore survive that command. To start clean locally, run
`bash scripts/reset_local_db.sh RESET-DB` (it stops Compose and deletes the DB
and its WAL/SHM files). On EC2, remove the database on the host before
recreating the stack if you intend to wipe accounts.

The obsolete Compose `version` warning is removed. A missing Buildx/Bake warning
is separate from the SQLite crash; install Docker's Buildx plugin if needed.

### Run tests

```bash
python -m pytest tests/
```

### Rebuild the landing page (React/Vite/Tailwind)

The landing hero is a React 18 + Vite + Tailwind app in [`frontend/`](frontend/).
FastAPI serves only the committed static output — it never runs Node — so
regenerating the landing requires a local build:

```bash
cd frontend
npm install        # first time only (commits: package-lock.json)
npm run build      # tsc -b && vite build && node scripts/copy-build.mjs
cd ..
```

`npm run build` type-checks, bundles with Vite (output fixed to
`dist/landing.js` / `dist/landing.css`), then `scripts/copy-build.mjs` copies
and rewrites the result into the served files:

- `dist/index.html` → `static/landing.html` (asset URLs rewritten to
  `/static/landing.css?v=9` / `/static/landing.js?v=9`, placeholders filled)
- `dist/landing.css` → `static/landing.css`
- `dist/landing.js` → `static/landing.js`

Commit the three regenerated `static/landing.*` files in the same commit as the
`frontend/` source change; the build is deterministic, so an unchanged source
tree rebuilds byte-identical output. For live editing, use `npm run dev` in
`frontend/` and open the Vite dev server URL (the FastAPI app keeps serving the
last built static files). Landing tests:
`JWT_SECRET=... NVIDIA_API_KEY=dummy .venv312/bin/python -m pytest tests/test_allo_video_hero.py tests/test_landing.py tests/test_ui_refresh.py -q`.

## Observability

The admin console’s **Observability** tab shows recent sanitized events, request and AI-provider metrics, trace spans, initial SLO status, and active threshold alerts. Requests include a validated `X-Request-ID` / `X-Correlation-ID` response header and `X-Trace-ID`; JSON stdout logs and trace spans carry the same correlation and trace identifiers. Operational events include request completion/errors, authentication outcomes, rate limits, database probes, AI-provider calls/retries, TTS calls, admin audit actions, and alert transitions. Request bodies, learner prompts, passwords, tokens, email addresses, and account identities are intentionally excluded.

For external monitoring, configure in `.env`:

```dotenv
LOG_LEVEL=INFO
OTEL_SERVICE_NAME=allo
OTEL_TRACE_SAMPLE_RATIO=1.0
OTEL_EXPORTER_OTLP_TRACES_ENDPOINT=http://otel-collector:4318/v1/traces
METRICS_ENABLED=true
METRICS_TOKEN=<at-least-32-random-characters>
```

The OTLP HTTP trace endpoint is optional; without it, spans are still available in the bounded admin-panel buffer. The Prometheus `/metrics` endpoint is disabled by default and requires `Authorization: Bearer <METRICS_TOKEN>` when enabled. Keep the token secret and restrict network access to the scraper. Prometheus alert rules for 5xx rate, API/AI latency, provider failures, database health, and authentication-failure bursts are in [`monitoring/prometheus-alerts.yml`](monitoring/prometheus-alerts.yml); connect those rules to your Prometheus/Alertmanager notification channel.

Initial panel SLOs are core API availability ≥99.5% over 24 hours, core API p95 latency ≤2 seconds over one hour, AI-provider success ≥99% over 24 hours, and AI-provider p95 latency ≤30 seconds over one hour. These are starting objectives, not measured guarantees. Panel samples are bounded and **process-local**, reset on restart, and are not shared across workers. Use Prometheus/OTLP storage for durable, multi-worker SLOs and production alerts. The current SQLite deployment is intended to run as a single app process; do not interpret the local panel as a long-term monitoring backend.

## License

MIT License. See [`LICENSE`](./LICENSE) (or add a `LICENSE` file with your chosen terms before public release).
