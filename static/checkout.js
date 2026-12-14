(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(window.location.search);
  const attemptId = params.get('attempt');
  const redirectOk = params.get('ok');
  const redirectReason = params.get('reason');
  let polls = 0;

  const PROVIDER_NAMES = { esewa: 'eSewa', khalti: 'Khalti', paddle: 'Card (international)' };
  const esc = (v) => String(v ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;')
    .replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
  const fmtDate = (epoch) => new Date(epoch * 1000).toLocaleDateString(undefined,
    { day: 'numeric', month: 'short', year: 'numeric' });
  const fmtNpr = (n) => 'NPR ' + Number(n).toLocaleString('en-IN');

  async function api(url, options = {}) {
    const r = await fetch(url, { credentials: 'same-origin', ...options,
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) } });
    return { ok: r.ok, status: r.status, data: await r.json().catch(() => ({})) };
  }

  /* ---------------- payment result ---------------- */
  if (attemptId) {
    $('plansView').hidden = true;
    $('resultView').hidden = false;
    pollAttempt();
    return;
  }

  function resultShell(kind, iconPath) {
    $('resultCard').innerHTML =
      '<div class="result-icon ' + kind + '"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" ' +
      'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + iconPath + '</svg></div>' +
      '<h2 id="resultTitle"></h2><p class="sub" id="resultSub"></p><div id="resultExtra"></div>';
  }

  function showPending(providerName) {
    resultShell('wait', '<path d="M21 12a9 9 0 1 1-3-6.7"/><polyline points="21 3 21 9 15 9"/>');
    $('resultTitle').textContent = 'Finishing your payment…';
    $('resultSub').textContent = 'We’re confirming with ' + providerName + '. This usually takes a few seconds — the page updates on its own.';
    $('resultExtra').innerHTML = '<div class="spinner" style="margin-top:1.4rem" aria-hidden="true"></div>';
  }

  function showPaid(planName, validUntil) {
    resultShell('ok', '<polyline points="20 6 9 17 4 12"/>');
    $('resultTitle').textContent = 'You’re on ' + planName + '.';
    $('resultSub').textContent = validUntil
      ? 'Your plan is active until ' + fmtDate(validUntil) + '. Your progress and streak stay exactly where you left them.'
      : 'Your plan is active. Your progress and streak stay exactly where you left them.';
    $('resultExtra').innerHTML =
      '<div class="result-actions">' +
      '<a class="btn-continue" href="/app">Start learning →</a>' +
      '<a class="btn-ghost" href="/checkout">Back to plans</a></div>';
  }

  function showFailed(reason, providerName) {
    resultShell('bad', '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>');
    $('resultTitle').textContent = 'We couldn’t confirm that payment.';
    $('resultSub').textContent = reason === 'verification'
      ? providerName + ' didn’t confirm the payment, so nothing was added to your account. If money left your wallet, it’s normally returned by the provider automatically — try again, and write to us if it happens twice.'
      : 'We couldn’t match that payment link to a checkout. Nothing has been added to your account — start a fresh payment and try again.';
    $('resultExtra').innerHTML =
      '<div class="result-actions">' +
      '<a class="btn-continue" href="/checkout">Try again</a>' +
      '<a class="btn-ghost" href="/app">Go to Allo</a></div>' +
      '<p class="result-ref" id="resultRef"></p>';
    $('resultRef').textContent = 'Payment reference ' + attemptId;
  }

  function showNotFound() {
    resultShell('bad', '<circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>');
    $('resultTitle').textContent = 'We couldn’t find that payment.';
    $('resultSub').textContent = 'The payment link looks incomplete or expired. Start a fresh payment from the plans page.';
    $('resultExtra').innerHTML =
      '<div class="result-actions"><a class="btn-continue" href="/checkout">Back to plans</a></div>';
  }

  function showAuthNeeded() {
    resultShell('wait', '<path d="M21 12a9 9 0 1 1-3-6.7"/><polyline points="21 3 21 9 15 9"/>');
    $('resultTitle').textContent = 'Sign in to see your payment.';
    $('resultSub').textContent = 'Payment status is tied to your account. Sign in and come back to this page — nothing is lost, and your plan appears the moment the provider confirms.';
    $('resultExtra').innerHTML =
      '<div class="result-actions">' +
      '<a class="btn-continue" href="/login">Sign in</a>' +
      '<a class="btn-ghost" href="/checkout">Back to plans</a></div>';
  }

  function showSlowWait() {
    let extra = $('resultCard').querySelector('.slow-note');
    if (!extra) {
      extra = document.createElement('p');
      extra.className = 'result-detail slow-note';
      $('resultCard').appendChild(extra);
    }
    extra.textContent = 'Taking longer than usual. If you completed the payment, stay on this page — we’ll keep checking, and your plan appears the moment the provider confirms it.';
  }

  async function pollAttempt() {
    polls += 1;
    const r = await api('/api/payments/attempt/' + encodeURIComponent(attemptId));
    if (r.status === 401) { showAuthNeeded(); return; }
    if (!r.ok) { showNotFound(); return; }
    const attempt = r.data;
    const providerName = PROVIDER_NAMES[attempt.provider] || 'the payment provider';

    if (attempt.status === 'paid') {
      // Success only ever comes from the server-verified status, never from the redirect.
      const entRes = await api('/api/me/entitlements').catch(() => null);
      const until = entRes && entRes.ok ? entRes.data.valid_until : null;
      const plan = fallbackPlans().find(p => p.id === attempt.planId);
      showPaid(plan ? plan.name : 'Allo Plus', until);
      return;
    }
    if (attempt.status === 'failed') { showFailed(redirectReason, providerName); return; }

    if (redirectOk === '0') {
      // The server redirect already said verification failed. Show it now, but
      // keep polling in case the provider's webhook settles the payment later.
      showFailed(redirectReason, providerName);
      setTimeout(pollAttempt, 5000);
      return;
    }

    if (polls === 1) showPending(providerName);
    if (polls === 15) showSlowWait();
    setTimeout(pollAttempt, 2000);
  }

  /* ---------------- plan selection ---------------- */
  function fallbackPlans() {
    try { return JSON.parse($('planData').textContent || '{}').plans || []; }
    catch { return []; }
  }

  function planCopy(p) {
    if (!p.duration_days || p.duration_days <= 30) {
      return { per: ' / month', equiv: '' };
    }
    const months = Math.round(p.duration_days / 30);
    const monthly = Math.round(p.price_npr / months);
    return {
      per: ' / ' + months + ' months',
      equiv: '≈ ' + fmtNpr(monthly) + ' a month — ' + humanSaving(p, months),
    };
  }
  function humanSaving(p, months) {
    const monthlyPlan = fallbackPlans().find(q => q.duration_days === 30);
    if (!monthlyPlan || !months) return 'our best price';
    const save = monthlyPlan.price_npr * months - p.price_npr;
    if (save <= 0) return 'our best price';
    return 'saves ' + fmtNpr(save);
  }

  function featureList(p) {
    return '<ul class="features">' + (p.features || []).map(f => '<li>' + esc(f) + '</li>').join('') + '</ul>';
  }

  function methodButtons(p, providers) {
    // providers === null means "not known yet" — render the Nepal methods
    // enabled and let the availability fetch refine them.
    const known = Array.isArray(providers);
    const nepal = known ? ['esewa', 'khalti'].filter(x => providers.includes(x)) : ['esewa', 'khalti'];
    const buttons = nepal.map((prov, i) =>
      '<button type="button" class="pay' + (i ? ' alt' : '') + '" data-provider="' + esc(prov) + '" data-plan="' + esc(p.id) + '">' +
      'Pay with ' + esc(PROVIDER_NAMES[prov] || prov) + '</button>').join('');
    const intl = known && providers.includes('paddle')
      ? '<button type="button" class="pay alt" data-provider="paddle" data-plan="' + esc(p.id) + '">Card (international)</button>' : '';
    return buttons + intl;
  }

  function providerNote(providers) {
    if (!Array.isArray(providers)) return '';
    if (providers.length === 0) {
      return 'Payments aren’t switched on for this deployment yet — these buttons light up as soon as eSewa and Khalti are connected.';
    }
    const off = ['esewa', 'khalti'].find(x => !providers.includes(x));
    if (off) return PROVIDER_NAMES[off] + ' isn’t connected on this deployment yet.';
    return '';
  }

  function renderAccountBanner(ent, ready) {
    const el = $('accountBanner');
    if (!ready) { el.className = 'banner'; return; }
    if (!ent) {
      el.className = 'banner free show';
      el.innerHTML = '<span class="dot"></span><span>Have an account? <a href="/login">Sign in first</a> — plans attach to your account, so sign in before you pay.</span>';
      return;
    }
    const paid = ent.plan && ent.plan !== 'free';
    const until = ent.valid_until;
    const expired = paid && (ent.status !== 'active' || (until && until * 1000 < Date.now()));
    if (paid && !expired) {
      el.className = 'banner active show';
      el.innerHTML = '<span class="dot"></span><span><strong>Allo Plus is active</strong> until ' + esc(fmtDate(until)) +
        '. Plans here don’t auto-charge — come back any time to renew.</span>';
    } else if (expired) {
      el.className = 'banner expired show';
      el.innerHTML = '<span class="dot"></span><span>Your Allo Plus expired' + (until ? ' on ' + esc(fmtDate(until)) : '') +
        '. Renew below to turn speaking missions and the higher AI allowance back on — your progress is safe.</span>';
    } else {
      el.className = 'banner free show';
      el.innerHTML = '<span class="dot"></span><span>You’re on the <strong>Free</strong> plan — every core lesson is included. Upgrade any time below.</span>';
    }
  }

  function renderPlans(plans, providers, entitlement) {
    const grid = $('planCards');
    const paid = plans.filter(p => p.price_npr > 0).sort((a, b) => a.price_npr - b.price_npr);
    const free = plans.find(p => p.price_npr === 0);
    const featured = paid.find(p => p.duration_days > 30);
    const signedIn = !!entitlement;
    const currentPlan = entitlement ? entitlement.plan : null;
    const note = providerNote(providers);

    const freeCard = free ? (
      '<article class="plan' + (currentPlan === 'free' ? ' current' : '') + '">' +
        (currentPlan === 'free' ? '<span class="flag">Your current plan</span>' : '') +
        '<h2>' + esc(free.name) + '</h2>' +
        '<p class="desc">Everything you need to start speaking.</p>' +
        '<div class="price"><span class="amount">' + esc(fmtNpr(0)) + '</span><span class="per">forever</span></div>' +
        featureList(free) +
        '<div class="methods">' + (signedIn
          ? '<a class="free-cta" href="/app">Keep learning →</a>'
          : '<a class="free-cta" href="/signup">Create free account</a>') + '</div>' +
      '</article>'
    ) : '';

    const paidCards = paid.map(p => {
      const copy = planCopy(p);
      const active = entitlement && entitlement.status === 'active' &&
        (!entitlement.valid_until || entitlement.valid_until * 1000 > Date.now());
      const isCurrent = currentPlan === p.id && active;
      const buttons = methodButtons(p, providers);
      return '<article class="plan' + (p === featured ? ' featured' : '') + (isCurrent ? ' current' : '') + '">' +
        (p === featured ? '<span class="badge">Best value</span>' : '') +
        (isCurrent ? '<span class="flag">Your current plan</span>' : '') +
        '<h2>' + esc(p.name) + '</h2>' +
        '<p class="desc">' + esc(p.duration_days > 30 ? 'One payment, ' + Math.round(p.duration_days / 30) + ' months of Plus.' : 'Full Plus, month to month.') + '</p>' +
        '<div class="price"><span class="amount">' + esc(fmtNpr(p.price_npr)) + '</span><span class="per">' + esc(copy.per) + '</span>' +
        (copy.equiv ? '<span class="equiv">' + esc(copy.equiv) + '</span>' : '') + '</div>' +
        featureList(p) +
        (buttons ? '<p class="pay-label">Pay with</p><div class="methods">' + buttons + '</div>' : '') +
        (note ? '<p class="method-note">' + esc(note) + '</p>' : '') +
        '<p class="plan-msg" data-msg="' + esc(p.id) + '" role="alert"></p>' +
      '</article>';
    }).join('');

    grid.innerHTML = freeCard + paidCards;
  }

  async function startCheckout(btn) {
    const msg = document.querySelector('[data-msg="' + btn.dataset.plan + '"]');
    document.querySelectorAll('button.pay').forEach(b => { b.disabled = true; });
    msg.textContent = 'Opening ' + (PROVIDER_NAMES[btn.dataset.provider] || 'payment') + '…';
    const r = await api('/api/payments/checkout', { method: 'POST',
      body: JSON.stringify({ plan_id: btn.dataset.plan, provider: btn.dataset.provider }) });
    if (r.status === 401) {
      msg.textContent = 'Please sign in first — your plan attaches to your account.';
      document.querySelectorAll('button.pay').forEach(b => { b.disabled = false; });
      return;
    }
    if (!r.ok) {
      msg.textContent = r.data.detail || 'Could not start checkout. Try again in a moment.';
      document.querySelectorAll('button.pay').forEach(b => { b.disabled = false; });
      return;
    }
    if (r.data.method === 'form_post' && r.data.fields) {
      const form = document.createElement('form');
      form.method = 'POST'; form.action = r.data.checkout_url;
      for (const [key, value] of Object.entries(r.data.fields)) {
        const input = document.createElement('input'); input.type = 'hidden'; input.name = key; input.value = value;
        form.appendChild(input);
      }
      document.body.appendChild(form); form.submit();
    } else {
      window.location.assign(r.data.checkout_url);
    }
  }

  let bound = false;
  function render(state) {
    renderAccountBanner(state.entitlement, state.entReady);
    if (!state.plans.length) { $('planCards').innerHTML = '<p class="fine">No plans are configured yet. Check back soon.</p>'; return; }
    renderPlans(state.plans, state.providers, state.entitlement);
    if (!bound) {
      bound = true;
      $('planCards').addEventListener('click', (event) => {
        const btn = event.target.closest('button.pay');
        if (btn && !btn.disabled) startCheckout(btn);
      });
    }
  }

  function boot() {
    // Render immediately from the server-embedded catalog — the page must
    // never depend on a fetch to show its primary content.
    const state = { plans: fallbackPlans(), providers: null, entitlement: null, entReady: false };
    render(state);
    (async () => {
      const [plansRes, providersRes, entRes] = await Promise.all([
        api('/api/plans').catch(() => null),
        api('/api/payments/providers').catch(() => null),
        api('/api/me/entitlements').catch(() => null),
      ]);
      if (plansRes && plansRes.ok && plansRes.data.plans && plansRes.data.plans.length) {
        state.plans = plansRes.data.plans;
      }
      if (providersRes && providersRes.ok && Array.isArray(providersRes.data.providers)) {
        state.providers = providersRes.data.providers;
      }
      state.entitlement = (entRes && entRes.ok && entRes.data.plan) ? entRes.data : null;
      state.entReady = true;
      render(state);
    })();
  }

  boot();
})();
