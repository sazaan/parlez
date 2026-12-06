"""Tests for the Nova-style Allo landing page."""

from pathlib import Path


def test_vendored_assets():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    module = Path("static/pip-3d.js").read_text(encoding="utf-8")
    assert "import * as THREE from './vendor/three/three.module.js'" in module
    assert 'type="module" src="/static/pip-3d.js?v=1"' in html
    assert 'id="pipCanvas"' in html
    assert "<script type=\"importmap\"" not in html  # CSP forbids inline scripts
    for asset in ("three/three.module.js", "three/addons/geometries/RoundedBoxGeometry.js",
                  "three/addons/environments/RoomEnvironment.js", "fonts/ibm-plex-mono-400.woff2",
                  "fonts/ibm-plex-mono-500.woff2", "fonts/manrope.woff2"):
        path = Path("static/vendor") / asset
        assert path.exists() and path.stat().st_size > 1000, path
    assert "unpkg.com" not in html and "fonts.googleapis.com" not in html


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


def test_page_structure():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    for needle in ('id="intro"', 'id="product"', 'id="reviews"', ' rv"',
                   'id="topBar"', 'id="railLabel"', 'id="tabStrip"',
                   'id="quote"', 'id="pipCanvas"', 'id="features"',
                   'id="course-path"', 'id="pricing"', 'id="about"',
                   'data-review="name"', 'data-review="role"', 'data-review="quote"'):
        assert needle in html, needle
    for kept in ("Speak French with confidence.", "Your personal path to French fluency",
                 "AI-powered French tutor", "Free to start. No credit card.", "Terms of Service"):
        assert kept in html, kept
    css = Path("static/landing.css").read_text(encoding="utf-8")
    for token in ("--col: 17%", "#efece6", "conic-gradient", "rgba(239,236,230,.88)"):
        assert token in css, token
    for banned in ("Schibsted", "Inter", "Open Sans", "unpkg", "fonts.googleapis.com"):
        assert banned not in css and banned not in html, banned


def test_interactive_controls():
    js = Path("static/landing.js").read_text(encoding="utf-8")
    for token in ("topBar", "tabStrip", "railLabel", "IntersectionObserver",
                  "querySelectorAll('[data-review=", "aria-pressed", "visibility"):
        assert token in js, token


def test_reduced_motion_behavior():
    js = Path("static/landing.js").read_text(encoding="utf-8")
    assert "prefers-reduced-motion" in js
    assert "typePrompt" in js and "autoAdvance" in js


def test_cache_bump_nova():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    assert "/static/landing.css?v=7" in html
    assert "/static/landing.js?v=7" in html
    assert "/static/pip-3d.js?v=1" in html
    assert "const CACHE = 'allo-v7'" in Path("static/sw.js").read_text(encoding="utf-8")
    assert 'id="frame"' not in html and "hero-art-defs" not in html


def test_cta_contrast_and_pip_assembly():
    css = Path("static/landing.css").read_text(encoding="utf-8")
    assert ".cta { min-height: 30vh; background: var(--paper); color: var(--ink); }" in css
    assert ".cta p { color: var(--dim); }" in css
    js = Path("static/pip-3d.js").read_text(encoding="utf-8")
    assert "head.position.y = 0;" in js
    assert "CylinderGeometry(0.2, 0.24, 0.18" in js
    assert "upper.position.set(0, -0.25, 0)" in js
    assert "elbow.position.set(0, -0.5, 0)" in js


def test_behavior_review_fixes():
    css = Path("static/landing.css").read_text(encoding="utf-8")
    strip = css.split(".tab-strip {")[1].split("}")[0]
    assert "transition: transform .9s cubic-bezier(.65,0,.2,1)" in strip
    assert ".tab.active:focus-visible" in css
    assert ".prompt-frame, .prompt-tab, .prompt-next { background: rgba(239,236,230,.96)" in css
    assert "<noscript>" in Path("static/landing.html").read_text(encoding="utf-8")
    js = Path("static/pip-3d.js").read_text(encoding="utf-8")
    assert "if (fade > 0 && !contextLost)" in js
    assert "visibilitychange" not in Path("static/landing.js").read_text(encoding="utf-8")
    assert "aria-pressed" in Path("static/landing.js").read_text(encoding="utf-8")
