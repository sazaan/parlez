"""Tests for the app/admin UI/UX refresh (see docs/superpowers/plans/2026-12-04-app-ui-ux-refresh.md)."""


EMOJI_SWEEP = ["🛤", "🏋", "🎙", "💬", "🏅", "📊", "🔎", "📝", "📚", "📖",
               "🔥", "🔒", "🔓", "🎧", "🎯", "📅", "🃏", "🔄", "🔁", "✏",
               "✍", "💡", "📋", "📄", "📰", "🔊", "⭐", "❄", "⏱", "🔗",
               "📥", "🌐", "✨", "🎉"]


def test_static_nav_has_no_color_emoji():
    html = open("static/index.html", encoding="utf-8").read()
    for e in EMOJI_SWEEP:
        assert e not in html, f"color emoji {e!r} still in index.html"
    assert "nav-emoji" not in html
    assert 'class="nav-icon"' in html


def test_icons_module_present_and_registered():
    js = open("static/icons.js", encoding="utf-8").read()
    assert "window.AlloIcons" in js and "window.alloIcon" in js
    html = open("static/index.html", encoding="utf-8").read()
    assert 'src="/static/icons.js' in html
    # icons.js must load before app.js
    assert html.index("icons.js") < html.index('src="/static/app.js')
    assert "'/static/icons.js'" in open("static/sw.js", encoding="utf-8").read()


def test_tool_titles_have_no_escaped_ampersand():
    js = open("static/app.js", encoding="utf-8").read()
    assert "&amp; streaks" not in js
    assert "&amp; levels" not in js
    assert "Rewards & streaks" in js
    assert "Exam formats & levels" in js
