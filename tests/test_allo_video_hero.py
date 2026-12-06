"""Tests for the Allo video-scrub landing hero."""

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


def test_scrub_implementation():
    app = Path("frontend/src/App.tsx").read_text(encoding="utf-8")
    for token in ("VIDEO_SRC", "SENSITIVITY = 0.8", "coco-parrot-scrub.mp4",
                  "currentTime", "onSeeked", "addEventListener('mousemove'",
                  "playsInline", 'preload="auto"', "objectPosition: '70% center'"):
        assert token in app, token


def test_hero_copy_and_interactions():
    app = Path("frontend/src/App.tsx").read_text(encoding="utf-8")
    for token in ("Allo!", "Allo, meet Pip,", "Allo's very own French-speaking parrot",
                  "Glad you flew in. A little French each day goes a long way. So, shall we begin?",
                  "Start my first lesson", "Test my French level", "Practice with Pip",
                  "See how it works"):
        assert token in app, token
    assert "hello@allo.example" not in app  # email pill removed by the owner
    assert "Say bonjour:" not in app
    hook = Path("frontend/src/useTypewriter.ts").read_text(encoding="utf-8")
    assert "speed = 38" in hook and "startDelay = 600" in hook
    css = Path("frontend/src/index.css").read_text(encoding="utf-8")
    for token in ("--font-heading", "--font-body", "@keyframes float", "@keyframes blink",
                  ".hero-kicker", ".hero-pip", ".hero-h1"):
        assert token in css, token


def test_dual_language():
    app = Path("frontend/src/App.tsx").read_text(encoding="utf-8")
    assert "localStorage.getItem('allo-lang')" in app
    assert "document.documentElement.lang = lang" in app
    assert "querySelectorAll" in app and "[data-fr]" in app
    assert "Parlez français avec confiance." in app  # French hero headline exists
    assert "Commencer" in app  # French CTA exists
    html = Path("frontend/index.html").read_text(encoding="utf-8")
    assert 'data-fr="' in html  # static sections carry French swaps
    assert "Votre chemin personnel vers la fluidité en français" in html
    assert "Speak French with confidence." in html  # English stays the served default
    for banned in ("hello@allo.example", "Say bonjour:"):
        assert banned not in html and banned not in app, banned


def test_lower_sections_restyled():
    html = Path("frontend/index.html").read_text(encoding="utf-8")
    for needle in ('id="features"', 'id="about"', 'id="course-path"', 'id="pricing"',
                   "Speak French", "Your personal path to French fluency",
                   "AI-powered French tutor", "Free to start", "Terms of Service"):
        assert needle in html, needle
    css = Path("frontend/src/index.css").read_text(encoding="utf-8")
    for token in ("#7C2D3F", "#C0934A", "#FDFBF7", "#1D1815"):
        assert token in css, token


def test_video_hero_cache_bump():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    assert "/static/landing.css?v=9" in html
    assert "/static/landing.js?v=9" in html
    assert "const CACHE = 'allo-v9'" in Path("static/sw.js").read_text(encoding="utf-8")
    assert not Path("tests/test_nova_landing.py").exists()


def test_fallback_contrast_and_nav_links():
    app = Path("frontend/src/App.tsx").read_text(encoding="utf-8")
    css = Path("frontend/src/index.css").read_text(encoding="utf-8")
    assert "hero-fallback" in app
    assert ".hero-fallback section.hero { background: var(--cream); color: var(--ink); }" in css
    assert "background: currentColor" in css  # hamburger bars adapt to nav state
    nav_rule = css.split(".hero-nav {")[1].split("}")[0]
    assert "left: 0; right: 0" in nav_rule  # real CSS, not the invalid inset-x
    links_rule = css.split(".hero-nav-links {")[1].split("}")[0]
    assert "left: 50%" in links_rule and "translateX(-50%)" in links_rule  # links truly centred
    assert ".hero-fallback .hero-h1 { color: var(--wine); }" in css  # brand palette in the hero
    assert ".hero-bubble-sender" in css and ".hero-bubble-dots" in css  # chat message look
    assert '<span className="mx-2">,' not in app  # no comma separators in nav
    assert "\u2766" not in app  # no fleuron glyph
    assert "/static/logo.svg" in app  # brand mark instead
    assert "Speak French with confidence." in app  # real headline in the hero
    assert "hero-copy" in app  # copy block is targetable for composition
    css2 = css
    assert "@media (min-width: 1280px)" in css2
    assert ".hero-copy { margin-left: auto; margin-right: auto; }" in css2  # copy centers beside Pip
    for dead in ("#lessons", "#practice", "#community"):
        assert dead not in app, dead
    for live in ("#course-path", "#features", "#about", "#pricing"):
        assert live in app, live


def test_fonts_and_reduced_motion():
    css = Path("frontend/src/index.css").read_text(encoding="utf-8")
    assert css.count("@font-face") >= 3
    for family in ("HelveticaNowDisplay-Medium", "HelveticaNowDisplayW01-Rg", "Manrope"):
        assert family in css, family
    for font in ("helvetica-now-display-medium.woff2", "helvetica-now-display-regular.woff2", "manrope.woff2"):
        assert (Path("static/vendor/fonts") / font).exists(), font
    reduced = css.split("@media (prefers-reduced-motion: reduce)")[1]
    assert "transition: none !important" in reduced
    app = Path("frontend/src/App.tsx").read_text(encoding="utf-8")
    assert "prefers-reduced-motion" in app


def test_overlay_and_seek_queue():
    app = Path("frontend/src/App.tsx").read_text(encoding="utf-8")
    for token in ("inert", "aria-controls", "Escape", "seekWatchdog",
                  "Math.abs(video.currentTime - targetTime.current) > 0.01"):
        assert token in app, token


def test_built_output_and_browser_checks():
    js = Path("static/landing.js").read_text(encoding="utf-8")
    css = Path("static/landing.css").read_text(encoding="utf-8")
    assert "Allo, meet Pip," in js
    assert "#7c2d3f" in css.lower() or "124,45,63" in css
    assert Path("tests/test_hero_browser.cjs").exists()
    assert "hello@allo.example" not in js


def test_footer_redesign():
    html = Path("frontend/index.html").read_text(encoding="utf-8")
    assert 'class="footer-grid"' in html
    assert 'class="footer-col"' in html
    assert "Terms of Service" in html
    assert "Terms &amp; privacy" not in html  # duplicate legal link removed
    assert html.count('href="/legal"') == 1
    css = Path("frontend/src/index.css").read_text(encoding="utf-8")
    assert ".footer-grid" in css and ".footer-col" in css
    assert "max-height: 46vh" in css  # Pip no longer dominates the hero
