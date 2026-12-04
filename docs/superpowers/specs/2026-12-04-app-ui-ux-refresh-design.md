# App & Admin UI/UX Refresh — Design

Date: 2026-12-04
Status: owner answered open questions 2026-12-04 (hard stop after Phase 1; exam surfaces in scope); awaiting final approval
Scope: presentation layer only (HTML/CSS/JS visuals, icons, type, motion, layout). No changes to game/reward mechanics.

## Intent and why

The landing page was just rebuilt to a high standard (unslop / impeccable / animate / landing-page-design skills, commit `cecb640` + `b20849f`). The app and admin panel now look like a different product: three font families (Inter/Outfit/Fraunces), ~25 emoji used as icons, stats shown three times, an unescaped `&amp;` bug in the rewards header, a green/Georgia admin theme with no brand tie-in, and Pip absent from Rewards/Practice/celebration moments. The owner wants the in-app experience to hold the same bar as the landing — while remaining a working game and reward system — using the skills installed today (`landing-page-design`, `figma-designer`, plus previously installed `unslop`, `impeccable`, `animate`, `logo-design`).

## Goals

- One coherent visual system across landing, app, and admin: Manrope typography, Tailwind type-scale steps, brand palette (wine `#7C2D3F`, gold `#E9CD97`, cream surfaces), Allo logo, Pip.
- Replace all emoji-as-icons with one consistent inline-SVG icon set.
- Fix known defects: `Rewards &amp; streaks` unescaped entity (`app.js:3575`), triple-duplicated stat displays, duplicate nav entries (My Progress / Level Check in sidebar *and* Practice grid).
- Make Pip a real in-app character: greeting, encouragement, celebration states on Home, Lesson, Rewards (presence only — no new mechanics).
- Redesign the three highest-impact screens (Home/path, Lesson, Rewards) for clear game hierarchy on top of the polished foundations.
- Align the admin panel to the Allo brand (logo, palette, type) without changing its structure or security posture.
- Every change verified: screenshots at 1440/390, `prefers-reduced-motion` respected, 199 pytest + Node tests stay green.

## Non-goals / anti-goals

- No changes to XP, streak, freeze, badge, unlock, checkpoint, referral, or payment logic (presentation only; `engine/rewards.py`, API routes untouched).
- No new frameworks, no build step — plain CSS/JS as the project already does it.
- No scroll-reveal animations on the landing (owner decision stands) and no scroll-driven reveals added to the app either; load-in and interaction feedback only.
- No real TEF/TCF exam content, no production payment work.
- No Figma round-trip (`figma-designer` skill exists but there is no Figma file/MCP in this workflow — noted so it isn't half-used).
- Admin panel: restyle only. No new admin features, no changes to MFA/session/route-protection behavior.
- Don't touch French course content, `progress.html` history entries (append only), `.kimchi/`, `docs/superpowers/` history.

## Constraints

- Vanilla FastAPI + static files; tests assert on specific copy strings (`tests/test_landing.py`, others) — copy in tested strings must not change.
- Service worker cache must bump on asset changes (`sw.js` CACHE + `?v=` params) — pattern established in `b20849f`.
- Skill rules that apply: B1 no Inter (Manrope), B7 base curve `cubic-bezier(0.22,1,0.36,1)` for entrances / symmetric `cubic-bezier(0.45,0,0.55,1)` for continuous loops (the token added in `b20849f`), font sizes snap to Tailwind scale with paired line heights, button padding on spacing tokens, active `scale(0.98)` state, flat colors over gradients, reduced-motion guards.
- Landing must stay verifiable at `http://127.0.0.1:8765/` (local server already running; keep it up).

## Approaches considered

- **A — Polish pass only:** fix bugs, icons, fonts, motion, dedupe stats, restyle admin. Safe, fast; screens keep current layout so the "game" feel doesn't improve much.
- **B — Screen redesign directly:** highest impact but builds on unfixed foundations (emoji icons, Inter, noisy stats), so rework would be wasted.
- **C — Phased A→B (chosen):** foundations first, then redesign Home, Lesson, Rewards on top. Each phase ships and verifies independently; the polish pass makes the redesign cheaper. Owner picked C.

## Phase 1 — Foundations (approach A)

1. **Defect fixes**
   - `app.js:3575`: render `Rewards & streaks` correctly (strip/avoid `&amp;` in tool-view titles).
   - Dedupe stats: keep the compact header pills (streak/XP) as the single source; remove the second stat row; sidebar footer keeps XP/accuracy only if not redundant after review (builder's call, note in PR).
   - Resolve duplicate nav: sidebar keeps "My Progress" and "Level check"; Practice grid links to the same views (no second entry point) — exact treatment builder's call.
2. **Typography:** swap app font links to Manrope (400;500;600;700), retire Inter/Outfit/Fraunces from `index.html` font link; map `--font-sans`/`--font-display` in `app-theme.css` to Manrope (display = 600/700 weight, same family — one family, weight contrast). Georgia in `admin.css` maps to Manrope too. Snap visible font sizes to the Tailwind scale where touched.
3. **Icon set:** build one inline-SVG set (24×24, 1.75px stroke, currentColor) covering the ~25 emoji use-sites in `index.html` sidebar, `app.js` tool views, `learn.js` path nodes/practice cards. Emoji removed from those sites. (Emoji inside user-generated content or French course content stays.)
4. **Motion:** replace banned easings in `app-theme.css`/`styles.css`/`allo-polish.css`/`learn.css` with the base curve tokens; keep existing reduced-motion guards; no new scroll animation.
5. **Admin restyle:** `admin.css` → wine/gold palette, Manrope, logo lockup already present; keep layout, tabs, forms, security copy exactly as-is.
6. **Pip presence (light):** ensure the shared mascot renders correctly at all existing sizes (already verified for auth/loader/hero/session); add Pip to Rewards empty state only in this phase (small, low-risk).

## Phase 2 — Screen redesign (approach B on new foundations)

1. **Home / path:** make the mission path the visual spine — clearer "Continue" hierarchy, daily-goal progress as one prominent element (replacing duplicate stat displays), Pip greeting state (time-of-day + first-lesson nudge). Copy stays tested-safe; new copy avoids banned filler (unslop rules).
2. **Lesson session + exam surfaces (owner: "everything"):** tighten the shared `.session-card` shell in `learn.js` (all lesson/placement/speaking flows inherit it) — feedback states (correct/incorrect/checkpoint) get distinct, skill-compliant color/motion treatment; Pip appears in the coach/encouragement moments that already exist in copy ("Pip is preparing your lesson…", coach card). Then apply the same feedback-state treatment to the separate TEF/TCF mock-test and writing-task markup in `app.js` (double the surface; verification matrix covers both trees).
3. **Rewards:** turn the stat cards/badges into a game surface — earned vs locked states visually distinct, celebration moment reusing the existing `mascot-celebrate`/`mascot-jump` patterns (eased with base curve), Pip in empty state ("No activity yet" → Pip nudging first action).
4. **Verification per screen:** Playwright screenshots at 1440/390, reduced-motion pass, full test suite, cache bump, progress.html entry, commit/push.

## What's left to the builder

- Exact icon SVG choices per site; final stat-row dedupe treatment; exact Home layout composition; any micro-copy not covered by test assertions.
- All verification steps listed above.

## Builder-check round (2026-12-04)

Reviewer flagged four points. Resolved as follows:

**Settled by the builder (calls, check while reading):**
- **Pip art:** no new poses or generated art. Every Pip moment reuses the single `static/mascot.svg` via CSS scale/position/animation (consistent with everything so far). Small sizes (32–48px coach-card placements) are tested for legibility during implementation; if full-body Pip doesn't read that small, the moment uses a larger placement rather than new art.
- **Screenshot data:** local dev accounts only — the existing `uicheck` account plus a seeded account (XP/badges earned by doing lessons or direct local DB seeding for unreachable states such as multi-day streaks). No owner credentials needed; nothing reward-mechanic-related is altered.
- **Review flow:** direct commits to `main` with screenshots shown to the owner in chat after each phase — matches all established repo convention (no PRs, no CI).

**Questions for the owner:** see below.

## Open questions for the owner — answered 2026-12-04

1. **Gating: HARD STOP after Phase 1.** Phase 2 does not start until the owner explicitly approves Phase 1 (screenshots + test results shown, owner says go).
2. **Lesson scope: everything.** Phase 2 covers the shared lesson card in `learn.js` **and** the TEF/TCF mock-test and placement exam surfaces in `app.js` — the full feedback-state treatment across all learning/exam flows.
