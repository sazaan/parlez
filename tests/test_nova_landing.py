"""Tests for the Nova-style Allo landing page."""

from pathlib import Path


def test_vendored_assets():
    html = Path("static/landing.html").read_text(encoding="utf-8")
    assert '"three": "/static/vendor/three/three.module.js"' in html
    assert '"three/addons/": "/static/vendor/three/addons/"' in html
    assert 'id="pipCanvas"' in html
    for asset in ("three/three.module.js", "three/addons/geometries/RoundedBoxGeometry.js",
                  "three/addons/environments/RoomEnvironment.js", "fonts/ibm-plex-mono-400.woff2",
                  "fonts/ibm-plex-mono-500.woff2", "fonts/manrope.woff2"):
        path = Path("static/vendor") / asset
        assert path.exists() and path.stat().st_size > 1000, path
    assert "unpkg.com" not in html and "fonts.googleapis.com" not in html
