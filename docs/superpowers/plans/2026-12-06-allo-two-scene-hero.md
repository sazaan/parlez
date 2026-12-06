# Allo Two-Scene Hero Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Allo landing hero with a framed two-scene animated voyage: Pip in a paper boat on live ink waves, then a book-and-café island reveal on click or wheel, with drifting shade and a ring cursor.

**Architecture:** Generated flat-ground illustrations are composited with `mix-blend-mode: multiply` into a fixed design box scaled with `contain`. One `render(now)` function in `static/landing.js` computes every animated value from the motion constants in the spec appendix and writes inline transforms; a single rAF loop drives it. Static HTML/CSS/JS, no framework or build step.

**Tech Stack:** Vanilla HTML/CSS/JS, generated WebP/PNG art, pytest + Playwright (chrome-headless-shell).

**Spec:** `docs/superpowers/specs/2026-12-06-allo-hero-motionsite-design.md` (owner-approved 2026-12-06). Appendix A holds the exact motion constants — read it with every task.

## Global Constraints

- Preserve every string asserted by `tests/test_landing.py`, including `Speak French`, `Your personal path to French fluency`, `AI-powered French tutor`, pricing ids `#pricing`, `#about`, `#course-path`, and all legal text.
- Replace only `<header class="hero">` in `static/landing.html`; features, about, pricing, CTA, footer and skip link stay.
- Manrope only; sizes snap to the Tailwind scale with paired line heights; spacing from the 2/4/8/12/16/24/32/40/48/64/80/96 token set. No Inter/Outfit/Goudy/Open Sans/Josefin/Sorts Mill.
- Palette: ink `#191512`, wine `#7C2D3F`, wine-deep `#5E2130`, gold `#C0934A`, gold-soft `#E9CD97`, sage `#6E8574`, cream `#FBF8F3`, white. No gradients, glows, scroll reveals, or unapproved looping motion.
- Copy: sentence case, no hyphens inside sentences, no exclamation marks, no orphan words, no invented facts.
- Motion values from Appendix A are exact: `DUR = 2100` (`1` reduced), wheel threshold `8`, lock `1200 ms`, wave point spacing `22`, curves `seg/io/out/back`.
- Reduced motion freezes waves, makes the transition instant, and removes drift. Custom cursor only under `(hover: hover) and (pointer: fine)`.
- Every asset change bumps cache: landing.css `?v=6`, landing.js `?v=6`, new assets `?v=1`, `sw.js` CACHE `allo-v6`.
- Local server stays up: `venv/bin/uvicorn main:app --host 127.0.0.1 --port 8765` (note: `main.py` caches `index.html` at import; restart after HTML changes).

## Review Focus

1. **Reduced motion** — waves frozen, transition instant, no drifting shade; a user with `prefers-reduced-motion: reduce` gets a static scene. Pinned in Task 3 by `test_reduced_motion_values` and a Playwright `reducedMotion: 'reduce'` check.
2. **Scroll and touch trap** — after `p = 1` the wheel must release so features/pricing stay reachable, and mobile users must reach scene 2 by tapping the cue. Pinned in Task 3 by `test_trigger_and_scroll_contract` and Playwright wheel/tap checks.
3. **Generated art compositing** — the flat cream ground of each generated image must disappear into the page; no white rectangles or visible seams. Pinned in Task 1 by `test_generated_assets` (files referenced by CSS exist) and Task 4 screenshots with `mix-blend-mode: multiply` computed.
4. **Tested copy and sections** — the hero rewrite must not drop strings or anchors other tests rely on. Pinned in Task 2 by `test_hero_markup_and_copy` plus the full suite in every task.
5. **Cache invalidation** — new art and rewritten CSS/JS must be refetched after deploy. Pinned in Task 4 by `test_cache_bump` and the Playwright request log showing `?v=6` / `allo-v6` behavior.

---

### Task 1: Generate and wire the Allo hero art

**Files:**
- Create: `static/hero-boat.*`, `static/hero-island.*`, `static/hero-fronds.*` (actual extension from the generator)
- Test: `tests/test_allo_hero.py` (create)

**Interfaces:**
- Produces: three static image files referenced by `static/landing.css`; their exact saved paths are used verbatim in Task 2.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_allo_hero.py
import re
from pathlib import Path

def test_generated_assets():
    css = Path("static/landing.css").read_text(encoding="utf-8")
    urls = re.findall(r"url\(['\"]?(/static/hero-[\w.-]+)", css)
    assert {"/static/hero-boat", "/static/hero-island", "/static/hero-fronds"} <= {
        u.rsplit(".", 1)[0] for u in urls
    }, urls
    for url in set(urls):
        path = Path("static") / url.removeprefix("/static/")
        assert path.exists() and path.stat().st_size > 10_000, path
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_allo_hero.py::test_generated_assets -q`
Expected: FAIL (no CSS references or files yet).

- [ ] **Step 3: Generate the three images**

Call `generate_image` once per image, with local `static/mascot.svg` as a style/subject reference. Use the exact saved path returned for each image in Task 2's CSS; do not rename to a guessed extension.

  - Boat: "Pip, a small wine-red parrot with a gold crest and sage scarf, sitting in a folded paper boat on calm open water. Flat illustrated storybook game art, ink outlines, flat warm cream background, no text, no gradients, no glow, wide composition with empty calm space around the boat." Save to `static/hero-boat`.
  - Island: "A tiny French book-and-café island: stacked books, a small café table, potted plants, and Pip the wine-red parrot with a gold crest waving from the shore. Same flat illustrated storybook game art, ink outlines, flat warm cream background, no text, no gradients, no glow, wide composition." Save to `static/hero-island`.
  - Fronds: "Foreground palm fronds and broad leafy potted plants, flat ink line art with a few warm sage and gold fills, on a flat warm cream background, no text, no gradients, no glow, wide composition with clear empty space above." Save to `static/hero-fronds`.

- [ ] **Step 4: Add the CSS asset references and run the test**

Add placeholder `url(...)` declarations for the three saved paths in `static/landing.css` (final rules come in Task 2), then run `venv/bin/python -m pytest tests/test_allo_hero.py::test_generated_assets -q`.
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add static/hero-boat.* static/hero-island.* static/hero-fronds.* static/landing.css tests/test_allo_hero.py
git commit -m "art: generate Pip boat, book island and fronds for the hero"
```

### Task 2: Hero markup and scene CSS

**Files:**
- Modify: `static/landing.html` (replace `header.hero`, lines 59–98), `static/landing.css`, `tests/test_allo_hero.py`

**Interfaces:**
- Consumes: generated asset paths from Task 1.
- Produces: DOM ids/classes `#frame`, `#scene`, `#wBack`, `#wFront`, `#t1`, `#h1`, `#boat`, `#t2`, `#h2`, `#p2`, `#btn2`, `#shade`, `#ping`, `#cur`, `[data-go="1"]`; CSS class `.fine` on `<html>` gating the cursor.

- [ ] **Step 1: Write the failing test**

```python
def test_hero_markup_and_copy():
    html = open("static/landing.html", encoding="utf-8").read()
    for needle in ('id="frame"', 'id="scene"', 'id="wBack"', 'id="wFront"',
                   'id="t1"', 'id="boat"', 'id="t2"', 'id="shade"',
                   'id="ping"', 'id="cur"', 'data-go="1"', 'href="/signup"'):
        assert needle in html, needle
    for kept in ("Speak French with confidence.", "Your personal path to French fluency",
                 'id="pricing"', 'id="about"', 'id="course-path"'):
        assert kept in html, kept
    css = open("static/landing.css", encoding="utf-8").read()
    assert "mix-blend-mode: multiply" in css
    for banned in ("Goudy", "Open Sans", "Josefin", "linear-gradient"):
        assert banned not in css, banned
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_allo_hero.py::test_hero_markup_and_copy -q`
Expected: FAIL (ids absent).

- [ ] **Step 3: Replace the hero markup**

In `static/landing.html`, replace the existing `<header class="hero">…</header>` with `main.frame#frame` semantics kept as a `<header class="frame" id="frame">` inside `<main>` (do not move `<main>`): `<div class="logo">` (existing logo.svg + Allo), `<nav>` with real destinations and an `aria-label`, `<div id="scene">` containing cloud SVG (the exact path from the prompt), `svg.w#wBack`, `.t1#t1` with eyebrow `Bonjour`, `h1#h1` `Speak French with confidence.`, `a.pill` `Start learning free` → `/signup`, `div.spr#boat`, `svg.w#wFront`, `div.spr#island`, `div.spr#pip`, `div.spr#fronds`, `.t2#t2` with `h2#h2` `Your French starts with bonjour.`, `p#p2` `Pick a path, meet Pip, and say allo.`, and `span.btnw#btn2` with three `.tick` spans and `a.pill` `Create free account` → `/signup`. Add a quiet `button.pill.go-cue[data-go="1"]` labelled `Meet Pip`. Put canvas `#shade` (64×36) inside the frame and `#ping`, `#cur` after it. Keep the skip link and every later section untouched.

- [ ] **Step 4: Add the scene CSS**

In `static/landing.css`, add a `/* Two-scene hero */` block: fixed `.frame` inset with radius, inner 6px ink outline via `::after`, `#shade` multiply layer, `#scene` with `transform-origin:0 0` and absolutely positioned children, `.spr` background rules for the three generated assets with `mix-blend-mode: multiply`, wave SVG stroke/fill rules, `.t1`/`.t2` copy positioned with Tailwind-scale font sizes and sentence case, `.pill` states (hover translateY 2px, active scale .98, visible focus ring), logo/nav, and the `.portrait` variants from the design. No gradient anywhere. Ensure `.frame` still contains the page copy in DOM order so the front waves can cover `.t1`.

- [ ] **Step 5: Run tests and browser check**

Run: `venv/bin/python -m pytest tests/test_allo_hero.py tests/test_landing.py -q && venv/bin/python -m pytest tests/ -q`
Then Playwright at 1440 and 390 on `/`: assert no page errors, 0 px overflow, CTA href `/signup`, both scene copy blocks present in DOM.

- [ ] **Step 6: Commit**

```bash
git add static/landing.html static/landing.css tests/test_allo_hero.py
git commit -m "feat: Allo two-scene hero markup and scene styles"
```

### Task 3: Motion engine and triggers

**Files:**
- Modify: `static/landing.js`, `tests/test_allo_hero.py`

**Interfaces:**
- Consumes: DOM ids from Task 2; motion constants from spec Appendix A.
- Produces: `window.__alloHeroState()` returning `{p, reduced}` for tests; single `render(now)` rAF loop; `go(to)` transition function.

- [ ] **Step 1: Write the failing tests**

```python
def test_motion_constants_and_helpers():
    js = open("static/landing.js", encoding="utf-8").read()
    for token in ("const LAY =", "const BACK =", "const FRONT =", "function yAt",
                  "const seg =", "const io =", "const out =", "const back =",
                  "DUR = 2100", "deltaY > 8", "1200", "function render(now)",
                  "requestAnimationFrame", "__alloHeroState",
                  "(hover: hover) and (pointer: fine)"):
        assert token in js, token
    for value in ("w: 1600", "h: 900", "w: 800", "h: 1500", "y0: 748", "y1: 272",
                  "y0: 1300", "y1: 430", "gap0: 1", "gap1: .6", "gap1: .7"):
        assert value in js, value
    assert js.count("{dy:") == 9, "BACK + FRONT must total nine wave layers"

def test_trigger_and_scroll_contract():
    js = open("static/landing.js", encoding="utf-8").read()
    assert "data-go" in js and "go(1)" in js and "go(0)" in js
    assert "preventDefault" in js  # cue must not navigate
    assert "wheelLocked" in js and "p === 1" in js  # wheel lock is released at p=1
    assert "prefers-reduced-motion" in js

def test_reduced_motion_values():
    js = open("static/landing.js", encoding="utf-8").read()
    assert "DUR = 1" in js.replace("DUR = 2100", "")
    assert "t = 0" in js or "frozen" in js
```

- [ ] **Step 2: Run them to verify they fail**

Run: `venv/bin/python -m pytest tests/test_allo_hero.py -k 'motion or trigger or reduced' -q`
Expected: FAIL (motion engine absent).

- [ ] **Step 3: Implement the engine in `static/landing.js`**

Keep the existing nav, anchor-scroll and navbar code. Append one IIFE that reads the DOM ids, defines `LAY`, `BACK`, `FRONT`, `mix`, `clamp`, `seg`, `io`, `out`, `back`, `yAt`, `go(to)`, `resize()`, and `render(now)` exactly per spec Appendix A. `render` must: scale `#scene` with `S = min(W/L.w, H/L.h)`, center via `DX/DY`, size wave SVGs past the box, rebuild each wave path every frame, position/rotate the boat, drift the cloud, stage `.t1`/logo fade, slide island/pip/fronds with `e` and `b`, stage `h2/p2/btn2`, draw/drift the shade canvas, and ease the cursor with `f = 1-exp(-dt*22)`. Expose `window.__alloHeroState = () => ({p, reduced})`. Bind: cue click → `go(1)` with `preventDefault`; wheel threshold `8` with 1200 ms lock while hero is in view; release wheel once `p === 1`; reduced motion sets `DUR = 1` and freezes `t`. All `href="#"` clicks must `preventDefault`.

- [ ] **Step 4: Run tests and browser check**

Run: `venv/bin/python -m pytest tests/test_allo_hero.py -q && venv/bin/python -m pytest tests/ -q && node --check static/landing.js`
Playwright: click `Meet Pip` → `window.__alloHeroState().p === 1`, `#h2` visible, URL unchanged; wheel down → page scrolls after transition; 390 px tap on cue works; `reducedMotion: 'reduce'` → instant `p === 1`, no page errors, 0 px overflow.

- [ ] **Step 5: Commit**

```bash
git add static/landing.js tests/test_allo_hero.py
git commit -m "feat: two-scene hero motion engine, triggers and reduced motion"
```

### Task 4: Cache bump, progress log and final verification

**Files:**
- Modify: `static/landing.html`, `static/sw.js`, `progress.html`

**Interfaces:**
- Consumes: all tasks above.

- [ ] **Step 1: Write the failing test**

```python
def test_cache_bump():
    html = open("static/landing.html", encoding="utf-8").read()
    assert "/static/landing.css?v=6" in html
    assert "/static/landing.js?v=6" in html
    for asset in ("hero-boat", "hero-island", "hero-fronds"):
        assert f"/static/{asset}" in html or f"/static/{asset}" in open("static/landing.css", encoding="utf-8").read()
        assert re.search(rf"{asset}\.[a-z]+[?]v=1", open("static/landing.css", encoding="utf-8").read()), asset
    assert "const CACHE = 'allo-v6'" in open("static/sw.js", encoding="utf-8").read()
```

- [ ] **Step 2: Run it to verify it fails**

Run: `venv/bin/python -m pytest tests/test_allo_hero.py::test_cache_bump -q`
Expected: FAIL (old versions).

- [ ] **Step 3: Bump and log**

Set `landing.css?v=6`, `landing.js?v=6`, add `?v=1` to the three generated asset URLs in `landing.css`, `sw.js` CACHE `allo-v6`. Append one `progress.html` activity entry describing the two-scene hero, generated art, skills used, and verification counts (append only).

- [ ] **Step 4: Full verification**

Run: `venv/bin/python -m pytest tests/ -q && node --check static/landing.js`
Playwright at 1440 + 390: landing still perfect, click and wheel transitions, no overflow, zero page errors, `?v=6` requests visible, reduced motion honored, shade `mix-blend-mode: multiply` computed. Save fresh screenshots. Scope check: `git diff --stat 2bde30f..HEAD` shows no changes under `engine/`, course content, API routes, app/admin, or spec history.

- [ ] **Step 5: Commit and report**

```bash
git add -A
git commit -m "feat: Allo two-scene hero — generated art, live waves, island reveal"
```

Show the owner the screenshot set and test results; do not push until asked.

---

## Amendment 2026-12-06 — art fallback

Image generation failed twice with `Invalid credential` (the opencode auth file was unchanged). Owner chose the fallback already named in the design doc. Changes to the tasks above:

- **Task 1** no longer generates three image files. It adds an inline `<svg class="hero-art-defs">` symbol bank to `static/landing.html` with symbols `art-boat`, `art-island`, `art-pip`, `art-books`, `art-fronds-l`, `art-fronds-r`, drawn in Pip's palette with ink outlines on a flat cream ground. `test_generated_assets` becomes `test_inline_hero_art`, asserting those symbol ids and the palette colors exist and that no `/static/hero-` image references remain.
- **Task 2** wraps each symbol in a positioned `<g>` with ids `boat`, `island`, `pip`, `books`, `frondsL`, `frondsR` using `<use href="#art-…">`, and styles those groups instead of background-image sprites. The `mix-blend-mode: multiply` rule still applies to the group wrappers.
- **Task 4** drops the three generated-asset `?v=1` assertions; only `landing.css?v=6`, `landing.js?v=6`, and `sw.js` CACHE `allo-v6` are bumped.

All motion values, copy, trigger behavior, and verification requirements are unchanged.
