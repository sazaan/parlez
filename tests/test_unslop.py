"""Regression tests for the unslop pass (plan: ~/.claude/plans/unslop-allo-ui.md).

These assert on source because the project ships static CSS/JS with no build
step; the same pattern is used by tests/test_ui_refresh.py.
"""

import re


POLISH = "static/allo-polish.css"
APP_THEME = "static/app-theme.css"
LEARN_CSS = "static/learn.css"
LEARN_JS = "static/learn.js"
INDEX = "static/index.html"
SW = "static/sw.js"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def rule(css, selector):
    match = re.search(r"(?m)^" + re.escape(selector) + r"\s*\{([^}]*)\}", css)
    assert match, f"rule {selector!r} not found"
    return match.group(1)


# (selector, expected solid background) — every hue-gradient surface/meter in the
# plan, plus the two rulings recorded in the ledger (.auth-card, level-up steps).
FLATTEN = [
    (".sidebar-nav-link.active", "background: var(--wine-soft)"),
    (".btn-new-chat", "background: var(--saffron-deep)"),
    (".header-avatar", "background: var(--wine-deep)"),
    (".welcome-message", "background: var(--card)"),
    (".message-avatar", "background: var(--wine-deep)"),
    (".message.user .message-avatar", "background: var(--saffron-deep)"),
    (".message.user .message-bubble", "background: var(--paper-deep)"),
    (".btn-send", "background: var(--wine-deep)"),
    (".auth-card", "background: var(--card)"),
    (".auth-submit", "background: var(--wine-deep)"),
    (".learn-hero", "background: var(--paper-deep)"),
    (".btn-primary, .btn-saffron", "background: var(--saffron-deep)"),
    (".goal-meter i", "background: var(--saffron-deep)"),
    (".word-card", "background: var(--card)"),
    (".unit-meter i", "background: var(--saffron-deep)"),
    (".path-node.current", "background: var(--saffron)"),
    (".path-node.current .path-node-icon", "background: var(--saffron-deep)"),
    (".progress-track span", "background: var(--saffron-deep)"),
    (".vocab-flip", "background: var(--card)"),
    (".vocab-flip.flipped", "background: var(--wine-soft)"),
    (".levelup-stairs .step", "background: var(--saffron)"),
    (".unlock-card", "background: var(--paper-deep)"),
]


def test_hue_gradients_flattened_to_solid():
    css = read(POLISH)
    for selector, expected in FLATTEN:
        block = rule(css, selector)
        assert "gradient(" not in block, f"{selector} still has a gradient: {block.strip()}"
        assert expected in block, f"{selector} missing {expected}: {block.strip()}"


def test_allowed_gradients_and_meters_stay_quiet():
    css = read(POLISH)
    # one deliberate bright moment, functional progress ring, neutral fades
    assert "linear-gradient" in rule(css, ".levelup-card")
    assert "conic-gradient" in rule(css, ".goal-ring")
    assert "linear-gradient" in rule(css, ".main-header")
    assert "linear-gradient" in rule(css, ".input-container")
    # progress meter no longer carries a colored glow
    assert "box-shadow" not in rule(css, ".progress-track span")


def test_levelup_celebration_css_simplified():
    css = read(POLISH)
    for gone in (".levelup-rays", ".sparkle", "@keyframes rays-spin",
                 "@keyframes sparkle-pop", "@keyframes levelup-pop",
                 "background-clip", "-webkit-text-fill-color",
                 "repeating-conic-gradient"):
        assert gone not in css, gone
    title = rule(css, ".levelup-title")
    assert "linear-gradient" not in title
    assert "color: var(--wine-deep)" in title
    assert "animation: rise-in" in title
    js = read(LEARN_JS)
    assert 'class="levelup-rays"' not in js
    assert 'class="sparkle' not in js
    assert "LEVEL UP!" not in js


def test_orphaned_css_removed():
    css = read(POLISH)
    assert "--teal:" not in css
    assert "--green:" in css  # still used by .quiz-option.correct
    assert "background: radial-gradient(circle, rgba(242,169,59,.35)" not in css


def test_applied_passes_regression():
    css = read(POLISH)
    assert "body::before" not in css and "body::after" not in css
    assert ".quick-action:nth-child" not in css
    assert "border-bottom: 3px solid var(--line)" in rule(css, ".quick-action")
    for selector in (".welcome-eyebrow",
                     ".learn-greeting .eyebrow, .learn-hero .eyebrow, .word-card .eyebrow"):
        block = rule(css, selector)
        assert "text-transform" not in block, selector
        assert "letter-spacing" not in block, selector
    theme = read(APP_THEME)
    assert "min-height: 64px" in rule(theme, ".course-level-option")
    learn = read(LEARN_CSS)
    assert "height: 66px" in rule(learn, ".path-node")
    assert "text-overflow: ellipsis" in rule(learn, ".path-node strong")
    assert "text-overflow: ellipsis" in rule(learn, ".path-node small")
    assert "height: 110px" in rule(learn, ".vocab-flip")


def test_all_path_node_templates_wrap_copy():
    js = read(LEARN_JS)
    nodes = js.count('class="path-node"') + js.count('class="path-node ${')
    wrapped = js.count('class="path-node-copy"')
    assert nodes == wrapped, f"{nodes} path-node templates but {wrapped} copy wrappers"


def test_path_node_does_not_clip_its_spine_dot():
    learn = read(LEARN_CSS)
    assert "overflow: hidden" not in rule(learn, ".path-node")
    assert "left: -1.55rem" in rule(learn, ".path-node:after")


def test_course_eyebrow_is_sentence_case():
    theme = read(APP_THEME)
    eyebrow = rule(theme, ".course-eyebrow")
    assert "text-transform" not in eyebrow
    assert "letter-spacing" not in eyebrow
    assert "font-weight: 700" in eyebrow
    js = read("static/app.js")
    for caps in ("THE ALLO COURSE LIBRARY", "YOUR LEARNING PATH"):
        assert caps not in js, caps
    assert "The Allo course library" in js
    assert "Your learning path" in js


def test_asset_caches_bumped_for_cleanup():
    html = read(INDEX)
    for asset, version in (("styles.css", "7"), ("app-theme.css", "6"),
                           ("learn.css", "4"), ("allo-polish.css", "4"),
                           ("app.js", "12"), ("learn.js", "4")):
        assert f"/static/{asset}?v={version}" in html, asset
    assert "const CACHE = 'allo-v6'" in read(SW)
