# App & Admin UI/UX Refresh Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the Allo app and admin panel the same visual standard as the rebuilt landing page — one icon set, Manrope type, skill-compliant motion, deduped stats, brand-matched admin — then redesign Home, Lesson/exam, and Rewards as a game surface. Presentation layer only; game/reward mechanics untouched.

**Architecture:** New `static/icons.js` exposes `window.AlloIcons` (name → SVG inner markup) and `window.alloIcon(name, cls)`; static HTML gets inline SVG, dynamic templates call `alloIcon`. CSS tokens `--ease` / `--ease-in-out` / `--ease-in` land in `styles.css :root` (loaded first) and replace every browser-default easing keyword in the four app stylesheets. Fonts collapse to Manrope via existing `--font-sans` / `--font-display` variables. Stat dedupe removes duplicated DOM nodes and their (partly unguarded) JS writers.

**Tech Stack:** Vanilla FastAPI + static HTML/CSS/JS, no build step; pytest + node tests; Playwright (chrome-headless-shell) for visual verification.

**Spec:** `docs/superpowers/specs/2026-12-04-app-ui-ux-refresh-design.md` (owner-approved; hard stop after Phase 1)

## Global Constraints

- No changes to XP/streak/freeze/badge/unlock/checkpoint/referral/payment logic or API routes (`engine/rewards.py` untouched).
- No new frameworks, no build step, no CI workflows.
- Motion: only load-in / interaction feedback — **no scroll reveals anywhere** (owner decision, overrides landing-page-design B11).
- Base curves, exact values: entrance `cubic-bezier(0.22, 1, 0.36, 1)`; continuous loop `cubic-bezier(0.45, 0, 0.55, 1)`; falling `cubic-bezier(0.55, 0, 1, 0.45)`. Never browser-default `ease`, `ease-in-out`, or bare `linear` (except functional `visibility 0s linear` delays). Overshoot spring curves like `cubic-bezier(.2,1.5,.4,1)` stay (celebrations spring — allowed by animate skill).
- Font: **Manrope only** (400;500;600;700) — Inter/Outfit/Fraunces/Georgia links and stacks are removed everywhere they appear.
- Emoji policy: color emoji used as UI icons are replaced by the icon set; monochrome typographic glyphs (`✓ ✗ ★ ☆ ✦ → ← ↺ ▶ ⏸ ➡ ↗ ×`) stay; emoji inside user-generated content, French course content, and faces deferred to Phase 2 stay (listed in task).
- Copy asserted by tests must not change (see `tests/test_landing.py`).
- Every asset change bumps cache: `?v=` params in `static/index.html` + `sw.js` `CACHE` version + `SHELL` additions.
- `prefers-reduced-motion: reduce` disables all new/changed animation.
- Review flow: direct commits to `main`; screenshots shown to owner in chat; **hard stop after Phase 1** — Phase 2 tasks (13–16) do not start until the owner approves Phase 1.
- Local verification server stays running: `venv/bin/uvicorn main:app --host 127.0.0.1 --port 8765`.
- Test account for screenshots: `uicheck` / `Passw0rd!123` (exists in local DB).

## Review Focus

1. **Removing stat DOM nodes breaks unguarded writers** — `app.js:1310` (`getElementById('xpDisplay').textContent`, unguarded) and `app.js:2333-2334` would throw and kill subsequent app.js execution on XP gain/load. *Pinned by:* Task 7 test asserting `xpDisplay`/`streakDisplay` appear nowhere in `app.js`, plus the Playwright no-console-errors step in Task 11.
2. **`showToolView` title flows to both `innerHTML` and `textContent`** — putting SVG or `&amp;` in a title either leaks markup into the header (`chatTitle.textContent`) or reprints `&amp;` literally (the existing bug). *Pinned by:* Task 1 test (`&amp;` absent from `app.js`) and Task 4 rule: titles stay plain text, icons only via `options.icon` into the `<h2>`.
3. **Emoji sweep misses a site or eats content it shouldn't** — the sweep must remove every table emoji from the three files without touching French course data or user content. *Pinned by:* Task 4 test scanning `index.html`/`app.js`/`learn.js` for the table's emoji with an explicit allowlist; course-content files are outside the sweep (git diff scope check in Task 16).
4. **Font swap shifts layout at mobile width** — Manrope metrics differ from Fraunces/Inter; headers or the header pill row can overflow at 390px (pills are currently `display:none` ≤520px and Task 7 un-hides them). *Pinned by:* Task 5 screenshot + overflow assertion (scrollWidth == clientWidth at 390) repeated for the un-hide in Task 7.
5. **Stale service-worker cache serves old CSS/JS after deploy** — every modified asset needs `?v=` bump + `CACHE`/`SHELL` update or users keep the old look. *Pinned by:* Task 11 verification step: Playwright request log shows `styles.css?v=6` (etc.) and `sw.js` serving `allo-v3`.

---

## PHASE 1 — Foundations (build, verify, screenshot, STOP for owner approval)

### Task 1: Fix `&amp;` tool-title bug

**Files:**
- Modify: `static/app.js:3575` (`'🏅 Rewards &amp; streaks'`), `static/app.js:3685` (`'📚 Exam formats &amp; levels'`)
- Test: `tests/test_ui_refresh.py` (create)

**Interfaces:**
- Produces: none (string fixes only). Task 4 later rewrites these same title strings again (plain text + `options.icon`) — do not add icons here.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_ui_refresh.py
def test_tool_titles_have_no_escaped_ampersand():
    js = open("static/app.js", encoding="utf-8").read()
    assert "&amp; streaks" not in js
    assert "&amp; levels" not in js
    assert "Rewards & streaks" in js
    assert "Exam formats & levels" in js
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -q`
Expected: FAIL (`&amp; streaks` still present)

- [ ] **Step 3: Fix both title strings** — replace `&amp;` with plain `&` (renders correctly in the `<h2>` innerHTML and in `chatTitle.textContent` alike).

- [ ] **Step 4: Run test to verify it passes**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add static/app.js tests/test_ui_refresh.py
git commit -m "fix: tool titles rendered literal &amp; in header textContent"
```

### Task 2: Create the icon set module

**Files:**
- Create: `static/icons.js`
- Modify: `static/index.html:349-352` (script order), `static/sw.js:3-9` (SHELL), `tests/test_ui_refresh.py`
- Test: `tests/test_ui_refresh.py`

**Interfaces:**
- Produces: `window.AlloIcons: Record<string, string>` (icon name → SVG inner markup, `viewBox="0 0 24 24"`, stroke 1.75, `currentColor`); `window.alloIcon(name: string, cls?: string): string` → `<svg class="{cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{markup}</svg>` (returns `''` for unknown names). Consumed by Tasks 3–4, 7, 10.

**Icon inventory (authoritative — draw a 24×24 path for each):**

| name | replaces | sites |
|---|---|---|
| `path` | 🛤️ | sidebar, bottom nav |
| `practice` | 🏋️ | sidebar, bottom nav, tool title |
| `mic` | 🎙️ | sidebar, bottom nav, speaking cards, path node, tool title |
| `chat` | 💬 | sidebar, bottom nav |
| `medal` | 🏅 | sidebar, bottom nav, learn HUD, tool titles |
| `chart` | 📊 📈 📉 | sidebar, practice card, tool titles |
| `search` | 🔎 | sidebar, practice card, learn quick card |
| `doc` | 📝 | sidebar (TEF/TCF), practice card, tool titles |
| `book` | 📚 📖 | sidebar, tool title, path node |
| `flame` | 🔥 | header pill |
| `lock` | 🔒 | path node |
| `unlock` | 🔓 | path node |
| `headphones` | 🎧 | path node |
| `target` | 🎯 | path nodes, learn quick cards |
| `calendar` | 📅 | practice card, tool title, learn quick card |
| `cards` | 🃏 | practice card, tool title |
| `repeat` | 🔄 🔁 | practice card, tool title, learn quick card |
| `pen` | ✏️ | tool content |
| `write` | ✍️ | tool title |
| `bulb` | 💡 | tool content |
| `clipboard` | 📋 | tool content |
| `file` | 📄 📰 | tool title, tool content |
| `speaker` | 🔊 | TTS buttons (app.js ×10, learn.js ×2) |
| `star` | ⭐ | learn HUD |
| `snow` | ❄ | freeze indicators |
| `timer` | ⏱ | exam timer |
| `link` | 🔗 | share/copy actions |
| `download` | 📥 | export actions |
| `door` | 🪪/🚪 | sign-out action if emoji-present |
| `globe` | 🌐 | tool content |
| `sparkle` | ✨ | coach card button (learn.js:1044) |
| `party` | 🎉 | level-up copy |

**ALLOWED (test must not flag):** `✓ ✗ ★ ☆ ✦ → ← ↺ ▶ ⏸ ➡ ↗ × ⚡ ❌` plus faces `🤩 🤖 😠 😊` (feedback copy — removed by Phase 2 Task 14) and `🚪` if used as text. Add to ALLOWED only with a one-line reason.

- [ ] **Step 1: Write the failing test**

```python
import re

EMOJI_SWEEP = ["🛤", "🏋", "🎙", "💬", "🏅", "📊", "🔎", "📝", "📚", "📖",
               "🔥", "🔒", "🔓", "🎧", "🎯", "📅", "🃏", "🔄", "🔁", "✏",
               "✍", "💡", "📋", "📄", "📰", "🔊", "⭐", "❄", "⏱", "🔗",
               "📥", "🌐", "✨", "🎉"]

def test_icons_module_present_and_registered():
    js = open("static/icons.js", encoding="utf-8").read()
    assert "window.AlloIcons" in js and "window.alloIcon" in js
    html = open("static/index.html", encoding="utf-8").read()
    assert 'src="/static/icons.js"' in html
    # icons.js must load before app.js
    assert html.index("icons.js") < html.index('src="/static/app.js"')
    assert "'/static/icons.js'" in open("static/sw.js", encoding="utf-8").read()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py::test_icons_module_present_and_registered -q`
Expected: FAIL (file missing)

- [ ] **Step 3: Implement `static/icons.js`** — IIFE assigning `window.AlloIcons` with every name in the inventory (simple stroke paths, recognisable at 16px) and `window.alloIcon`.

- [ ] **Step 4: Wire load order** — add `<script src="/static/icons.js?v=1"></script>` after `viewport.js` (index.html:349) and before `app.js`; add `'/static/icons.js'` to `sw.js` SHELL.

- [ ] **Step 5: Run test + syntax check**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -q && node --check static/icons.js`
Expected: PASS, no output from node

- [ ] **Step 6: Commit**

```bash
git add static/icons.js static/index.html static/sw.js tests/test_ui_refresh.py
git commit -m "feat: Allo SVG icon set module (icons.js) wired into shell"
```

### Task 3: Sidebar, bottom nav, header/HUD pills → SVG icons

**Files:**
- Modify: `static/index.html` (sidebar `nav-emoji` spans :103-147, bottom nav `nav-glyph` :261-266, header pill 🔥 :179, learn HUD 🏅⭐ :212-215)
- Modify: `static/allo-polish.css:112,115` (`.nav-emoji` → `.nav-icon` sizing rules)
- Test: `tests/test_ui_refresh.py`

**Interfaces:**
- Consumes: `alloIcon(name, cls)` from Task 2 (for the dynamic bits — but sidebar/bottom-nav are static HTML: paste the inline `<svg>` output directly, identical markup to `alloIcon`, so no JS dependency for first paint).
- Produces: CSS class `.nav-icon` (22px) and `.nav-icon.sub`-equivalent (18px) replacing `.nav-emoji`; `.header-pill svg` / `.hud-item svg` sized 15px.

- [ ] **Step 1: Write the failing test**

```python
def test_static_nav_has_no_color_emoji():
    html = open("static/index.html", encoding="utf-8").read()
    allowed = "✓✗★☆✦→←↺▶⏸➡↗×⚡❌"
    for e in EMOJI_SWEEP:
        assert e not in html, f"color emoji {e!r} still in index.html"
    assert "nav-emoji" not in html
    assert 'class="nav-icon"' in html
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py::test_static_nav_has_no_color_emoji -q`
Expected: FAIL

- [ ] **Step 3: Replace the markup** — each `<span class="nav-emoji">X</span>` → `<span class="nav-icon" aria-hidden="true"><svg …>…</svg></span>` using the inventory mapping (inline the exact path data from `icons.js`); bottom nav `nav-glyph` likewise; header pill `🔥` → flame svg; learn HUD `🏅`/`⭐` → medal/star svg (streak/XP pill items themselves are removed in Task 7 — do not remove them here).

- [ ] **Step 4: Update CSS** — rename `.nav-emoji` rules in `allo-polish.css` to `.nav-icon`, add `display:inline-flex; align-items:center` and `svg { width:100%; height:100% }`-style sizing so the 22px/18px boxes hold; add `.header-pill svg, .hud-item svg { width:15px; height:15px; flex:none; }`.

- [ ] **Step 5: Run test**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -q`
Expected: PASS

- [ ] **Step 6: Visual check** — Playwright screenshot of sidebar + header at 1440 and 390 (reuse `/tmp/opencode/verify.js` pattern; save fresh filenames). Confirm icons render, alignment intact.

- [ ] **Step 7: Commit**

```bash
git add static/index.html static/allo-polish.css tests/test_ui_refresh.py
git commit -m "feat: replace sidebar/bottom-nav/header emoji with SVG icon set"
```

### Task 4: Dynamic templates (tool titles, cards, path nodes) → `alloIcon`

**Files:**
- Modify: `static/app.js` (14 `showToolView` title call sites incl. `:1888, 2198, 2259, 2555, 2587, 2613, 2703, 2732, 2800, 2864, 2908, 3575, 3617, 3685, 3722`; practice cards `:2265-2270`; TTS 🔊 buttons ×10; timer ⏱; misc content emoji per inventory)
- Modify: `static/learn.js` (path-node icons `:237-238`, quick cards `:202, 247, 251-252`, speaking cards, TTS ×2, coach button `:1044`)
- Test: `tests/test_ui_refresh.py`

**Interfaces:**
- Consumes: `window.alloIcon(name, cls?)` (Task 2).
- Produces: `showToolView(title, html, options)` gains `options.icon?: string` — renders `<div class="tool-header"><h2>${options.icon ? alloIcon(options.icon, 'tool-icon') : ''}${title}</h2></div>`; **`title` stays plain text** (it also goes to `chatTitle.textContent`). All other call sites keep their exact signatures.

- [ ] **Step 1: Write the failing test**

```python
def test_js_files_have_no_color_emoji_outside_allowlist():
    allowed = "✓✗★☆✦→←↺▶⏸➡↗×⚡❌🤩🤖😠😊"   # faces deferred to Phase 2
    for path in ("static/app.js", "static/learn.js"):
        src = open(path, encoding="utf-8").read()
        for e in EMOJI_SWEEP:
            if e in allowed:
                continue
            assert e not in src, f"{e!r} still in {path}"

def test_showtoolview_titles_are_plain_text_with_icon_option():
    js = open("static/app.js", encoding="utf-8").read()
    assert "options.icon" in js
    # no emoji remains glued into title literals (spot-check the two bug sites)
    assert "showToolView('Rewards & streaks'" in js
    assert "showToolView(`📝" not in js and "showToolView('📝" not in js
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py::test_js_files_have_no_color_emoji_outside_allowlist -q`
Expected: FAIL

- [ ] **Step 3: Add `options.icon` to `showToolView`** (`static/app.js:1382`) per Interfaces; pass `icon: 'medal'` etc. at each title call site while stripping emoji from the title literals (mapping table in Task 2). Template-literal titles like `` `📝 ${testType} Exam` `` → `` `${testType} Exam` `` + `icon: 'doc'`.

- [ ] **Step 4: Sweep cards, path nodes, TTS, timer** — practice-card `<span>emoji</span>` → `<span class="card-icon">${alloIcon('chart')}</span>`; `learn.js:237` icon ladder → `alloIcon('mic'|'headphones'|'target'|'book'|'lock')`; quick/speaking cards likewise; 🔊 buttons → `alloIcon('speaker')` with the button's existing label text kept; ⏱ → `alloIcon('timer')`; inventory `pen/write/bulb/clipboard/file/globe/sparkle/party/link/download/snow/flame` sites per table.

- [ ] **Step 5: Run tests + syntax**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -q && node --check static/app.js && node --check static/learn.js`
Expected: PASS, no node output

- [ ] **Step 6: Visual check** — Playwright: open Practice grid, one path view, a tool title (Rewards), TTS button; screenshots at 1440.

- [ ] **Step 7: Commit**

```bash
git add static/app.js static/learn.js tests/test_ui_refresh.py
git commit -m "feat: alloIcon across tool titles, cards, path nodes; titles plain text"
```

### Task 5: Manrope everywhere

**Files:**
- Modify: `static/index.html:22` (font link), `static/styles.css:33-34`, `static/allo-polish.css:34-35`, `static/admin.html` (add font link), `static/admin.css:22` + Georgia sites (`:35,66,71,77,89,123,132,133`)
- Test: `tests/test_ui_refresh.py`

**Interfaces:**
- Produces: `--font-sans: 'Manrope', -apple-system, …` and `--font-display: 'Manrope', …` (same family; display = weight contrast only). No other file references Fraunces/Outfit/Inter directly — `grep -rn "Fraunces\|Outfit\|Inter" static/*.css static/*.html` must return nothing after this task (excluding word matches inside French text).

- [ ] **Step 1: Write the failing test**

```python
def test_manrope_only():
    app_html = open("static/index.html", encoding="utf-8").read()
    assert "family=Manrope" in app_html
    for banned in ("Fraunces", "Outfit", "family=Inter"):
        assert banned not in app_html
    admin_html = open("static/admin.html", encoding="utf-8").read()
    assert "family=Manrope" in admin_html
    admin_css = open("static/admin.css", encoding="utf-8").read()
    assert "Georgia" not in admin_css and "Inter" not in admin_css
    for css in ("static/styles.css", "static/allo-polish.css"):
        src = open(css, encoding="utf-8").read()
        assert "Fraunces" not in src and "'Inter'" not in src and "'Outfit'" not in src
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py::test_manrope_only -q`
Expected: FAIL

- [ ] **Step 3: Swap** — index.html link → `https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700&display=swap`; `--font-sans`/`--font-display` in `styles.css` and `allo-polish.css` → Manrope stacks; add the same link to `admin.html` `<head>`; `admin.css` `font-family: Inter,…` → Manrope stack, all `Georgia, … serif` → `inherit`/Manrope stack (headings keep their font-weight). Then grep-sweep: `grep -rn "Fraunces\|Outfit\|'Inter'\|Georgia" static/*.css static/*.html` → only expected leftovers (none).

- [ ] **Step 4: Run test**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -q`
Expected: PASS

- [ ] **Step 5: Mobile overflow check** — Playwright at 390×844 on `/login` and `/app`: `document.documentElement.scrollWidth === document.documentElement.clientWidth`; screenshot both.

- [ ] **Step 6: Commit**

```bash
git add static/index.html static/styles.css static/allo-polish.css static/admin.html static/admin.css tests/test_ui_refresh.py
git commit -m "feat: Manrope replaces Inter/Outfit/Fraunces/Georgia across app and admin"
```

### Task 6: Motion tokens — ban browser-default easings

**Files:**
- Modify: `static/styles.css:35-37` (add tokens next to `--transition-*`), and easing keywords in `static/styles.css` (`:118,125,1318` + `--transition-*` values), `static/app-theme.css` (`:271,334,340,631`), `static/allo-polish.css` (`:163,166,314,420,463,477,514` etc.), `static/learn.css`
- Test: `tests/test_ui_refresh.py`

**Interfaces:**
- Produces (in `styles.css :root`): `--ease: cubic-bezier(0.22, 1, 0.36, 1);` `--ease-in-out: cubic-bezier(0.45, 0, 0.55, 1);` `--ease-in: cubic-bezier(0.55, 0, 1, 0.45);` — usable from all four stylesheets (styles.css loads first).

**Mapping:** `ease-out` → `var(--ease)`; `ease-in-out` → `var(--ease-in-out)` (infinite loops) or `var(--ease)` (one-shot entrances — pick by whether the animation repeats); `ease-in` → `var(--ease-in)` (confetti fall only); `cubic-bezier(0.4, 0, 0.2, 1)` → `var(--ease)`; `linear` stays **only** on `visibility`/`opacity`-delay transitions. Spring beziers (`cubic-bezier(.2,1.5,…)` etc.) stay.

- [ ] **Step 1: Write the failing test**

```python
import re

def test_no_browser_default_easings_in_app_css():
    for css in ("static/styles.css", "static/app-theme.css",
                "static/allo-polish.css", "static/learn.css"):
        src = open(css, encoding="utf-8").read()
        assert "ease-in-out" not in src, css
        # bare `ease` keyword, not part of --ease / var(--ease / ease-in-out
        assert not re.search(r"(?<![-\w])ease(?![\w-])", src), css
        # bare `linear`, allowed only on visibility-delay lines
        for m in re.finditer(r"(?<![-\w])linear(?![\w-])", src):
            line = src[src.rfind("\n", 0, m.start()) + 1:src.find("\n", m.end())]
            assert "visibility" in line or "0s" in line, f"{css}: {line.strip()}"

def test_ease_tokens_defined():
    src = open("static/styles.css", encoding="utf-8").read()
    for token in ("--ease: cubic-bezier(0.22, 1, 0.36, 1)",
                  "--ease-in-out: cubic-bezier(0.45, 0, 0.55, 1)",
                  "--ease-in: cubic-bezier(0.55, 0, 1, 0.45)"):
        assert token in src
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -k ease -q`
Expected: FAIL (`ease-in-out` present, tokens missing)

- [ ] **Step 3: Add the three tokens** to `styles.css :root` beside `--transition-*`; rewrite `--transition-fast/base/slow` to use `var(--ease)`.

- [ ] **Step 4: Sweep the four stylesheets** per the mapping above (grep `ease` in each; every hit either becomes a token reference, a spring (keep), or a visibility-delay `linear` (keep)).

- [ ] **Step 5: Run tests**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -k ease -q`
Expected: PASS

- [ ] **Step 6: Reduced-motion sanity** — Playwright with `reducedMotion: 'reduce'` on `/app`: sample `getComputedStyle` of `.app-mascot` → `animationName` is `none` or a rule inside an existing `prefers-reduced-motion` block (existing guards at `app-theme.css:347,581,930`, `allo-polish.css:517`, `learn.css:109` must still cover the animations we touched — extend a guard if a swept animation escapes it).

- [ ] **Step 7: Commit**

```bash
git add static/styles.css static/app-theme.css static/allo-polish.css static/learn.css tests/test_ui_refresh.py
git commit -m "feat: base-curve motion tokens; ban browser-default easings in app CSS"
```

### Task 7: Stat dedupe — header pills are canonical

**Files:**
- Modify: `static/index.html` (learn HUD streak/XP items :211-212; sidebar footer `xp-display`/`streak-display` :162-163; keep `accuracy-display` :164), `static/allo-polish.css:207` (remove `display:none` for `.header-pill` ≤520px), `static/app.js:1309-1312` (`updateXP`), `static/app.js:2333-2334` (`loadUser`)
- Test: `tests/test_ui_refresh.py`

**Interfaces:**
- Consumes: nothing new.
- Produces: DOM ids that remain — `topStreak`, `topXp`, `topAvatar`, `learnBadges`, `learnStars`, `accuracyDisplay`. DOM ids **removed** — `xpDisplay`, `streakDisplay`, `learnXp`, `learnStreak`. `updateXP(xp)` keeps its signature but only writes `topXp` (guarded). `loadUser` writes only `accuracyDisplay` (guarded) from the three-stat block.

**Rationale (builder's call, per spec):** header pills (streak + XP) are visible in every view including mobile once un-hidden; learn HUD keeps badges + stars (unique); sidebar footer keeps accuracy (unique metric). No stat is shown twice.

- [ ] **Step 1: Write the failing test**

```python
def test_stats_deduped():
    html = open("static/index.html", encoding="utf-8").read()
    for gone in ('id="xpDisplay"', 'id="streakDisplay"', 'id="learnXp"', 'id="learnStreak"'):
        assert gone not in html, gone
    for kept in ('id="topXp"', 'id="topStreak"', 'id="learnBadges"', 'id="learnStars"', 'id="accuracyDisplay"'):
        assert kept in html, kept
    js = open("static/app.js", encoding="utf-8").read()
    assert "xpDisplay" not in js and "streakDisplay" not in js and "learnXp" not in js
    css = open("static/allo-polish.css", encoding="utf-8").read()
    # the ≤520px pill-hiding rule is gone (pills are now the canonical stats)
    assert ".header-pill { display: none; }" not in css
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py::test_stats_deduped -q`
Expected: FAIL

- [ ] **Step 3: Remove DOM nodes** — learn HUD streak + XP `.hud-item`s; sidebar footer `xp-display` + `streak-display` spans (footer keeps accuracy only).

- [ ] **Step 4: Fix JS writers** — `app.js:1309-1312`: `updateXP` writes only `topXp` (keep `if (topXp)` guard); `app.js:2333-2334`: delete the two lines, guard `accuracyDisplay`. Sweep for any other references: `grep -n "xpDisplay\|streakDisplay\|learnXp\|learnStreak" static/*.js` → zero.

- [ ] **Step 5: Un-hide header pills on mobile** — remove the `@media (max-width: 520px) { .header-pill { display: none; } }` rule (`allo-polish.css:207`); if the 390px screenshot shows crowding, shrink pill padding at ≤520px instead of hiding.

- [ ] **Step 6: Run tests**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -q`
Expected: PASS

- [ ] **Step 7: Visual + console check** — Playwright 1440 and 390 on `/app`: screenshot; assert no page errors (`page.on('pageerror')` collection must be empty) after loading and after clicking Practice → Rewards; assert 0px horizontal overflow at 390.

- [ ] **Step 8: Commit**

```bash
git add static/index.html static/allo-polish.css static/app.js tests/test_ui_refresh.py
git commit -m "feat: single-source stats — header pills canonical, duplicate rows removed"
```

### Task 8: Remove duplicate Practice-grid entries

**Files:**
- Modify: `static/app.js:2266-2267` (My Progress + Level Check practice cards)
- Test: `tests/test_ui_refresh.py`

**Interfaces:**
- Produces: nothing consumed later. Sidebar keeps both entries (`index.html:123,127`); learn-home quick cards (`learn.js:202`) stay (dashboard shortcuts, different surface — builder's call per spec).

- [ ] **Step 1: Write the failing test**

```python
def test_practice_grid_has_no_duplicate_nav_cards():
    js = open("static/app.js", encoding="utf-8").read()
    assert '<button class="practice-card" data-action="show-adaptive-analysis">' not in js
    assert '<button class="practice-card" data-action="learn-placement">' not in js
    html = open("static/index.html", encoding="utf-8").read()
    assert 'data-action="show-adaptive-analysis"' in html   # sidebar keeps them
    assert 'data-action="learn-placement"' in html
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py::test_practice_grid_has_no_duplicate_nav_cards -q`
Expected: FAIL

- [ ] **Step 3: Delete the two practice-card buttons** from the Practice hub markup in `app.js`.

- [ ] **Step 4: Run test**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -q && node --check static/app.js`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add static/app.js tests/test_ui_refresh.py
git commit -m "fix: drop duplicate My Progress / Level Check cards from Practice grid"
```

### Task 9: Admin panel → Allo brand

**Files:**
- Modify: `static/admin.css` (`:root` tokens :3-12, hardcoded greens/shadows :46-47,75,83,92,123,132-133, button/tab/link colors throughout)
- Test: `tests/test_ui_refresh.py`

**Interfaces:**
- Produces: token mapping — `--admin-ink: #10241F → #1D1815`; `--admin-muted: #64746D → #6E655C`; `--admin-line: #E4EAE4 → #EAE2D5`; `--admin-paper: #FBFCF9 → #FDFBF7`; `--admin-green: #225B46 → #7C2D3F` (wine); `--admin-green-dark: #153F31 → #5E2130`; `--admin-gold: #B18B45 → #C0934A`. **Keep semantic status colors:** `.status-good` green and `.status-bad` red stay (health/bad are meanings, not brand). Layout, tabs, forms, security copy untouched. Logo lockup already present (`admin.html:19,49`).

- [ ] **Step 1: Write the failing test**

```python
def test_admin_on_brand():
    css = open("static/admin.css", encoding="utf-8").read()
    assert "#7C2D3F" in css and "#5E2130" in css      # wine present
    assert "#225b46" not in css.lower()               # old green gone
    assert "rgba(34,91,70" not in css                 # old green shadows gone
    assert "#2c7a56" in css                           # semantic status-good kept
    # structure untouched
    html = open("static/admin.html", encoding="utf-8").read()
    for s in ("data-section=\"ai\"", "data-section=\"security\"",
              "Protected admin session", "Admin sign in"):
        assert s in html
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py::test_admin_on_brand -q`
Expected: FAIL

- [ ] **Step 3: Retokenize `admin.css`** per the mapping (replace both the `:root` values and every hardcoded old-green hex/rgba in shadows, button hovers, tab actives, level tokens, course cards); Georgia already removed in Task 5.

- [ ] **Step 4: Run test + admin suite**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py tests/test_admin.py -q`
Expected: PASS (admin behavior tests unaffected)

- [ ] **Step 5: Visual check** — Playwright screenshot of `/allo-admin` (login card — MFA blocks the dashboard, login view is the verifiable surface) at 1440; confirm wine button, Manrope heading, cream paper.

- [ ] **Step 6: Commit**

```bash
git add static/admin.css tests/test_ui_refresh.py
git commit -m "feat: admin panel on Allo brand palette (structure untouched)"
```

### Task 10: Pip in Rewards empty state

**Files:**
- Modify: `static/app.js:3601` (empty-ledger branch), `static/app-theme.css` (add `.reward-empty-mascot` rule near `.reward-stat` :282)
- Test: `tests/test_ui_refresh.py`

**Interfaces:**
- Produces: `.reward-empty-mascot { width: 72px; height: auto; display: block; margin: 0 auto 6px; }` — reuses `mascot-float` only if it's already inside a reduced-motion guard (it is: `allo-polish.css:420` + guard `:517`); otherwise plain static image. Copy string `"No activity yet — send your first message!"` **unchanged** (only wrapped).

- [ ] **Step 1: Write the failing test**

```python
def test_rewards_empty_state_has_pip():
    js = open("static/app.js", encoding="utf-8").read()
    assert "reward-empty-mascot" in js
    assert "/static/mascot.svg" in js.split("reward-empty-mascot")[1][:200]
    assert "No activity yet — send your first message!" in js  # copy preserved
    css = open("static/app-theme.css", encoding="utf-8").read()
    assert ".reward-empty-mascot" in css
```

- [ ] **Step 2: Run test to verify it fails**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py::test_rewards_empty_state_has_pip -q`
Expected: FAIL

- [ ] **Step 3: Implement** — wrap the empty `<li>` content: `<div class="reward-empty"><img class="reward-empty-mascot" src="/static/mascot.svg" alt="" aria-hidden="true"><li>…</li></div>` — keep it valid inside the existing `<ul class="reward-ledger">` (img + text inside the `li`, or restructure to `li > div`; choose whichever keeps the ledger list semantics clean). Add the CSS rule.

- [ ] **Step 4: Run test**

Run: `venv/bin/python -m pytest tests/test_ui_refresh.py -q && node --check static/app.js`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add static/app.js static/app-theme.css tests/test_ui_refresh.py
git commit -m "feat: Pip greets the Rewards empty state"
```

### Task 11: Phase 1 verification, cache bump, progress log — **THEN STOP**

**Files:**
- Modify: `static/index.html` (`?v=` bumps: `styles.css?v=5→6`, `app-theme.css?v=3→4`, `learn.css?v=1→2`, `allo-polish.css?v=1→2`, `app.js?v=10→11`, `learn.js?v=1→2`, `icons.js?v=1`), `static/sw.js` (`CACHE 'allo-v2' → 'allo-v3'`), `progress.html` (new activity-log entry)
- Test: full suites

- [ ] **Step 1: Bump caches** — the `?v=` list above + `sw.js` `CACHE = 'allo-v3'` (SHELL already gained `icons.js` in Task 2).

- [ ] **Step 2: Full test suites**

Run: `venv/bin/python -m pytest tests/ -q` (expect 199 + the new `test_ui_refresh` tests, all green)
Run: `node --check static/icons.js && node --check static/app.js && node --check static/learn.js && node tests/test_cache.js`
Expected: all pass

- [ ] **Step 3: Playwright verification pass** (fresh filenames, e.g. `/tmp/opencode/p1-*.png`) — script asserts and screenshots:
  - `/` landing still perfect (fonts, no overflow) at 1440 + 390
  - `/login` at 1440 + 390 — new Pip, Manrope, no overflow
  - `/app` logged-in as `uicheck`: sidebar icons, header pills (incl. 390 — pills visible), Practice grid, Rewards empty state (new Pip), tool title (Rewards header shows `&`, not `&amp;`)
  - request log: `styles.css?v=6`, `app.js?v=11` actually requested
  - `pageerror` listener empty across all navigation
  - `reducedMotion: 'reduce'` on `/app`: mascot `animationName` disabled

- [ ] **Step 4: Add progress.html entry** — activity-log `<li>` describing Phase 1 (icon set, Manrope, motion tokens, stat dedupe, admin brand, Pip empty state, bug fixes; skill sources; test counts).

- [ ] **Step 5: Commit + push**

```bash
git add -A
git commit -m "Phase 1: app/admin foundations refresh — icons, Manrope, motion tokens, stat dedupe, admin brand"
git push
```

- [ ] **Step 6: HARD GATE — show the owner** the screenshot set + test results in chat and stop. Phase 2 does not begin until the owner says go.

---

## PHASE 2 — Screens (only after owner approves Phase 1)

### Task 12: Home/path — the game spine

**Files:**
- Modify: `static/learn.js` (path/hero rendering — `renderLearn`/home sections around `:192-252`), `static/index.html` (welcome block :224-230 if touched), `static/learn.css`, `static/app-theme.css`
- Test: `tests/test_ui_refresh.py` (add copy/structure assertions)

**Intent (spec §Phase 2.1):** mission path is the visual spine; one prominent daily-goal element (the existing "0/50 XP today" bar stays THE goal element — nothing else may duplicate it); clearer Continue hierarchy (one primary button, rest secondary); Pip greeting state — reuse `mascot.svg` with a landing-style greeting bubble (time-of-day copy already exists: "Bon après-midi"), load-in only, base curve, reduced-motion guarded. Copy: no banned filler (unslop), tested strings untouched.

- [ ] **Step 1: Write failing structure tests** (assert: exactly one `.daily-goal`-style element rendered; greeting includes `<img …mascot.svg`; `Continue` is the only `.btn-primary`/primary-styled button in the hero; no scroll-animation classes added — grep `IntersectionObserver|scroll-reveal` absent from learn.js).
- [ ] **Step 2: Run to verify fail.**
- [ ] **Step 3: Implement** the hierarchy + Pip greeting (CSS layout in `learn.css`, template changes in `learn.js`).
- [ ] **Step 4: Run tests + `node --check static/learn.js`.**
- [ ] **Step 5: Screenshots** 1440 + 390, overflow check, pageerror empty.
- [ ] **Step 6: Commit** `feat: home path as game spine with Pip greeting`.

### Task 13: Lesson session + checkpoint feedback states

**Files:**
- Modify: `static/learn.js` (session card, checkpoint renderer `:858-870`, coach card `:1044,1150`), `static/styles.css` (`.quiz-feedback` :1869-1878, `.exercise-feedback` :1961), `static/app-theme.css` (if token additions needed)
- Test: `tests/test_ui_refresh.py`

**Intent (spec §Phase 2.2):** correct/incorrect/checkpoint states visually distinct — use existing `--correct: #52745E` / `--incorrect: #B44444` vars (flat fills + icon from icon set, entrance on `var(--ease)` ~200ms, no bounce); Pip appears in existing coach moments (coach card gets the mascot img + `alloIcon('sparkle')` on the button — replace the `✨` deferred in Task 4's allowlist). Server checkpoint logic (70% gate, unlock) untouched.

- [ ] **Step 1: Write failing tests** (feedback elements carry state classes + icon; `mascot.svg` present in coach card markup; no `ease-in-out` in the new rules — covered by Task 6 test which must stay green).
- [ ] **Step 2: Run to verify fail.**
- [ ] **Step 3: Implement feedback-state styling + coach Pip.**
- [ ] **Step 4: Run tests + node checks.**
- [ ] **Step 5: Drive a real lesson in Playwright** (login `uicheck` → Continue → answer via `data-correct` buttons → screenshot each feedback state + checkpoint + coach card). Assert no pageerrors.
- [ ] **Step 6: Commit** `feat: distinct lesson feedback states with Pip coach moments`.

### Task 14: Exam surfaces — same treatment

**Files:**
- Modify: `static/app.js` (mock-test/quiz/exercise/writing result + feedback markup), `static/styles.css` (quiz/exercise feedback shared with Task 13 — coordinate: Task 13 owns the base rules, Task 14 applies them to exam markup), `tests/test_ui_refresh.py`
- Remove from Task 4 allowlist: faces `🤩 🤖 😠 😊` (replace with icon-set or neutral copy)

**Intent (spec — owner said "everything"):** TEF/TCF mock + placement/writing surfaces get the same feedback-state treatment as lessons; timer keeps `alloIcon('timer')`; no exam content changes (no real TEF/TCF questions exist — out of scope anyway).

- [ ] **Step 1: Failing tests** — faces gone from `app.js` (allowlist updated); exam result blocks use the same state classes as lesson feedback.
- [ ] **Step 2: Run to verify fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run tests + `node --check static/app.js`.**
- [ ] **Step 5: Screenshots** — open mock-test intro + a vocab quiz feedback + writing view (surfaces reachable without starting a full timed exam); pageerror empty.
- [ ] **Step 6: Commit** `feat: exam surfaces share the lesson feedback-state system`.

### Task 15: Rewards — game surface

**Files:**
- Modify: `static/app.js` (rewards render `:3575-3610`), `static/app-theme.css` (`.reward-badge`, `.reward-stat`, `.reward-ledger` :282-296), `tests/test_ui_refresh.py`

**Intent (spec §Phase 2.3):** earned vs locked visually distinct — earned: gold border + medal icon filled; locked: muted + `alloIcon('lock')` (replace the `☆` star text); celebration on XP gain reuses existing `mascot-celebrate`/`mascot-jump` (already wired via `updateXP`) — verify easing is token-based (Task 6) and reduced-motion guarded; empty state already has Pip (Task 10) — add the nudge copy + a primary "Start your first lesson" button (`data-action="learn-go-path"` — existing action, no new mechanics).

- [ ] **Step 1: Failing tests** — locked badges render `lock` icon (assert `alloIcon('lock'` near `reward-badge` construction); empty state has a `learn-go-path` button; celebration classes present; no banned copy words (reuse unslop banned-word list for the new strings).
- [ ] **Step 2: Run to verify fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run tests + node checks.**
- [ ] **Step 5: Screenshots** — Rewards at 1440 + 390 with earned + locked badges visible (see seeding below), empty state on a fresh account.
- [ ] **Step 6: Commit** `feat: rewards read as a game surface — earned/locked states, Pip nudge`.

**Seeding for screenshots (both tasks):** drive one real lesson via Playwright as `uicheck` (Continue → click buttons with `data-correct="true"` → pass checkpoint) to earn `first_steps` and some XP; accept streak 0 / rest locked — that contrast IS the earned-vs-locked proof. No DB surgery, no reward-logic changes.

### Task 16: Phase 2 verification, cache bump, progress log, push

- [ ] **Step 1: Bump** `?v=` for every file touched in Tasks 12-15 + `sw.js` `CACHE 'allo-v3' → 'allo-v4'`.
- [ ] **Step 2: Full suites** — `venv/bin/python -m pytest tests/ -q` (all green incl. `test_ui_refresh`), `node --check static/*.js`, `node tests/test_cache.js`.
- [ ] **Step 3: Full Playwright pass** — landing / login / app home / lesson+feedback / exam surfaces / rewards at 1440 + 390; zero overflow, zero pageerrors, reduced-motion honored, `?v=` requests verified.
- [ ] **Step 4: Scope check** — `git diff --stat` shows no changes under course content, `engine/`, API routes, or `docs/superpowers/` history files (progress.html entry append-only).
- [ ] **Step 5: progress.html entry + commit + push.**
- [ ] **Step 6: Report to owner** with screenshot set.
