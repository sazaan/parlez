# Allo Nova-Style Landing — Design

Date: 2026-12-06
Status: awaiting owner approval. Adapted from the owner-supplied Nova Agent prompt: same page system and motion, Pip in the 3D role.

## Intent

Rebuild the Allo landing in the Nova Agent register: warm paper ground with thin grid guides, a fixed full-screen 3D Pip that changes pose as the visitor scrolls, three story sections (Intro, Product, Reviews), mono labels and a quiet tab carousel. The visitor should see a product that feels designed rather than templated, and still be able to reach the same `/signup` conversion and the same honest course, pricing and legal information.

## Scope

Replace the current two-scene SVG hero with the three Nova-style sections. Keep and restyle the existing features, course path, pricing, final CTA and legal footer. Keep every string asserted by `tests/test_landing.py`, the `/signup` CTAs, skip link, nav destinations and legal detail. No changes to app, admin, backend or game mechanics.

## Goals

- Fixed transparent full-screen canvas with a 3D Pip built in three.js from rounded boxes, cylinders and a generated face canvas. No images or video.
- Scroll blends Intro → Product → Reviews camera states, with pointer sway and idle bob. Face switches to a quote mark in Reviews.
- Nova chrome: 30px top bar that dismisses on scroll or ×, 52px translucent nav, 17/50/83% grid guides, right rail with section label, mono uppercase labels.
- Intro with auto-typing prompt box, hairline rule, feature list, gradient-outlined two-line headline, sub line and scroll cue.
- Product with a 10-tab strip sliding every 2.4s and a two-line `Your Gateway / To French` headline.
- Reviews with header strip, quote, previous/next arrows with fade-swap, and a ghost of the next quote past the 83% guide.
- Section reveals: `.rv` blocks fade and rise 26px on first view, staggered, using `cubic-bezier(.2,.7,.2,1)`.
- Mobile ≤900px: guides, menu, pad cell, rail, feature list and ghost hidden; readability backing under text that overlaps Pip.

## Non-goals / anti-goals

- No fictional people, companies, prices or statistics. Reviews use Pip's own voice as clearly labelled product notes, not invented endorsements.
- No CDN runtime dependency: vendor three.js 0.160.0 core, RoundedBoxGeometry and RoomEnvironment under `static/vendor/three/`, and IBM Plex Mono woff2 locally.
- No scroll-reveal ban from the earlier landing spec applies here — this request explicitly asks for reveals and supersedes it.
- No new framework, no build step, no gradients on page surfaces (the gradient is only on brand mark, headline outlines and Pip's face ring).

## Constraints

- Type: Manrope for headings/body (existing Allo brand), IBM Plex Mono for all small uppercase labels. No Schibsted Grotesk, Inter or Open Sans. Sizes snap to the Tailwind scale with paired line heights.
- Palette (builder call, owner may correct): Nova paper `#efece6`, ink `#141414`, dim `rgba(20,20,20,.5)`, grid `rgba(20,20,20,.09)`, conic brand gradient from the prompt. Allo wine `#7C2D3F` stays for the primary CTA so the product keeps its brand tie.
- Allo copy pinned by tests must remain verbatim; secondary copy is new, sentence case, no exclamation marks, no invented facts.
- Every asset change bumps `?v=` on landing.css/landing.js and `sw.js` CACHE.
- Verification server: `venv/bin/uvicorn main:app --host 127.0.0.1 --port 8765`; `main.py` caches `landing.html` at import, so restart after HTML edits.

## Approaches

1. Real three.js Pip with locally vendored modules (chosen by owner) — closest to the reference and unmistakably Allo; costs new 3D code and local vendor files.
2. three.js from unpkg CDN — less repo weight but breaks offline and depends on a third party.
3. CSS/SVG staged Pip — cheaper but not a real 3D character.

## How it will be built

- **Vendor step:** download `three.module.js`, `RoundedBoxGeometry.js`, `RoomEnvironment.js` and two IBM Plex Mono woff2 files into `static/vendor/`. Import map in `landing.html` maps `three` and `three/addons/`.
- **3D module `static/pip-3d.js`:** renderer/environment/lights per prompt; Pip built with a head group (skull, dark back block with circuit bars, gradient face ring, bezel, black glossy face screen, gold crest feathers, beak), neck, torso with chest LEDs and scarf, wings, legs, charcoal pedestal. Face canvas with eyes, blink timer and quote-mode crossfade. `render(now)` blends camera/body/head states from smoothed scroll `p`, adds pointer sway and idle motion, and rescales camera under 900px.
- **Structure `landing.html`:** fixed canvas, grid, top bar, nav, rail, `<main>` with `#intro`, `#product`, `#reviews`, then the existing features/course/pricing/CTA sections restyled, then footer. Keep skip link and all tested ids.
- **Behavior `landing.js`:** top bar dismissal, prompt typing loop, tab strip, review fade-swap, IntersectionObserver reveals and rail label tracking. Remove the retired two-scene motion IIFE and its source tests.
- **Styles `landing.css`:** Nova paper/grid/chrome and section layouts, responsive rules, readability backing, gradient outlines only where the prompt allows. Remove the retired two-scene CSS.
- **Tests:** new source-level tests for vendored assets, import map, section ids, pinned copy and motion constants; Playwright at 1440/390 for scroll states, no CDN requests, no overflow, no page errors, reduced motion.

## Behavior decisions (builder calls, owner may correct at approval)

- **Canvas after Reviews:** camera holds the Reviews pose, but Pip fades to 0 by the end of the Reviews section so the features/course/pricing sections read cleanly. The canvas is always `pointer-events: none`; rendering stops while hidden. Cost if wrong: Pip disappears before the lower sections.
- **Fonts:** Manrope is vendored locally alongside IBM Plex Mono, so there are zero CDN requests. Cost if wrong: two small woff2 files added to the repo.
- **Product tabs:** ten real `<button>`s labelled with Allo capabilities (AI tutor, flashcards, writing correction, speaking practice, A1 to B2 paths, exam practice, progress and streaks, conversation scenarios, vocabulary review, placement check). Auto-advance every 2.4 s; click selects and pauses; hover/focus pauses; selection updates a small caption. No fake navigation. Cost if wrong: tabs are informational rather than links.
- **Intro feature list:** four Nova-style rows (SPEAKING, VOCABULARY, WRITING, EXAM PRACTICE), separate from the existing six-item features section below. Cost if wrong: mild duplication of ideas.
- **Reduced motion:** full first prompt shown with no typing loop; tab strip rests on the first tab with no auto-advance; Pip holds the Intro pose with no idle or scroll camera motion; all `.rv` blocks start visible; review swap is instant; blink disabled. Cost if wrong: the page is calmer but less alive.
- **WebGL fallback:** if a context cannot be created or is lost, show the existing `static/mascot.svg` as a static Pip behind the content. Cost if wrong: one static vector asset remains in play for that case.

These proposals are accepted if this design is approved without correction.

## What's left to the builder

Exact Pip primitive proportions and pose tuning, final gradient UV mapping, and the visual feel check of the scroll camera move and face swap.

## Appendix A — Nova values to port (from the owner-supplied prompt)

Palette: background `#efece6`, text `#141414`, dim `rgba(20,20,20,.5)`, grid `rgba(20,20,20,.09)`; brand gradient `conic-gradient(from 200deg, #ffb347, #ff8a3d 18%, #ff5a5f 34%, #ff3d8b 50%, #ff5a5f 66%, #ff8a3d 82%, #ffb347)`. Ring canvas gradient: pink `#ff3d8b` → coral `#ff5a5f` → orange `#ff8a3d` → amber `#ffb347` → orange → coral → pink. Mono labels uppercase, letter-spacing .04–.06em.

Chrome: grid guides at 17%, 50%, 83%; top bar 30px, mono 11px, dismisses after 40px scroll or × click (0.5s `cubic-bezier(.6,0,.2,1)`); nav 52px, paper 86% + 8px blur, columns `17% 1fr 12% 17%`; right rail fixed, vertically centred, 270px tall, 14 dots, label slides to 0%/31%/62% over 0.7s.

Intro: prompt box left 17%, top 30%, width 24.4%; 42px tab with bold serif quote; 1px outline box, mono 11px, line-height 1.45; 6×11px caret; 38ms per character, hold 2.6s, delete 2 chars per 14ms, wait 250ms; corner brackets 7px; feature rows 21px with hairlines and a dot at 18%; headline `clamp(42px, 5.25vw, 92px)` weight 400, two gradient-bordered boxes; sub line 14.5px at bottom 3.6%, left 62% + 18px; bottom rule 50% → right edge at bottom 14%.

Product: tab strip 74px at left 17%, ten tabs each 33vw with a 68px number cell; slide one tab left every 2.4s over 0.9s `cubic-bezier(.65,0,.2,1)`; active tab 1px frame + corner brackets + full ink, later tabs 14% ink. Headline `clamp(30px, 3.05vw, 54px)` with a mono `··` above.

Reviews: header strip 60px with hairline, 56px avatar, bracketed number; quote left, top 26%, 23vw, `clamp(20px, 2.3vw, 40px)`, line-height 1.19; arrows fade/swap over 0.45s with a 10px drop; ghost at 10% ink past the 83% guide; footer 30vh centred mono `NOVA AGENT · 2026` (Allo: `ALLO · 2026`).

Reveal: `.rv` opacity 0, translateY 26px; IntersectionObserver threshold .15; 1s `cubic-bezier(.2,.7,.2,1)`, stagger .1/.2/.3/.4s.

Renderer: antialias, alpha, pixel ratio ≤2, ACES Filmic exposure 1.05, sRGB, soft PCF shadows; PMREM RoomEnvironment blur .04, intensity .9; perspective camera 30° FOV. Lights: hemisphere `#fff6ee`/`#d9d2c8` .7; key `#fff3e6` 1.7 at (-3,5,4), 1024px shadow radius 6 bias -.0005; rim `#fff0e6` 1.2 at (4,2,-4); point `#ff9a6a` 2.2 at (-3.2,1.2,.6) range 6. Materials: shell `#eeebe6` roughness .38 clearcoat .45/.3; shell light `#f8f6f2` .34; joints `#1b1b1f` roughness .55 metalness .3; deep dark `#0f0f12`; pedestal `#2a2928` roughness .9. Ring uses the 512px canvas as map + emissive map (emissive .22), roughness .5 clearcoat .35, UVs remapped to the frame bounds.

Geometry units: head group pivot y .78; skull rounded box 1.5×1.42×1.3 r .2; dark back 1.28×1.14×.9 with ~26 circuit bars; ring frame outer 1.5×1.44 r .3, inner 1.08×1.02 r .2, depth .1, bevel .03 at z .6; bezel at z .62; screen .9×.84 at z .66, glossy black, face canvas emissive 1.6; ears cylinders r .22 with caps, right half-torus cable; neck cylinder; torso 1.22×1.12×.92 r .24 with chest slab, three LEDs `#ff8a3d`/`#ff5a5f`/`#ff3d8b`, two dark slots with half-torus lips, dark pelvis; arms with shoulder/elbow balls, upper arm, forearm, hand and thumb; legs with hip ball, leg block, ankle and foot; pedestal 1.7×1.6×1.7 at y -2.22 receiving shadows.

Face canvas 512px: black fill, white shapes with glow (shadowBlur 18); eyes ellipses at (196,262) and (316,252) radius 30×38; blink every 2.5–5.5s, squash to 10% over .18s; quote mode uses 560px Arial Black “ at (256,400), crossfades +.05 alpha per frame.

Camera states: Intro z 11.6, y 1.1, look-at y .55, body yaw -.42, head yaw/pitch/roll -.6/.16/.22; Product and Reviews z 6.9, y 1.95, look-at 1.72, body yaw -.2, head -.06/.04/0. Scroll `p = scrollY / innerHeight` clamped 0–2, smoothed 8% per frame, blend with ease-in-out cubic; quote mode once smoothed p > 1.55; camera z × 1.25 under 900px. Pointer normalised, smoothed 6%: camera ±.25 x and ∓.1 y, body yaw +.12, head yaw +.45 and pitch +.18. Idle: body bob ±.02 at sin 1.4t, head pitch sin .9t × .02 and roll sin .7t × .02, shoulder swing sin(1.4t + side) × .05, forearm × .06.
