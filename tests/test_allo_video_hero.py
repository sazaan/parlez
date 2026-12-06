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
