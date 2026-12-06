"""Tests for the Allo two-scene landing hero."""

from pathlib import Path


def test_inline_hero_art():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    assert 'class="hero-art-defs"' in html
    for name in ("boat", "island", "pip", "books", "fronds-l", "fronds-r"):
        assert f'id="art-{name}"' in html, name
    for color in ("#7C2D3F", "#C0934A", "#6E8574", "#FBF8F3"):
        assert color in html, color
    assert "/static/hero-" not in html  # no external generated assets


def test_hero_markup_and_copy():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    for needle in ('id="frame"', 'id="scene"', 'id="wBack"', 'id="wFront"',
                   'id="t1"', 'id="boat"', 'id="island"', 'id="pip"',
                   'id="books"', 'id="frondsL"', 'id="frondsR"',
                   'id="t2"', 'id="h2"', 'id="p2"', 'id="shade"',
                   'id="ping"', 'id="cur"', 'data-go="1"', 'href="/signup"'):
        assert needle in html, needle
    for kept in ("Speak French with confidence.", "Your personal path to French fluency",
                 'id="pricing"', 'id="about"', 'id="course-path"'):
        assert kept in html, kept
    css = Path("static/landing.css").read_text(encoding="utf-8")
    assert "mix-blend-mode: multiply" in css
    for banned in ("Goudy", "Open Sans", "Josefin", "linear-gradient"):
        assert banned not in css, banned


def test_motion_constants_and_helpers():
    js = Path("static/landing.js").read_text(encoding="utf-8")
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
    js = Path("static/landing.js").read_text(encoding="utf-8")
    assert "data-go" in js and "go(1)" in js and "go(0)" in js
    assert "preventDefault" in js
    assert "wheelLocked" in js and "p === 1" in js
    assert "prefers-reduced-motion" in js


def test_reduced_motion_values():
    js = Path("static/landing.js").read_text(encoding="utf-8")
    assert "DUR = 1" in js
    assert "t = 0" in js


def test_cache_bump():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    assert "/static/landing.css?v=6" in html
    assert "/static/landing.js?v=6" in html
    assert "const CACHE = 'allo-v6'" in Path("static/sw.js").read_text(encoding="utf-8")


def test_wave_fill_and_geometry():
    css = Path("static/landing.css").read_text(encoding="utf-8")
    wave_rule = css.split("svg.w path {")[1].split("}")[0]
    assert "fill: none" not in wave_rule  # CSS must not override the per-frame fill
    js = Path("static/landing.js").read_text(encoding="utf-8")
    assert "path.style.fill" in js
    assert "svg.style.left" in js and "svg.style.top" in js  # align wave coords to sprites


def test_pip_is_sized_from_art_aspect():
    js = Path("static/landing.js").read_text(encoding="utf-8")
    assert "const PIP_W = 220" in js
    assert "pipH" in js and "islandH" in js


def test_hidden_ctas_leave_tab_order():
    js = Path("static/landing.js").read_text(encoding="utf-8")
    assert "t1.style.visibility" in js and "t2.style.visibility" in js


def test_reduced_intro_and_logo_fade():
    js = Path("static/landing.js").read_text(encoding="utf-8")
    assert "intro = reduced ? 1" in js
    assert "logo.style.opacity" in js
