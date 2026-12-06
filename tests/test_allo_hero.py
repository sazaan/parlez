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
