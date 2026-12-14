// Run with: node --test tests/test_account_ui.cjs
// Behavior tests for the Settings modal password-change and account-deletion flows.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('static/app.js', 'utf8');

function harness() {
    const calls = { fetches: [], toasts: [], confirms: [], authScreen: 0 };
    const inputs = {
        settingsCurrentPassword: { value: 'old-pass-1' },
        settingsNewPassword: { value: 'new-pass-2' },
        settingsDeletePassword: { value: 'old-pass-1' },
    };
    const context = vm.createContext({
        document: {
            getElementById: id => inputs[id] || null,
        },
        apiFetch: async (url, options = {}) => {
            calls.fetches.push({ url, options });
            if (calls.failNext) { const f = calls.failNext; calls.failNext = null; return { ok: false, status: f.status, json: async () => ({ detail: f.detail }) }; }
            return { ok: true, json: async () => ({ ok: true }) };
        },
        window: { confirm: message => { calls.confirms.push(message); return calls.confirmResult !== false; } },
        showToast: (message, opts) => calls.toasts.push({ message, opts }),
        currentUser: 'user',
        showAuthScreen: () => { calls.authScreen++; },
        setAuthUrl: () => {},
        console: { warn() {} },
    });
    vm.runInContext(source
        .slice(source.indexOf('async function changePassword'), source.indexOf('async function loadProgress')),
        context);
    return { context, calls, inputs };
}
const evaluate = (h, code) => vm.runInContext(code, h.context);

test('change password posts current and new password and confirms success', async () => {
    const h = harness();
    await evaluate(h, 'changePasswordSubmit()');
    assert.equal(h.calls.fetches.length, 1);
    const f = h.calls.fetches[0];
    assert.equal(f.url, '/api/auth/change-password');
    assert.equal(f.options.method, 'POST');
    const body = JSON.parse(f.options.body);
    assert.deepEqual(body, { current_password: 'old-pass-1', new_password: 'new-pass-2' });
    assert.match(h.calls.toasts[0].message, /Password changed/);
    // Inputs are cleared after success.
    assert.equal(h.inputs.settingsCurrentPassword.value, '');
    assert.equal(h.inputs.settingsNewPassword.value, '');
});

test('change password surfaces API errors without clearing inputs', async () => {
    const h = harness();
    h.calls.failNext = { status: 403, detail: 'Incorrect current password' };
    await evaluate(h, 'changePasswordSubmit()');
    assert.match(h.calls.toasts[0].message, /Incorrect current password/);
    assert.equal(h.inputs.settingsCurrentPassword.value, 'old-pass-1');
});

test('delete account requires confirmation, sends the password, and signs out', async () => {
    const h = harness();
    await evaluate(h, 'deleteAccountSubmit()');
    assert.equal(h.calls.confirms.length, 1);
    const f = h.calls.fetches[0];
    assert.equal(f.url, '/api/auth/me');
    assert.equal(f.options.method, 'DELETE');
    assert.deepEqual(JSON.parse(f.options.body), { password: 'old-pass-1' });
    assert.equal(h.calls.authScreen, 1, 'returns to the auth screen');
    assert.match(h.calls.toasts[0].message, /deleted/);
});

test('delete account aborts when confirmation is declined', async () => {
    const h = harness();
    h.calls.confirmResult = false;
    await evaluate(h, 'deleteAccountSubmit()');
    assert.equal(h.calls.fetches.length, 0);
});
