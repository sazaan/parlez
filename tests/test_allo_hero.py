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
