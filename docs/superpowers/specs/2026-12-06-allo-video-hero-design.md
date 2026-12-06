# Allo Video-Scrub Hero — Design

Date: 2026-12-06
Status: awaiting owner approval. Adapted from the owner-supplied Perroquet/Coco hero prompt to Allo/Pip and Allo's palette.

## Intent

Replace the current landing hero with the Perroquet-style full-screen hero: a muted parrot video that scrubs with horizontal mouse movement, a speech bubble, a blurred intro, a typewriter line and pill actions. The visitor should feel that Pip is following the cursor and greeting them, while the rest of the page still carries Allo's honest course, pricing and legal information in the same visual language.

## Scope

- Replace the Nova-style hero with this hero.
- Restyle the sections beneath it (features, course path, pricing, final CTA, footer) to match the new palette, type and pill system. Keep every string asserted by `tests/test_landing.py`, all ids (`#features`, `#about`, `#course-path`, `#pricing`) and `/signup` CTAs.
- No backend, app, admin, game-mechanic or API changes.

## Owner decisions already made

- Stack: React + TypeScript + Vite + Tailwind CSS, built output served by FastAPI.
- Video: keep the placeholder URL `https://YOUR-HOST/coco-parrot-scrub.mp4` until real footage is supplied; therefore the page must degrade to a static Pip fallback when the video fails.
- Email: use the clearly marked placeholder `hello@allo.example`.
- Branding: Perroquet → Allo, Coco → Pip; palette must match Allo.

## Goals

- Fixed full-screen background video, `object-fit: cover`, `object-position: 70% center`, muted, `playsInline`, `preload="auto"`, no autoplay.
- Mouse scrub: `SENSITIVITY = 0.8`, `delta = currentX - prevX`, `targetTime += (delta / innerWidth) * SENSITIVITY * duration`, clamped to `[0, duration]`; `onSeeked` queues the next seek so seeks never flood.
- Navbar with Allo wordmark + fleuron, desktop links and CTA, animated hamburger and full-screen mobile overlay.
- Hero: speech bubble `Allo!` with tail and float, blurred two-line intro label, typewriter line with blinking cursor, four white pill actions and one outline email-copy pill.
- Beneath sections use the same cream/wine/gold palette, Manrope/heading type and pill buttons, without losing tested copy.

## Non-goals / anti-goals

- No new UI libraries; only React, ReactDOM, Tailwind and Vite.
- No invented contact address, statistics or testimonials.
- Do not change FastAPI routes or serving logic if the built output can drop into `static/`.
- Do not remove tested strings or sections for visual purity.

## Constraints

- Build output must be served as `static/landing.html`, `static/landing.css` and `static/landing.js` so `main.py:1529` and `tests/test_landing.py` keep working without changes. Configure Vite output names accordingly.
- CSP (`main.py:459`) allows `style-src 'self' 'unsafe-inline' https://fonts.googleapis.com` and `font-src 'self' https://fonts.gstatic.com`, but not `db.onlinewebfonts.com`. The two requested onlinewebfonts stylesheet links will therefore be included for fidelity but backed by locally vendored `@font-face` files, so the page renders correctly. If the fonts cannot be downloaded, Manrope remains the fallback.
- Allo palette: wine `#7C2D3F`, wine-deep `#5E2130`, gold `#C0934A`, gold-soft `#E9CD97`, cream `#FDFBF7`, ink `#1D1815`. White text over a wine-tinted video overlay.
- Reduced motion: no float/bob/blink animation, typewriter shows the full line immediately, hamburger transitions instant.

## Approaches

1. Vite app in `frontend/`, build copied into `static/` with landing names (chosen) — real requested stack, no FastAPI change, tests stay green; cost is a build step in the repo.
2. Standalone Vite app — clean but not served by Allo.
3. Vanilla static reproduction — no build step but not the requested stack.

## How it will be built

- **Scaffold:** `frontend/package.json`, `tsconfig.json`, `vite.config.ts`, `tailwind.config.js`, `postcss.config.js`, `index.html`, `src/main.tsx`, `src/App.tsx`, `src/index.css`. Build script copies `dist/index.html` → `static/landing.html`, `dist/assets/*.css` → `static/landing.css`, `dist/assets/*.js` → `static/landing.js`.
- **Video:** one `VIDEO_SRC` constant at the top of `App.tsx`; `useRef` video, window `mousemove` listener, queued seek through `onSeeked`, `onError` shows the static Pip fallback (`/static/mascot.svg`) with the same tint.
- **Components:** `Navbar`, `SpeechBubble`, `TypewriterLine` with `useTypewriter(text, speed=38, startDelay=600)`, `ActionPills`, and a `Sections` block for the restyled lower page. All in `src/App.tsx` or small sibling files under `src/`.
- **Styles:** Tailwind utilities plus `src/index.css` for CSS variables, keyframes (`float`, `blink`, `pill-in`, `bubble-in`), video tint and the exact pill sizes from the prompt.
- **Tests:** `tests/test_allo_video_hero.py` asserts the built `static/landing.html/css/js` exist, source contains the scrub math, constant, typewriter hook, copy button and placeholder email, and `tests/test_landing.py` stays green. Playwright at 1440/390 for nav, typewriter, pill copy, mouse scrub against the fallback, mobile overlay, reduced motion, no overflow and no page errors.

## Additional decisions (builder calls, owner may correct at approval)

- **Retire `tests/test_nova_landing.py`.** It pins the Nova hero (`pip-3d.js`, `#intro/#product/#reviews`, `topBar`, `railLabel`, `tabStrip`, `?v=7`, `allo-v7`) that this change removes. Replace it with `tests/test_allo_video_hero.py`; keep `tests/test_landing.py` green. Cost if wrong: Nova-specific test coverage is lost with the UI it described.
- **Video swap path:** real footage is expected to be vendored into `static/` so the existing `media-src 'self' blob:` CSP keeps working. An external host would need an owner-approved CSP exception. Cost if wrong: an external URL would silently fall back to the static Pip image.
- **Pill destinations:** Start my first lesson → `/signup`; Test my French level → `/signup`; Practice with Coco → `/app`; See how it works → `#features`. Cost if wrong: conversion paths differ from the owner's intent.
- **Tested copy:** keep `Speak French with confidence.` in the restyled lower sections, since `tests/test_landing.py` pins `Speak French`; the hero itself uses the exact new copy from Appendix A.

## What's left to the builder

Exact spacing, overlay tint strength and the final look of the restyled lower sections; the video remains a placeholder until footage is supplied.

## Appendix A — exact values from the owner-supplied Perroquet prompt

Fonts (stylesheet links in `index.html`):
- Heading: `https://db.onlinewebfonts.com/c/5ac3fe7c6abd2f62067f266d89671492?family=HelveticaNowDisplay-Medium` → family `HelveticaNowDisplay-Medium`.
- Body: `https://db.onlinewebfonts.com/c/1aa3377e489837a26d019bba501e779d?family=HelveticaNowDisplayW01-Rg` → family `HelveticaNowDisplayW01-Rg`.
- CSS variables: `--font-heading: 'HelveticaNowDisplay-Medium', 'Helvetica Neue', Arial, sans-serif;` and `--font-body: 'HelveticaNowDisplayW01-Rg', 'Helvetica Neue', Arial, sans-serif;` with `body { font-family: var(--font-body); }`. Only the logo uses `--font-heading`.

Hero copy (verbatim):
- Speech bubble: `Allo!`
- Blurred intro line 1: `Allo, meet Coco,` → Allo version `Allo, meet Pip,`
- Blurred intro line 2: `Perroquet's very own French-speaking parrot` → `Allo's very own French-speaking parrot`
- Typewriter: `Glad you flew in. A little French each day goes a long way. So, shall we begin?`
- Pills: `Start my first lesson`, `Test my French level`, `Practice with Coco` → `Practice with Pip`, `See how it works`
- Email pill: `Say bonjour: hello@perroquet.co` → `Say bonjour: hello@allo.example` (marked placeholder), 12×12 copy icon of two overlapping rectangles.

Nav: logo `Perroquet` → `Allo` plus fleuron `❦`; desktop links `Lessons, Practice, Community, Pricing` with literal comma separators; CTA `Start learning`; mobile overlay same links at 32px. Navbar `px-5 sm:px-8 py-4 sm:py-5`, links/CTA `text-[23px]`, logo `text-[21px] sm:text-[26px]`, fleuron `text-[25px] sm:text-[30px]`.

Hero: full `h-screen`, mobile `justify-end pb-12`, md `justify-center pb-0`, `px-5 sm:px-8 md:px-10`, container `max-w-xl`. Speech bubble mobile `right-5 top-[18%]`, md `right-[14%] top-[26%]`, white rounded-2xl `px-4 sm:px-5 py-2`, `text-[20px] sm:text-[26px]`, 12px rotated white tail. Blurred intro `clamp(18px,4vw,26px)`, line-height 1.3, white, `blur(4px)`. Typewriter same size, line-height 1.35, `min-height: 54px`, blinking 2px cursor. Pills `text-[13px] sm:text-[15px]`, `px-4 sm:px-5 py-[0.3em]`, `mx-[0.2em] mb-[0.4em]`, 4 white + 1 outline.

Motion: `useTypewriter(text, speed=38, startDelay=600)`; bubble pops at 1000ms with 0.4s opacity/transform, then `float 3s ease-in-out infinite` translating -6px at 50%; pills fade/slide-up 8px at 400ms; hamburger bars 3× `w-6 h-[2px]` with `gap-[5px]`, 300ms transforms (±45deg, ±7px), middle fades; cursor `blink 1s step-end infinite`.
