# Allo Two-Scene Hero — Design

Date: 2026-12-06
Status: awaiting owner approval. Built on the Saltwake motionsite prompt supplied by the owner, adapted to Allo.

## Intent

Bring the Saltwake hero's **motion system** to Allo's landing page: a framed scene with live hand-drawn ink waves, one long single-take transition from open water to an island, drifting frond shade, and a ring cursor. The point is to make the first screen feel like a storybook voyage toward French, with Pip as the guide. Same offer as before: free A1–B2 French practice; one primary action, Start learning free.

## Scope

Replace the existing `<header class="hero">` in `static/landing.html` with the two-scene hero. Leave features, course path, pricing, final CTA, footer, and all strings asserted by `tests/test_landing.py` unchanged. No changes to the app, admin, or game mechanics.

## Goals

- Full-viewport framed scene with a fixed design box scaled "contain" and centered, with separate landscape (1600×900) and portrait (800×1500) layouts.
- Waves rebuilt every frame in one `render(now)` function from the provided `yAt` math, layer table, and 22px point spacing.
- One 2100 ms transition `p: 0 → 1` driven by click on `[data-go]` and wheel threshold, with the given `io`/`out`/`back` curves.
- Scene 1: Pip in a paper boat riding the main swell. Scene 2: a book-and-café island with Pip slides in from the left as the water rises; the scene 2 copy rises as a pale ghost through the water.
- Palm frond shade on a low-resolution canvas with `mix-blend-mode: multiply`, drifting slowly.
- Custom ring cursor, gated to `(hover: hover) and (pointer: fine)`, with press scaling and click ping.
- `prefers-reduced-motion`: frozen waves, instant transition, no drift.
- Zero horizontal overflow at 390 px, no page errors, cache bump for every touched asset.

## Non-goals / anti-goals

- Do not reproduce Saltwake's pirate world, Higgsfield URLs, Goudy Bookletter / Sorts Mill / Josefin / Open Sans fonts, or parchment-and-black palette. Those are another brand's assets and conflict with Allo's type and color rules.
- No gradients, glows, scroll reveals, or looping decoration beyond the specified slow water, shade, and breathing motions.
- No new frameworks or build step. Plain HTML/CSS/JS in the existing three landing files plus generated image assets.
- No invented prices, statistics, or testimonials.

## Constraints

- Manrope only, sizes snapped to the Tailwind scale with paired line heights; spacing from the 2/4/8/12/16/24/32/40/48/64/80/96 tokens.
- Allo palette: ink `#191512`, wine `#7C2D3F`, gold `#C0934A`, sage `#6E8574`, cream `#FBF8F3`, white base. One accent per surface, no hue gradients.
- Copy rules: sentence case, no hyphens inside sentences, no exclamation marks, no orphan words, no banned filler words.
- Preserve tested strings: `Speak French`, `Your personal path to French fluency`, pricing ids, about copy, legal strings.
- Cache bump: `landing.css?v=6`, `landing.js?v=6`, new `?v=1` for generated assets, `sw.js` CACHE `allo-v6`.
- Existing local verification server: `venv/bin/uvicorn main:app --host 127.0.0.1 --port 8765`.

## Approaches

1. **Generate Allo art, keep the motion engine (chosen by owner).** Generate three illustrations in Pip's style (boat, book-and-café island, foreground fronds) on a flat cream background, blend them into the scene with `mix-blend-mode: multiply`, and keep the prompt's wave/transition/shade/cursor math with Allo copy, type, and palette. Richest and unmistakably Allo; costs three generated assets and careful compositing.
2. On-brand inline SVG art, no generated images. Cheaper and dependency free, but less rich than the illustrated scene the owner wants.
3. Use the provided Higgsfield PNGs unchanged with Allo copy. Fastest but off-brand and dependent on a third-party proxy.

## How it will be built

- **Assets:** generate `hero-boat`, `hero-island`, `hero-fronds` in the existing Pip style (wine parrot, gold crest, sage scarf, cream ground, ink outlines) at 16:9-ish composition. Serve as static files, blended with multiply so the cream ground falls into the page. If generation cannot produce a clean flat ground, fall back to approach 2 and record the call.
- **Markup:** `.frame` with logo/nav, `#scene` containing cloud SVG, back waves, `.t1` copy, boat sprite, front waves, island sprites, `.t2` copy, shade canvas, ping and cursor outside the frame. `<main>` and `<nav>` semantics kept; skip link kept.
- **Layout:** port/land layout tables and `S`, `DW/DH`, `DX/DY` scaling from the prompt; portrait class on `<html>`; wave SVG paths extended past the design box.
- **Motion:** exact `yAt`, layer tables, `seg/io/out/back`, ship boat sizing/rotation, cloud drift, t1 intro/fade, island entrance, foreground rise, h2/p2/button staging, shade canvas curves and drift, pointer easing. All values computed in `render(now)`; rAF loop from `t0`.
- **Copy:** t1 eyebrow `Bonjour`, h1 `Speak French with confidence.`, pill `Start learning free` → `/signup`. t2 h2 `Your French starts with bonjour.`, p `Pick a path, meet Pip, and say allo.`, pill `Create free account` → `/signup`. Nav links keep real destinations.
- **Verification:** new source-level tests plus Playwright at 1440 and 390: click and wheel transitions, no overflow, no page errors, reduced motion honored, cache URLs requested. Full pytest and node checks green.

## Interaction decisions (builder calls, owner may correct at approval)

- **Trigger:** the primary CTA pill `Start learning free` stays a real link to `/signup`. A separate, quiet go cue in the hero (a small pill labelled `Meet Pip`, `data-go="1"`) plays the transition without navigating. Nav links keep their real destinations and do not play the scene transition. Reason: the supplied prompt's `Set sail` / `Crew` triggers would navigate away or misrepresent Allo's nav, and the scene 2 copy needs to be seen.
- **Wheel:** above the hero, `deltaY > 8` → `go(1)`, `< -8` → `go(0)`, locked for 1200 ms, only while the hero is in view. Once `p = 1`, wheel input is released and normal page scrolling resumes so features/courses/pricing remain reachable. Reason: the rest of the page must stay usable.
- **Touch:** no wheel capture. A tap on the go cue is the only scene trigger; ordinary touch scrolling moves down the page. The 390 px Playwright scenario taps the cue. Reason: capturing touch scroll would trap mobile users in the hero.
- **Reduced motion:** waves frozen and transition instant (`DUR = 1`), so the cue immediately shows scene 2.

These are proposals, not settled owner decisions; approval of this doc accepts them unless corrected.

## What's left to the builder

Exact generated image prompts, sprite box/crop values after seeing the generated files, final wave z-order tweaks, and the visual feel check of the 2.1 s transition.

## Appendix A — Motion constants (from the owner-supplied Saltwake prompt)

These are the values to port. Only the artwork names change (ship → boat, captain/palm island → Pip's book island); the math, timing, and curves stay.

```js
const LAY = {
  land: { w:1600, h:900, wave:{y0:748,y1:272,gap0:1,gap1:.6},
    ship:{x0:1130,w0:710,x1:1345,w1:176},
    palm:{x:-92,y:-112,w:620}, capt:{x:120,y:318,w:540}, chest:{x:640,y:628,w:200},
    bushL:{x:96,y:716,w:700}, bushR:{x:1370,y:740,w:300} },
  port: { w:800, h:1500, wave:{y0:1300,y1:430,gap0:1,gap1:.7},
    ship:{x0:420,w0:620,x1:640,w1:150},
    palm:{x:-150,y:-60,w:560}, capt:{x:20,y:440,w:600}, chest:{x:560,y:830,w:190},
    bushL:{x:-40,y:1330,w:520}, bushR:{x:570,y:1340,w:260} }
};
const BACK = [
  {dy:-100,a:20,k:1.5,v:.9,ph:0,fill:'var(--band)'},
  {dy:-52,a:23,k:1.9,v:1.15,ph:1.7,fill:'var(--paper)'}
];
const FRONT = [
  {dy:0,a:25,k:1.7,v:1.3,ph:3.1,fill:'var(--band2)'},
  {dy:26,a:18,k:2.4,v:1,ph:4.4,span:[.06,.44]},
  {dy:48,a:22,k:1.45,v:1.4,ph:.6,fill:'var(--paper)'},
  {dy:76,a:15,k:2.1,v:1.2,ph:5.1,span:[.52,.97]},
  {dy:104,a:24,k:1.8,v:1.25,ph:2.2,fill:'var(--paper)'},
  {dy:130,a:14,k:2.7,v:1,ph:1.1,span:[.0,.62]},
  {dy:158,a:20,k:1.6,v:1.1,ph:3.8}
];
function yAt(l,x,t,p){
  const W=L.wave;
  const base=mix(W.y0,W.y1,p)+l.dy*mix(W.gap0,W.gap1,p);
  const a=l.a*mix(1,.72,p), f=2*Math.PI/1100*l.k*(1-.35*p);
  return base+a*Math.sin(f*x+t*l.v+l.ph)+a*.45*Math.sin(f*2.3*x-t*l.v*.7+l.ph*1.7);
}
const seg=(p,a,b)=>clamp((p-a)/(b-a));
const io=k=>k<.5?4*k*k*k:1-Math.pow(-2*k+2,3)/2;
const out=k=>1-Math.pow(1-k,3);
const back=k=>1+2.4*Math.pow(k-1,3)+1.4*Math.pow(k-1,2);
```
DUR 2100 ms (1 ms reduced). Boat: `sw = mix(c.w0,c.w1,p)`, `sx = mix(c.x0,c.x1,p)`, `sh = sw*2002/1961`, top `wy + sw*.05 - sh`, rotation `atan(slope)*57.3*.75` where slope uses `yAt(FRONT[0],sx±90)`. Cloud: left `((L.w*.72 - t*16) mod (L.w+700)) - 400`, top 150 (portrait 110), opacity `1-seg(p,.3,.7)`. Intro `out(seg(now,t0+200,t0+1100))`. t1 opacity `intro*(1-seg(p,.62,.7))`, Y `(1-intro)*26 - p*40`, pointer none at `p>.1`. Logo opacity `1-seg(p,.12,.3)`. Island `e = io(seg(p,.04,.92))`: palm translate `mix(-L.palm.w-80,0,e), mix(-170,0,e)` + `sin(t*.8)*.7deg`; Pip `mix(-L.capt.w-160,0,e)` + `sin(t*1.1)*.5*p deg`; chest `mix(-L.chest.w-720,0,e), mix(120,0,e)`. Foreground `b = out(seg(p,.5,1))`: bushL Y `mix(340,0,b)`, bushR `mix(300,0,b)`. h2 `hk = seg(p,.42,.82)`, opacity `hk²`, Y `mix(70,0,out(hk))`. p2 `pk = seg(p,.76,.92)`. Button `bk = seg(p,.86,1)`, scale `mix(.7,1,back(bk))`. t2 pointer none until `p>.9`. Wave paths: one `<path>` per layer, `stroke:var(--line)`, width 3.2, round caps, `fill:l.fill||'none'`, rebuilt every frame with points every 22 design px; filled layers close down to the bottom, span layers draw only that fraction. Waves extend past the design box by `DX+20` horizontally and `DY+40` below.

Shade canvas 64×36, scaled to 124% of frame, `mix-blend-mode:multiply`, opacity .4 (.26 portrait), initial `scale(.5,.5)`, white fill, stroke `rgba(120,114,96,.9)` round-cap quadratics with control point `((x0+x1)/2+6,(y0+y1)/2+8)` for `[-10,26,38,-8,8] [-8,46,58,-2,5] [-10,62,74,6,4] [14,78,96,16,4] [40,82,118,22,3] [78,80,140,34,5] [-12,74,22,56,6]`; per frame `translate(sin(t*.35)*2.2%, cos(t*.27)*1.6%) rotate(sin(t*.22)*.8deg)`.

Cursor: only under `(hover:hover) and (pointer:fine)`; `html.fine` hides native cursor; ring `--ring` default 40px; easing `f = 1-exp(-dt*22)` with dt capped .05 s; scale .7 pressed, 1.35 over links, else 1; ping over 650 ms `scale(1+out(k)*1.9)`, opacity `1-k`.
