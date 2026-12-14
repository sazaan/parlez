"""Settings-modal account controls (Phase 4 / ALL-10 review fix).

The legal page promises self-service password change and account
deletion; these tests pin that the Settings modal actually offers both
and that the frontend calls the right endpoints.
"""

from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "static"


def test_settings_modal_has_password_change_and_delete_controls():
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    modal = html[html.index('id="settingsModal"'):]
    modal = modal[:modal.index("</div>\n    </div>\n")]  # modal block only
    for element_id in (
        "settingsCurrentPassword",
        "settingsNewPassword",
        "btnChangePassword",
        "settingsDeletePassword",
        "btnDeleteAccount",
    ):
        assert f'id="{element_id}"' in modal, f"missing #{element_id} in settings modal"
    assert "Delete Account" in modal


def test_app_js_wires_password_change_and_account_deletion():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "'/api/auth/change-password'" in js
    assert "current_password:" in js and "new_password:" in js
    # DELETE /api/auth/me with the password re-confirmation body.
    assert "'/api/auth/me'" in js
    assert "method: 'DELETE'" in js
    # Deletion must be gated behind a confirmation prompt.
    assert "confirm(" in js
