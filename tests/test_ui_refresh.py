"""Tests for the app/admin UI/UX refresh (see docs/superpowers/plans/2026-12-04-app-ui-ux-refresh.md)."""


EMOJI_SWEEP = ["🛤", "🏋", "🎙", "💬", "🏅", "📊", "🔎", "📝", "📚", "📖",
               "🔥", "🔒", "🔓", "🎧", "🎯", "📅", "🃏", "🔄", "🔁", "✏",
               "✍", "💡", "📋", "📄", "📰", "🔊", "⭐", "❄", "⏱", "🔗",
               "📥", "🌐", "✨", "🎉", "🤩", "🤖", "😠", "😊"]


import re


def test_rewards_game_surface():
    js = open("static/app.js", encoding="utf-8").read()
    theme = open("static/app-theme.css", encoding="utf-8").read()
    polish = open("static/allo-polish.css", encoding="utf-8").read()
    badge = js.split('class="reward-badge')[1][:300]
    assert re.search(r"alloIcon\([^)]*'medal'", badge)    # earned
    assert re.search(r"alloIcon\([^)]*'lock'", badge)     # locked
    assert '☆' not in badge and '★' not in badge
    empty = js.split('reward-empty-mascot')[1][:500]
    assert 'data-action="learn-go-path"' in empty
    assert 'No activity yet — send your first message!' in empty
    banned = ("supercharge", "seamless", "unlock", "magic", "revolutionize",
              "game-changing", "ai-powered")
    for word in banned:
        assert word not in empty.lower(), word
    # celebration reuses the existing mascot motion, reduced-motion guarded
    assert 'mascot-celebrate' in js
    assert '.mascot-celebrate' in theme and 'prefers-reduced-motion' in theme
    assert 'mascot-jump' in polish


def test_exam_surfaces_share_feedback_system():
    js = open("static/app.js", encoding="utf-8").read()
    # deferred faces are gone from the exam/flashcard surfaces
    for face in ("🤩", "🤖", "😠", "😊"):
        assert face not in js, face
    # exam results reuse the lesson state classes with set icons
    assert re.search(r"session-feedback \$\{result\.score >= 60 \? 'good' : 'bad'\}", js)
    assert "alloIcon('star', 'feedback-icon')" in js
    assert re.search(r"test-review-num\">\$\{i\+1\} \$\{d\.correct \? alloIcon\(", js)
    # writing result XP uses the same good state
    assert 'class="session-feedback good"' in js
    # the exam timer still uses the icon set
    assert "alloIcon('timer', 'inline-ico')" in js


def test_lesson_feedback_states_and_coach_pip():
    js = open("static/learn.js", encoding="utf-8").read()
    app = open("static/app.js", encoding="utf-8").read()
    css = open("static/styles.css", encoding="utf-8").read()
    # flat fills from the shared semantic tokens, one short load-in on the base curve
    assert ".quiz-feedback.correct" in css and "var(--correct)" in css
    assert ".exercise-feedback.incorrect" in css and "var(--incorrect)" in css
    assert "animation: feedback-in .2s var(--ease) both" in css
    assert "@keyframes feedback-in" in css
    # feedback carries a state class plus an icon from the set (no glyph prefixes)
    assert "function setFeedback" in app
    assert re.search(r"setFeedback\(fb,\s*(?:true|false|allCorrect|d\.correct)", app)
    assert re.search(r"alloIcon\(.*feedback-icon", app)
    assert re.search(r"alloIcon\(.*feedback-icon", js)
    assert 'className = \'session-feedback \' + (good ? \'good\' : \'bad\')' in js
    # Pip appears in the coach panel and the sparkle button uses the set
    coach = js.split('explain-box')[1][:300]
    assert 'src="/static/mascot.svg"' in coach
    assert "alloIcon('sparkle')" in js


def test_learn_home_path_spine_and_pip_greeting():
    js = open("static/learn.js", encoding="utf-8").read()
    # exactly one daily-goal element (the existing XP bar) — no duplicate goal rows
    assert js.count('class="goal-strip') == 1
    assert 'class="goal-strip daily-goal"' in js
    # Pip greets on load-in from the time-of-day greeting
    assert 'learn-greeting-pip' in js
    assert re.search(r'class="learn-greeting-pip"[^>]*src="/static/mascot\.svg"', js)
    assert 'learn-greeting-bubble' in js
    assert "'Bon après-midi'" in js
    # one primary action in the hero; everything else is secondary
    hero = js.split('class="learn-hero"')[1].split('</section>')[0]
    assert hero.count('btn-primary') == 1
    assert 'btn btn-primary" data-action="learn-start"' in hero
    assert 'btn btn-ghost" data-action="learn-go-practice"' in hero
    # path is the spine: its heading is in the first block, shortcuts are appended after it
    assert 'Your path' in js.split('const extras')[0]
    assert "html += extras + '</div>'" in js
    # no scroll-triggered reveals anywhere in the learn shell
    assert 'IntersectionObserver' not in js and 'scroll-reveal' not in js


def test_no_literal_icon_concat_artifacts():
    # The icon sweep must produce real JS, never visible "' + alloIcon(...) + '" text.
    js = open("static/learn.js", encoding="utf-8").read()
    for frag in ("' + alloIcon('book') + '", "' + alloIcon('target') + '",
                 "' + alloIcon('speaker') + '", "' + alloIcon('mic') + '",
                 "' + alloIcon('unlock') + '"):
        assert frag not in js, frag
    # only the two genuine shell() string concatenations remain
    assert js.count("' + alloIcon(") == 2


def test_no_browser_default_easings_in_app_css():
    for css in ("static/styles.css", "static/app-theme.css",
                "static/allo-polish.css", "static/learn.css"):
        src = open(css, encoding="utf-8").read()
        assert not re.search(r"(?<![-\w])ease-in-out(?![-\w])", src), css
        # bare `ease` keyword, not part of --ease / var(--ease / ease-in-out
        assert not re.search(r"(?<![-\w])ease(?![-\w])", src), css
        assert not re.search(r"(?<![-\w])ease-(?:in|out)(?![-\w])", src), css
        # bare `linear`, allowed only on visibility-delay lines
        for m in re.finditer(r"(?<![-\w])linear(?![-\w])", src):
            line = src[src.rfind("\n", 0, m.start()) + 1:src.find("\n", m.end())]
            assert "visibility" in line or "0s" in line, f"{css}: {line.strip()}"


def test_ease_tokens_defined():
    src = open("static/styles.css", encoding="utf-8").read()
    for token in ("--ease: cubic-bezier(0.22, 1, 0.36, 1)",
                  "--ease-in-out: cubic-bezier(0.45, 0, 0.55, 1)",
                  "--ease-in: cubic-bezier(0.55, 0, 1, 0.45)"):
        assert token in src


def test_manrope_only():
    app_html = open("static/index.html", encoding="utf-8").read()
    assert "family=Manrope" in app_html
    for banned in ("Fraunces", "Outfit", "family=Inter"):
        assert banned not in app_html
    admin_html = open("static/admin.html", encoding="utf-8").read()
    assert "family=Manrope" in admin_html
    admin_css = open("static/admin.css", encoding="utf-8").read()
    assert "Georgia" not in admin_css and "Inter" not in admin_css
    for css in ("static/styles.css", "static/allo-polish.css"):
        src = open(css, encoding="utf-8").read()
        assert "Fraunces" not in src and "'Inter'" not in src and "'Outfit'" not in src


def test_js_files_have_no_color_emoji_outside_allowlist():
    # faces were removed in Phase 2 Task 14
    allowed = "✓✗★☆✦→←↺▶⏸➡↗×⚡❌"
    for path in ("static/app.js", "static/learn.js"):
        src = open(path, encoding="utf-8").read()
        for e in EMOJI_SWEEP:
            if e in allowed:
                continue
            assert e not in src, f"{e!r} still in {path}"


def test_showtoolview_titles_are_plain_text_with_icon_option():
    js = open("static/app.js", encoding="utf-8").read()
    assert "options.icon" in js
    # no emoji remains glued into title literals (spot-check the two bug sites)
    assert "showToolView('Rewards & streaks'" in js
    assert "showToolView(`📝" not in js and "showToolView('📝" not in js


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


def test_rewards_empty_state_has_pip():
    js = open("static/app.js", encoding="utf-8").read()
    assert "reward-empty-mascot" in js
    assert "/static/mascot.svg" in js.split("reward-empty-mascot")[1][:200]
    assert "No activity yet — send your first message!" in js  # copy preserved
    css = open("static/app-theme.css", encoding="utf-8").read()
    assert ".reward-empty-mascot" in css


def test_admin_on_brand():
    css = open("static/admin.css", encoding="utf-8").read()
    assert "#7C2D3F" in css and "#5E2130" in css      # wine present
    assert "#225b46" not in css.lower()               # old green gone
    assert "rgba(34,91,70" not in css                 # old green shadows gone
    assert "#2c7a56" in css                           # semantic status-good kept
    # structure untouched
    html = open("static/admin.html", encoding="utf-8").read()
    for s in ("data-section=\"ai\"", "data-section=\"security\"",
              "Protected admin session", "Admin sign in"):
        assert s in html


def test_practice_grid_has_no_duplicate_nav_cards():
    js = open("static/app.js", encoding="utf-8").read()
    assert '<button class="practice-card" data-action="show-adaptive-analysis">' not in js
    assert '<button class="practice-card" data-action="learn-placement">' not in js
    html = open("static/index.html", encoding="utf-8").read()
    assert 'data-action="show-adaptive-analysis"' in html   # sidebar keeps them
    assert 'data-action="learn-placement"' in html


def test_stats_deduped():
    html = open("static/index.html", encoding="utf-8").read()
    for gone in ('id="xpDisplay"', 'id="streakDisplay"', 'id="learnXp"', 'id="learnStreak"'):
        assert gone not in html, gone
    for kept in ('id="topXp"', 'id="topStreak"', 'id="learnBadges"', 'id="learnStars"', 'id="accuracyDisplay"'):
        assert kept in html, kept
    js = open("static/app.js", encoding="utf-8").read()
    assert "xpDisplay" not in js and "streakDisplay" not in js and "learnXp" not in js
    css = open("static/allo-polish.css", encoding="utf-8").read()
    # the ≤520px pill-hiding rule is gone (pills are now the canonical stats)
    assert ".header-pill { display: none; }" not in css


def test_tool_titles_have_no_escaped_ampersand():
    js = open("static/app.js", encoding="utf-8").read()
    assert "&amp; streaks" not in js
    assert "&amp; levels" not in js
    assert "Rewards & streaks" in js
    assert "Exam formats & levels" in js
