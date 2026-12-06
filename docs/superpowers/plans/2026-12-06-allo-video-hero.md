# Allo Video-Scrub Hero Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the landing hero with a React/TypeScript/Vite/Tailwind full-screen video-scrub hero for Allo and Pip, built into `static/landing.*` so FastAPI serves it unchanged, and restyle the lower sections to match.

**Architecture:** A Vite app in `frontend/` renders only the hero into `#root`. Its `index.html` template carries the static lower sections and footer verbatim so FastAPI's cached HTML and `tests/test_landing.py` keep working. Vite build output is renamed to `landing.html`, `landing.css`, `landing.js` and copied into `static/`. No backend changes.

**Tech Stack:** React 18, ReactDOM, TypeScript, Vite 5, Tailwind CSS 3, plain CSS keyframes. No other UI libraries.

**Spec:** `docs/superpowers/specs/2026-12-06-allo-video-hero-design.md` (owner-approved 2026-12-06), including Appendix A's exact copy, font URLs and motion values.

## Global Constraints

- Built files must land at `static/landing.html`, `static/landing.css`, `static/landing.js`; keep `"landing.css"` in the served HTML and all strings asserted by `tests/test_landing.py`.
- Keep ids `#features`, `#about`, `#course-path`, `#pricing`, skip link, `/signup` CTAs and legal disclosures.
- Brand: Allo, Pip, fleuron `❦`, placeholder email `hello@allo.example`, placeholder video `https://YOUR-HOST/coco-parrot-scrub.mp4`.
- Allo palette: wine `#7C2D3F`, wine-deep `#5E2130`, gold `#C0934A`, gold-soft `#E9CD97`, cream `#FDFBF7`, ink `#1D1815`; white text over a wine-tinted video overlay.
- Fonts: include the two onlinewebfonts stylesheet links from Appendix A, back them with locally vendored `@font-face` files, and fall back to Manrope. Only the logo uses the heading family.
- No autoplay, no audio, no third-party UI library, no backend or security-header changes.
- Reduced motion: no float/bob/blink, typewriter shows full text immediately, hamburger transitions instant.
- Cache bump after assets change: `landing.css?v=8`, `landing.js?v=8`, `sw.js` CACHE `allo-v8`.

## Review Focus

1. **Placeholder video failure** — a 404 video must show the static Pip fallback, not a blank hero. Pinned in Task 2 by `test_video_fallback` and Playwright with a failed media request.
2. **Built output parity** — the served `static/landing.html` must still contain tested copy and `landing.css`. Pinned in Task 1 and every full-suite run.
3. **Scrub math and seek flooding** — `SENSITIVITY = 0.8`, clamped time, `onSeeked` queue. Pinned in Task 2 by `test_scrub_implementation` and a Playwright mouse-move check.
4. **Accessibility and reduced motion** — nav toggle, copy button, focus states, reduced-motion static states. Pinned in Task 2/4 by source tests and Playwright.
5. **Lower-section copy preservation** — styling must not drop tested strings or ids. Pinned in Task 3 and the full suite.

---

### Task 1: Scaffold Vite app and drop-in build

**Files:**
- Create: `frontend/package.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/tailwind.config.js`, `frontend/postcss.config.js`, `frontend/index.html`, `frontend/src/main.tsx`, `frontend/src/index.css`, `frontend/scripts/copy-build.mjs`
- Test: `tests/test_allo_video_hero.py` (create)
- Modify: `static/landing.html`, `static/landing.css`, `static/landing.js` (build output)

**Interfaces:**
- Produces: built landing assets and a `#root` mount point; lower sections remain in the `index.html` template.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_allo_video_hero.py
from pathlib import Path

def test_scaffold_and_built_output():
    for file in ("package.json", "vite.config.ts", "tailwind.config.js",
                 "index.html", "src/main.tsx", "src/index.css", "scripts/copy-build.mjs"):
        assert (Path("frontend") / file).exists(), file
    html = Path("static/landing.html").read_text(encoding="utf-8")
    assert 'id="root"' in html and "landing.css" in html
    assert Path("static/landing.js").stat().st_size > 1000
    assert Path("static/landing.css").stat().st_size > 1000
    pkg = Path("frontend/package.json").read_text(encoding="utf-8")
    for dep in ("react", "react-dom", "vite", "tailwindcss", "typescript"):
        assert dep in pkg, dep
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_allo_video_hero.py::test_scaffold_and_built_output -q`
Expected: FAIL (no `frontend/`).

- [ ] **Step 3: Scaffold the app**

Create the files with React 18, Vite 5, Tailwind 3 and TypeScript. `vite.config.ts` sets `build.rollupOptions.output.entryFileNames: 'landing.js'` and `assetFileNames: 'landing.[ext]'`. `scripts/copy-build.mjs` copies `dist/index.html` → `../static/landing.html`, `dist/assets/landing.css` → `../static/landing.css`, `dist/assets/landing.js` → `../static/landing.js`. `frontend/index.html` contains the two font links from Appendix A, `<div id="root">`, then the existing tested lower sections and footer copied verbatim from the current `static/landing.html` (remove the Nova hero sections only). `src/main.tsx` mounts `<App />` into `#root`.

- [ ] **Step 4: Install, build and run the test**

Run: `cd frontend && npm install && npm run build && cd .. && venv/bin/python -m pytest tests/test_allo_video_hero.py tests/test_landing.py -q`
Expected: both files pass; `tests/test_landing.py` green.

- [ ] **Step 5: Commit**

```bash
git add frontend static/landing.html static/landing.css static/landing.js
git commit -m "build: scaffold React/Vite/Tailwind landing with drop-in static output"
```

### Task 2: Build the hero component and interactions

**Files:**
- Create: `frontend/src/App.tsx`, `frontend/src/useTypewriter.ts`
- Modify: `frontend/src/index.css`, `tests/test_allo_video_hero.py`

**Interfaces:**
- Consumes: `#root` mount point and `index.css` from Task 1.
- Produces: `VIDEO_SRC`, `useTypewriter`, nav mobile state, pill actions, speech bubble.

- [ ] **Step 1: Write the failing tests**

```python
def test_scrub_implementation():
    app = Path("frontend/src/App.tsx").read_text(encoding="utf-8")
    for token in ("VIDEO_SRC", "SENSITIVITY = 0.8", "coco-parrot-scrub.mp4",
                  "currentTime", "onSeeked", "addEventListener('mousemove'",
                  "playsInline", "preload=\"auto\"", "object-position: 70% center"):
        assert token in app, token

def test_hero_copy_and_interactions():
    app = Path("frontend/src/App.tsx").read_text(encoding="utf-8")
    for token in ("Allo!", "Allo, meet Pip,", "Allo's very own French-speaking parrot",
                  "Glad you flew in. A little French each day goes a long way. So, shall we begin?",
                  "Start my first lesson", "Test my French level", "Practice with Pip",
                  "See how it works", "Say bonjour:", "hello@allo.example",
                  "navigator.clipboard.writeText", "Perroquet"):
        assert token in app or token == "Perroquet", token
    hook = Path("frontend/src/useTypewriter.ts").read_text(encoding="utf-8")
    assert "speed = 38" in hook and "startDelay = 600" in hook
    css = Path("frontend/src/index.css").read_text(encoding="utf-8")
    for token in ("--font-heading", "--font-body", "@keyframes float", "@keyframes blink",
                  "filter: blur(4px)"):
        assert token in css, token
```

- [ ] **Step 2: Run them to verify they fail**

Run: `venv/bin/python -m pytest tests/test_allo_video_hero.py -k 'scrub or hero_copy' -q`
Expected: FAIL.

- [ ] **Step 3: Implement the hero**

In `frontend/src/App.tsx`: declare `const VIDEO_SRC = 'https://YOUR-HOST/coco-parrot-scrub.mp4';` at the top. Render the fixed video (muted, playsInline, preload auto, `object-position: 70% center`) and a wine-tinted overlay. Use `useRef` for the video and a window `mousemove` listener computing `delta`, `targetTime` clamped to `[0, duration]`, seeking on `onSeeked` only when the target has moved. On video error show `/static/mascot.svg` as a fallback with the same tint. Build the navbar (logo `Allo` + `❦`, desktop links and CTA, animated hamburger and mobile overlay), speech bubble with tail and pop/float, blurred two-line intro, `useTypewriter` line with blinking cursor, four white pills and the outline email-copy pill using `navigator.clipboard.writeText('hello@allo.example')`. Follow Appendix A for every string, size and timing.

- [ ] **Step 4: Run tests, build and browser check**

Run: `venv/bin/python -m pytest tests/test_allo_video_hero.py -q && cd frontend && npm run build`
Playwright at 1440 and 390: hero copy present, typewriter completes, pills visible at 400ms independently, bubble pops at 1000ms, mobile overlay opens/closes, copy button writes the placeholder email, mouse movement does not throw with the failed video, fallback image visible, no page errors, 0 px overflow. Reduced motion shows full text and no float/bob.

- [ ] **Step 5: Commit**

```bash
git add frontend/src static/landing.html static/landing.css static/landing.js tests/test_allo_video_hero.py
git commit -m "feat: Allo video-scrub hero, nav and action pills"
```

### Task 3: Restyle the lower sections to match

**Files:**
- Modify: `frontend/index.html`, `frontend/src/index.css`, `tests/test_allo_video_hero.py`

**Interfaces:**
- Consumes: static lower sections from Task 1.
- Produces: Allo-palette restyle without copy changes.

- [ ] **Step 1: Write the failing test**

```python
def test_lower_sections_restyled():
    html = Path("frontend/index.html").read_text(encoding="utf-8")
    for needle in ('id="features"', 'id="about"', 'id="course-path"', 'id="pricing"',
                   "Speak French", "Your personal path to French fluency",
                   "AI-powered French tutor", "Free to start", "Terms of Service"):
        assert needle in html, needle
    css = Path("frontend/src/index.css").read_text(encoding="utf-8")
    for token in ("#7C2D3F", "#C0934A", "#FDFBF7", "#1D1815"):
        assert token in css, token
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_allo_video_hero.py::test_lower_sections_restyled -q`
Expected: FAIL.

- [ ] **Step 3: Restyle without changing copy**

In `frontend/index.html` keep all lower-section markup and tested strings intact; add Allo-palette classes or wrapper classes. In `frontend/src/index.css` restyle those sections with cream surfaces, wine headings, gold accents, Manrope type and pill-shaped buttons matching the hero. Remove any remaining Nova-specific class usage. Add a `Speak French with confidence.` line in the restyled lower content if it is not already present.

- [ ] **Step 4: Run tests, build and browser check**

Run: `venv/bin/python -m pytest tests/test_allo_video_hero.py tests/test_landing.py -q && cd frontend && npm run build`
Playwright: scroll past the hero, screenshot features/course/pricing/CTA, check 0 px overflow at 1440/390 and no page errors; verify all tested strings in the served HTML.

- [ ] **Step 5: Commit**

```bash
git add frontend/index.html frontend/src/index.css static/landing.html static/landing.css static/landing.js tests/test_allo_video_hero.py
git commit -m "feat: restyle lower landing sections to match the video hero"
```

### Task 4: Retire Nova tests, bump caches and verify

**Files:**
- Delete: `tests/test_nova_landing.py`
- Modify: `frontend/index.html`, `static/sw.js`, `tests/test_unslop.py`, `progress.html`

**Interfaces:**
- Consumes: all tasks above.

- [ ] **Step 1: Write the failing test**

```python
def test_video_hero_cache_bump():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    assert "/static/landing.css?v=8" in html
    assert "/static/landing.js?v=8" in html
    assert "const CACHE = 'allo-v8'" in Path("static/sw.js").read_text(encoding="utf-8")
    assert not Path("tests/test_nova_landing.py").exists()
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_allo_video_hero.py::test_video_hero_cache_bump -q`
Expected: FAIL.

- [ ] **Step 3: Retire, bump and log**

Delete `tests/test_nova_landing.py`; bump `landing.css?v=8`, `landing.js?v=8`, SW CACHE `allo-v8`, update the stale pin in `tests/test_unslop.py`; append one `progress.html` entry describing the new hero, stack, placeholder video/email and verification.

- [ ] **Step 4: Full verification**

Run: `venv/bin/python -m pytest tests/ -q && node --check static/landing.js && node tests/test_cache.js`
Playwright at 1440 + 390: landing hero, login, app home; mouse scrub fallback, nav, typewriter, copy button, lower sections, reduced motion; no CDN media requests, 0 px overflow, no page errors. Scope check: no changes under `engine/`, course content, API routes, app/admin.

- [ ] **Step 5: Commit and report**

```bash
git add -A
git commit -m "feat: Allo video-scrub hero with React/Vite/Tailwind"
```

Show the owner screenshots and test results; do not push until asked.
