# Allo Nova-Style Landing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild the Allo landing as a warm paper, grid-guided three-section page with a fixed full-screen 3D Pip rendered in three.js, keeping Allo copy, CTAs and legal content.

**Architecture:** `static/pip-3d.js` is an ES module that imports vendored three.js + addons through an import map in `static/landing.html`, builds Pip from primitives and a generated face canvas, and blends camera/body/head states from scroll and pointer in one `render(now)` loop. `static/landing.js` owns page behaviors (top bar, typing, tabs, reviews, rail, reveals); `static/landing.css` owns the Nova-style presentation. No framework or build step.

**Tech Stack:** Vanilla HTML/CSS/JS modules, three.js 0.160.0 vendored, pytest + Playwright.

**Spec:** `docs/superpowers/specs/2026-12-06-allo-nova-style-landing-design.md` (owner-approved 2026-12-06). Appendix A holds every Nova constant — read it with each task.

## Global Constraints

- Keep all strings asserted by `tests/test_landing.py`, every `/signup` CTA, skip link, nav destinations, pricing ids and legal text.
- No CDN runtime requests: three.js modules, IBM Plex Mono and Manrope woff2 files are served from `static/vendor/`.
- Manrope for headings/body, IBM Plex Mono for small uppercase labels; no Schibsted Grotesk, Inter, Goudy or Open Sans. Sizes snap to the Tailwind scale.
- Palette from spec: paper `#efece6`, ink `#141414`, dim `rgba(20,20,20,.5)`, grid `rgba(20,20,20,.09)`, conic brand gradient, Allo wine `#7C2D3F` for the primary CTA. No gradients on page surfaces.
- No fictional people, companies, prices or statistics. Reviews speak in Pip's voice as labelled product notes.
- Reduced motion holds static states (full first prompt, first tab, no camera motion, no reveals, instant review swap, no blink).
- WebGL failure falls back to `static/mascot.svg`.
- Cache bump at the end: `landing.css?v=7`, `landing.js?v=7`, `pip-3d.js?v=1`, vendor assets `?v=1`, `sw.js` CACHE `allo-v7`.
- Dev server `venv/bin/uvicorn main:app --host 127.0.0.1 --port 8765`; `main.py` caches `landing.html` at import — restart after HTML edits.

## Review Focus

1. **WebGL failure** — the page must still show Pip and all content when WebGL is unavailable. Pinned in Task 3 by `test_webgl_fallback` and a Playwright check with WebGL disabled.
2. **No CDN dependency** — a production page must not depend on unpkg or Google Fonts at runtime. Pinned in Task 1 by `test_vendored_assets` and Task 6 Playwright request log.
3. **Keyboard access to the 3D-era chrome** — tabs, review arrows and top-bar × must be real controls and hidden elements must leave the tab order. Pinned in Task 5 by `test_interactive_controls` and Playwright tab/focus checks.
4. **Reduced motion** — no typing loop, tab auto-advance, camera motion or reveals under `prefers-reduced-motion`. Pinned in Task 5 by `test_reduced_motion_behavior` and a Playwright reduced-motion pass.
5. **Pinned copy and lower sections** — the three new sections must not displace tested strings or pricing/legal content. Pinned in every task's full-suite run and Task 4's `test_page_structure`.

---

### Task 1: Vendor three.js and fonts, add the canvas shell

**Files:**
- Create: `static/vendor/three/three.module.js`, `static/vendor/three/addons/geometries/RoundedBoxGeometry.js`, `static/vendor/three/addons/environments/RoomEnvironment.js`, `static/vendor/fonts/ibm-plex-mono-400.woff2`, `static/vendor/fonts/ibm-plex-mono-500.woff2`, `static/vendor/fonts/manrope.woff2`
- Modify: `static/landing.html`, `tests/test_nova_landing.py` (create)

**Interfaces:**
- Produces: import map entries `three` → `/static/vendor/three/three.module.js`, `three/addons/` → `/static/vendor/three/addons/`; `<canvas id="pipCanvas">` fixed behind content.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_nova_landing.py
from pathlib import Path

def test_vendored_assets():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    assert '"three": "/static/vendor/three/three.module.js"' in html
    assert '"three/addons/": "/static/vendor/three/addons/"' in html
    assert 'id="pipCanvas"' in html
    for asset in ("three/three.module.js", "three/addons/geometries/RoundedBoxGeometry.js",
                  "three/addons/environments/RoomEnvironment.js", "fonts/ibm-plex-mono-400.woff2",
                  "fonts/ibm-plex-mono-500.woff2", "fonts/manrope.woff2"):
        path = Path("static/vendor") / asset
        assert path.exists() and path.stat().st_size > 1000, path
    assert "unpkg.com" not in html and "fonts.googleapis.com" not in html
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py::test_vendored_assets -q`
Expected: FAIL (no vendor files or import map).

- [ ] **Step 3: Download the vendored files**

Use `curl -fL` for the three.js 0.160.0 URLs from the prompt (core, RoundedBoxGeometry, RoomEnvironment). For fonts, fetch Google's CSS for IBM Plex Mono 400/500 and Manrope 400–700, extract the latin `woff2` URLs and download them. If any download fails, stop and report the blocker — do not substitute CDN links.

- [ ] **Step 4: Add the import map, canvas and local `@font-face` rules**

In `static/landing.html` `<head>`, add the import map exactly as tested, replace the Google Fonts `<link>` with local `@font-face` declarations in `static/landing.css` using the three vendored woff2 files, and add `<canvas id="pipCanvas" aria-hidden="true">` as the first child of `<body>`. Add CSS for `#pipCanvas { position:fixed; inset:0; width:100%; height:100%; pointer-events:none; z-index:0; }` and raise existing page content above it.

- [ ] **Step 5: Run tests and browser check**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py tests/test_landing.py -q`
Playwright: no requests to `unpkg.com` or `fonts.googleapis.com`, no page errors, canvas present.

- [ ] **Step 6: Commit**

```bash
git add static/vendor static/landing.html static/landing.css tests/test_nova_landing.py
git commit -m "vendor: three.js modules and local fonts for the Nova-style landing"
```

### Task 2: Build the 3D Pip scene

**Files:**
- Create: `static/pip-3d.js`
- Modify: `tests/test_nova_landing.py`

**Interfaces:**
- Consumes: import map and canvas from Task 1; geometry/material constants from spec Appendix A.
- Produces: module-side `createPip()` returning a group; a 512px face canvas; renderer/environment/lights initialized.

- [ ] **Step 1: Write the failing test**

```python
def test_pip_scene_constants():
    js = Path("static/pip-3d.js").read_text(encoding="utf-8")
    for token in ("WebGLRenderer", "ACESFilmicToneMapping", "PMREMGenerator",
                  "RoomEnvironment", "RoundedBoxGeometry", "createPip",
                  "faceCanvas", "canvas.width = 512", "shadowBlur = 18",
                  "MeshPhysicalMaterial", "clearcoat", "pedestal"):
        assert token in js, token
    for value in ("0.38", "0.45", "1.5, 1.42, 1.3", "1.22, 1.12, 0.92",
                  "1.7, 1.6, 1.7", "-2.22", "196, 262", "316, 252"):
        assert value in js, value
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py::test_pip_scene_constants -q`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement renderer, environment, lights and Pip geometry**

In `static/pip-3d.js`, import `three`, `RoundedBoxGeometry` and `RoomEnvironment` through the import map. Set up renderer (antialias, alpha, pixel ratio ≤2, ACES Filmic exposure 1.05, sRGB, soft PCF shadows), PMREM environment (blur .04, intensity .9), 30° camera and the four lights from Appendix A. Build Pip from the listed units: head group with skull, dark back block with ~26 circuit bars, gradient face ring with UVs remapped to frame bounds, bezel, glossy screen, gold crest feathers, beak; neck, torso with chest slab, three LEDs, two slots and dark pelvis; wings with shoulder/elbow balls; legs and feet; charcoal shadow-receiving pedestal. Alloy the prompt's white-ceramic materials to Pip's wine/cream/gold/sage palette while keeping the numeric roughness/clearcoat values.

- [ ] **Step 4: Implement the face canvas**

Create a 512px canvas, black fill, white eye ellipses at (196,262) and (316,252) radius 30×38 with `shadowBlur = 18` glow, plus a quote-mode “ at (256,400). Expose the canvas as the screen's emissive map at intensity 1.6. Blink and mode crossfade are wired in Task 3.

- [ ] **Step 5: Run tests and browser check**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py -q && node --check static/pip-3d.js` (use `node --input-type=module --check` if needed)
Playwright: canvas has non-empty pixels, no page errors, three.js loaded from `/static/vendor/`.

- [ ] **Step 6: Commit**

```bash
git add static/pip-3d.js tests/test_nova_landing.py
git commit -m "feat: build 3D Pip scene, materials and face canvas"
```

### Task 3: Camera motion, face modes and WebGL fallback

**Files:**
- Modify: `static/pip-3d.js`, `tests/test_nova_landing.py`

**Interfaces:**
- Consumes: `createPip()` and face canvas from Task 2.
- Produces: `render(now)` loop driven by scroll `p` and pointer; quote-mode state; WebGL fallback element.

- [ ] **Step 1: Write the failing tests**

```python
def test_camera_motion_and_fallback():
    js = Path("static/pip-3d.js").read_text(encoding="utf-8")
    for token in ("scrollY / window.innerHeight", "11.6", "6.9", "1.95",
                  "1.55", "requestAnimationFrame", "pointermove", "0.45",
                  "fallback", "mascot.svg", "webglcontextlost"):
        assert token in js, token

def test_reduced_motion_in_3d():
    js = Path("static/pip-3d.js").read_text(encoding="utf-8")
    assert "prefers-reduced-motion" in js
    assert "reduced" in js
```

- [ ] **Step 2: Run them to verify they fail**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py -k 'camera_motion or reduced_motion_in_3d' -q`
Expected: FAIL.

- [ ] **Step 3: Implement motion and fallback**

Add smoothed scroll `p = scrollY / innerHeight` clamped 0–2, 8% per frame smoothing, ease-in-out cubic blend of the three camera states from Appendix A, quote mode when smoothed p > 1.55 with +.05 alpha crossfade, blink every 2.5–5.5s, pointer sway smoothed 6%, idle bob/sway/arm swing, camera z ×1.25 under 900px, Pip opacity fading to 0 by p = 2 with render skipped while hidden. On WebGL creation failure or `webglcontextlost`, reveal a static `<img src="/static/mascot.svg">` fallback behind the content. Under reduced motion, hold the Intro pose and disable blink/idle/pointer motion.

- [ ] **Step 4: Run tests and browser check**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py -q && node --check static/pip-3d.js`
Playwright: scroll to each section and screenshot; quote mode visible in Reviews; WebGL-disabled context shows the mascot fallback; reduced motion holds a static pose; no page errors.

- [ ] **Step 5: Commit**

```bash
git add static/pip-3d.js tests/test_nova_landing.py
git commit -m "feat: 3D Pip camera states, face swap and WebGL fallback"
```

### Task 4: Three-section page structure and styles

**Files:**
- Modify: `static/landing.html`, `static/landing.css`, `tests/test_nova_landing.py`

**Interfaces:**
- Consumes: canvas and Pip module from Tasks 1–3.
- Produces: `#intro`, `#product`, `#reviews`, `.rv` blocks, nav/rail/top bar, and the existing lower sections.

- [ ] **Step 1: Write the failing test**

```python
def test_page_structure():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    for needle in ('id="intro"', 'id="product"', 'id="reviews"', 'class="rv"',
                   'id="topBar"', 'id="railLabel"', 'id="tabStrip"',
                   'id="quote"', 'id="pipCanvas"', 'id="features"',
                   'id="course-path"', 'id="pricing"', 'id="about"'):
        assert needle in html, needle
    for kept in ("Speak French with confidence.", "Your personal path to French fluency",
                 "AI-powered French tutor", "Free to start. No credit card.", "Terms of Service"):
        assert kept in html, kept
    css = Path("static/landing.css").read_text(encoding="utf-8")
    for token in ("--col: 17%", "#efece6", "conic-gradient", "rgba(239,236,230,.88)"):
        assert token in css, token
    for banned in ("Schibsted", "Inter", "Open Sans", "unpkg", "fonts.googleapis.com"):
        assert banned not in css and banned not in html, banned
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py::test_page_structure -q`
Expected: FAIL.

- [ ] **Step 3: Replace the hero with the three sections**

In `static/landing.html`, replace the current two-scene `<header class="frame">` and its ping/cursor nodes with: the 30px `#topBar`, the 52px nav with logo/menu/pad/launch button, the fixed grid guides and right rail with `#railLabel`, then `<section id="intro">` (prompt box, hairline rule, four-row feature list, "UNLEASH THE POWER OF", two gradient-outlined headline lines reading "Speak French" / "with confidence.", sub line, scroll cue), `<section id="product">` (74px `#tabStrip` with ten buttons, "Your Gateway" / "To French" headline), `<section id="reviews">` (60px header strip with 56px Pip avatar, `#quote`, arrows, ghost quote), then a 30vh footer line `ALLO · 2026`. Keep all later sections and the footer unchanged. Add `.rv` to reveal blocks.

- [ ] **Step 4: Style the page**

In `static/landing.css`, add the Nova system using spec Appendix A values: paper/ink/grid tokens, 17/50/83% guides, top bar/nav/rail, prompt box with brackets and caret, feature rows, gradient-bordered headline boxes, tab strip, reviews strip and ghost, reveal initial state, and the ≤900px rules that hide guides/menu/pad/rail/features/ghost and add paper backing under overlapping text. Keep `--ease` and existing button states.

- [ ] **Step 5: Run tests and browser check**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py tests/test_landing.py -q && venv/bin/python -m pytest tests/ -q`
Playwright at 1440 and 390: sections present, tested copy present, 0 px overflow, no page errors.

- [ ] **Step 6: Commit**

```bash
git add static/landing.html static/landing.css tests/test_nova_landing.py
git commit -m "feat: Nova-style intro, product and reviews sections"
```

### Task 5: Page behaviors

**Files:**
- Modify: `static/landing.js`, `tests/test_nova_landing.py`

**Interfaces:**
- Consumes: DOM ids from Task 4 and Pip module state from Task 3.
- Produces: top bar dismissal, typing loop, tab strip state, review swap, rail label and reveals.

- [ ] **Step 1: Write the failing tests**

```python
def test_interactive_controls():
    js = Path("static/landing.js").read_text(encoding="utf-8")
    for token in ("topBar", "tabStrip", "railLabel", "IntersectionObserver",
                  "querySelectorAll('[data-review]", "aria-selected", "visibility"):
        assert token in js, token

def test_reduced_motion_behavior():
    js = Path("static/landing.js").read_text(encoding="utf-8")
    assert "prefers-reduced-motion" in js
    assert "typePrompt" in js and "autoAdvance" in js
```

- [ ] **Step 2: Run them to verify they fail**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py -k 'interactive_controls or reduced_motion_behavior' -q`
Expected: FAIL.

- [ ] **Step 3: Implement behaviors**

Rewrite `static/landing.js` around the new DOM: top bar dismiss after 40px scroll or × click (0.5s curve); prompt typing loop using the prompt strings from the design with 38ms/2.6s/2-char/14ms/250ms timings; ten-tab strip auto-advance every 2.4s with 0.9s slide, click selects and pauses, hover/focus pauses, `aria-selected` maintained; review arrows fade/swap name, role and quote over 0.45s with 10px drop; rail label follows the section more than half in view; `.rv` reveals with observers at .15 and .1/.2/.3/.4s stagger. Under reduced motion: show the full first prompt, rest on the first tab with no auto-advance, no reveals (blocks visible), instant review swap. Keep the nav toggle and anchor scrolling from the old file.

- [ ] **Step 4: Run tests and browser check**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py -q && venv/bin/python -m pytest tests/ -q && node --check static/landing.js`
Playwright: click × hides top bar; tab click selects and pauses; review arrow swaps text; keyboard focus never reaches hidden review content; reduced motion passes; no page errors at 390.

- [ ] **Step 5: Commit**

```bash
git add static/landing.js tests/test_nova_landing.py
git commit -m "feat: Nova landing behaviors — typing, tabs, reviews, reveals"
```

### Task 6: Retire the two-scene hero, bump caches and verify

**Files:**
- Modify: `tests/test_allo_hero.py`, `static/landing.html`, `static/sw.js`, `progress.html`

**Interfaces:**
- Consumes: all tasks above.

- [ ] **Step 1: Write the failing test**

```python
def test_cache_bump_nova():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    assert "/static/landing.css?v=7" in html
    assert "/static/landing.js?v=7" in html
    assert "/static/pip-3d.js?v=1" in html
    assert "const CACHE = 'allo-v7'" in Path("static/sw.js").read_text(encoding="utf-8")
    assert 'id="frame"' not in html and "hero-art-defs" not in html
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_nova_landing.py::test_cache_bump_nova -q`
Expected: FAIL (old versions or retired markup still present).

- [ ] **Step 3: Retire and bump**

Delete `tests/test_allo_hero.py` and the retired two-scene IDs/markup still present in `landing.html`; remove any stale cache pins in `tests/test_unslop.py` (currently `allo-v6` → `allo-v7`). Bump `landing.css?v=7`, `landing.js?v=7`, add `pip-3d.js?v=1`, vendor asset `?v=1`, `sw.js` CACHE `allo-v7`. Append one `progress.html` entry describing the rebuild, skills used, verification counts.

- [ ] **Step 4: Full verification**

Run: `venv/bin/python -m pytest tests/ -q && node --check static/landing.js && node --check static/pip-3d.js && node tests/test_cache.js`
Playwright at 1440 + 390: landing, login, app home; three sections scroll states with Pip poses; no CDN requests; 0 px overflow; no page errors; reduced motion static; WebGL fallback; `?v=7` requests. Save screenshots. Scope check: no changes under `engine/`, course content, API routes, app/admin, or spec history.

- [ ] **Step 5: Commit and report**

```bash
git add -A
git commit -m "feat: Allo Nova-style landing with 3D Pip"
```

Show the owner the screenshot set and test results; do not push until asked.
