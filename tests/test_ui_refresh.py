"""Tests for the app/admin UI/UX refresh (see docs/superpowers/plans/2026-12-04-app-ui-ux-refresh.md)."""


def test_tool_titles_have_no_escaped_ampersand():
    js = open("static/app.js", encoding="utf-8").read()
    assert "&amp; streaks" not in js
    assert "&amp; levels" not in js
    assert "Rewards & streaks" in js
    assert "Exam formats & levels" in js
