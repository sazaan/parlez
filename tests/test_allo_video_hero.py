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
                  "See how it works", "Say bonjour:", "hello@allo.example",
                  "navigator.clipboard.writeText"):
        assert token in app, token
    hook = Path("frontend/src/useTypewriter.ts").read_text(encoding="utf-8")
    assert "speed = 38" in hook and "startDelay = 600" in hook
    css = Path("frontend/src/index.css").read_text(encoding="utf-8")
    for token in ("--font-heading", "--font-body", "@keyframes float", "@keyframes blink",
                  "filter: blur(4px)"):
        assert token in css, token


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
    assert "/static/landing.css?v=8" in html
    assert "/static/landing.js?v=8" in html
    assert "const CACHE = 'allo-v8'" in Path("static/sw.js").read_text(encoding="utf-8")
    assert not Path("tests/test_nova_landing.py").exists()
