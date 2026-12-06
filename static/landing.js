// ============================================================
// Allo — Nova-style landing behaviour.
// Progressive enhancement: all copy stays in the HTML without JS.
// ============================================================

(() => {
    'use strict';

    const prefersReducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches ?? false;

    // ---------------- Mobile navigation ----------------

    const navToggle = document.getElementById('navToggle');
    const navLinks = document.getElementById('navLinks');

    function setNavOpen(open) {
        if (!navLinks || !navToggle) return;
        navLinks.classList.toggle('is-open', open);
        navToggle.setAttribute('aria-expanded', String(open));
    }

    function isNavOpen() {
        return Boolean(navLinks && navLinks.classList.contains('is-open'));
    }

    navToggle?.addEventListener('click', () => setNavOpen(!isNavOpen()));
    navLinks?.addEventListener('click', (event) => {
        if (event.target.closest('a')) setNavOpen(false);
    });
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && isNavOpen()) {
            setNavOpen(false);
            navToggle?.focus();
        }
    });
    document.addEventListener('click', (event) => {
        if (!isNavOpen()) return;
        if (event.target.closest('#navLinks') || event.target.closest('#navToggle')) return;
        setNavOpen(false);
    });

    document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
        anchor.addEventListener('click', (event) => {
            const href = anchor.getAttribute('href');
            if (!href || href === '#') return;
            const target = document.querySelector(href);
            if (!target) return;
            event.preventDefault();
            setNavOpen(false);
            target.scrollIntoView({ behavior: prefersReducedMotion ? 'auto' : 'smooth', block: 'start' });
            target.setAttribute('tabindex', '-1');
            target.focus({ preventScroll: true });
        });
    });

    // ---------------- Top bar and sticky nav ----------------

    const topBar = document.getElementById('topBar');
    const topBarClose = document.getElementById('topBarClose');
    const navbar = document.getElementById('navbar');

    function syncChrome() {
        const scrolled = window.scrollY > 40;
        topBar?.classList.toggle('dismissed', scrolled);
        navbar?.classList.toggle('scrolled', scrolled);
    }
    window.addEventListener('scroll', syncChrome, { passive: true });
    syncChrome();
    topBarClose?.addEventListener('click', () => topBar?.classList.add('dismissed'));

    // ---------------- Typing prompt ----------------

    const PROMPTS = [
        'Create a French study plan for A1 beginners.',
        'Explain the passé composé in simple terms.',
        'Audit my writing and explain every correction.',
        'What is the fastest way to practise speaking?'
    ];
    const typed = document.getElementById('typedPrompt');
    const next = document.getElementById('nextPrompt');
    let promptIndex = 0, charIndex = 0, typingTimer = null;

    if (next) next.textContent = PROMPTS[1];
    function typePrompt() {
        if (!typed) return;
        const prompt = PROMPTS[promptIndex];
        if (charIndex < prompt.length) {
            charIndex += 1;
            typed.textContent = prompt.slice(0, charIndex);
            typingTimer = window.setTimeout(typePrompt, 38);
        } else {
            typingTimer = window.setTimeout(deletePrompt, 2600);
        }
    }
    function deletePrompt() {
        if (!typed) return;
        charIndex = Math.max(0, charIndex - 2);
        typed.textContent = PROMPTS[promptIndex].slice(0, charIndex);
        if (charIndex > 0) {
            typingTimer = window.setTimeout(deletePrompt, 14);
        } else {
            promptIndex = (promptIndex + 1) % PROMPTS.length;
            if (next) next.textContent = PROMPTS[(promptIndex + 1) % PROMPTS.length];
            typingTimer = window.setTimeout(typePrompt, 250);
        }
    }
    if (typed) {
        if (prefersReducedMotion) typed.textContent = PROMPTS[0];
        else typePrompt();
    }

    // ---------------- Product tab strip ----------------

    const tabStrip = document.getElementById('tabStrip');
    const tabs = tabStrip ? [...tabStrip.querySelectorAll('.tab')] : [];
    let activeTab = 0, paused = false, autoAdvance = null;

    function selectTab(index) {
        activeTab = index;
        tabs.forEach((tab, i) => {
            tab.classList.toggle('active', i === index);
            tab.setAttribute('aria-selected', String(i === index));
        });
        if (tabStrip) {
            tabStrip.style.transform = `translateX(-${index * 33}vw)`;
            tabStrip.style.visibility = 'visible';
        }
    }
    function stopAuto() {
        if (autoAdvance) { window.clearInterval(autoAdvance); autoAdvance = null; }
    }
    function startAuto() {
        if (prefersReducedMotion || paused || !tabs.length) return;
        stopAuto();
        autoAdvance = window.setInterval(() => selectTab((activeTab + 1) % tabs.length), 2400);
    }
    tabs.forEach((tab, i) => {
        tab.addEventListener('click', () => { selectTab(i); paused = true; stopAuto(); });
        tab.addEventListener('mouseenter', stopAuto);
        tab.addEventListener('mouseleave', startAuto);
        tab.addEventListener('focus', stopAuto);
        tab.addEventListener('blur', startAuto);
    });
    selectTab(0);
    startAuto();

    // ---------------- Reviews ----------------

    const REVIEWS = [
        { name: 'Pip', role: 'Your French tutor', quote: '“Bonjour. I will help you speak, not just memorise.”' },
        { name: 'Pip', role: 'Your French tutor', quote: '“One small step at a time, every day.”' },
        { name: 'Pip', role: 'Your French tutor', quote: '“Ask why a sentence works, not just what it means.”' }
    ];
    const reviewName = document.querySelectorAll('[data-review="name"]')[0];
    const reviewRole = document.querySelectorAll('[data-review="role"]')[0];
    const reviewQuote = document.querySelectorAll('[data-review="quote"]')[0];
    const reviewBody = document.querySelector('.review-body');
    const reviewNumber = document.querySelector('.review-num');
    const reviewGhost = document.getElementById('reviewGhost');
    let reviewIndex = 0;

    function applyReview() {
        const review = REVIEWS[reviewIndex];
        if (reviewName) reviewName.textContent = review.name;
        if (reviewRole) reviewRole.textContent = review.role;
        if (reviewQuote) reviewQuote.textContent = review.quote;
        if (reviewNumber) reviewNumber.textContent = `[${String(reviewIndex + 1).padStart(2, '0')}]`;
        if (reviewGhost) reviewGhost.textContent = REVIEWS[(reviewIndex + 1) % REVIEWS.length].quote;
        reviewBody?.classList.remove('swapping');
    }
    function swapReview(delta) {
        reviewIndex = (reviewIndex + delta + REVIEWS.length) % REVIEWS.length;
        if (prefersReducedMotion || !reviewBody) { applyReview(); return; }
        reviewBody.classList.add('swapping');
        window.setTimeout(applyReview, 450);
    }
    document.getElementById('reviewPrev')?.addEventListener('click', () => swapReview(-1));
    document.getElementById('reviewNext')?.addEventListener('click', () => swapReview(1));

    // ---------------- Right rail label ----------------

    const railLabel = document.getElementById('railLabel');
    const sectionIds = ['intro', 'product', 'reviews'];
    const sectionNames = ['INTRO', 'PRODUCT', 'REVIEWS'];
    function updateRail() {
        if (!railLabel) return;
        let index = 0;
        sectionIds.forEach((id, i) => {
            const section = document.getElementById(id);
            if (!section) return;
            const box = section.getBoundingClientRect();
            if (box.top < window.innerHeight / 2 && box.bottom > window.innerHeight / 2) index = i;
        });
        railLabel.style.top = `${index * 31}%`;
        railLabel.innerHTML = `<span class="dial">◔</span> ${sectionNames[index]}`;
    }
    window.addEventListener('scroll', updateRail, { passive: true });
    updateRail();

    // ---------------- Section reveals ----------------

    const revealItems = [...document.querySelectorAll('.rv')];
    if (prefersReducedMotion || !('IntersectionObserver' in window)) {
        revealItems.forEach((item) => item.classList.add('in'));
    } else {
        const revealObserver = new IntersectionObserver((entries, observer) => {
            entries.forEach((entry) => {
                if (!entry.isIntersecting) return;
                entry.target.classList.add('in');
                observer.unobserve(entry.target);
            });
        }, { threshold: 0.15 });
        revealItems.forEach((item) => revealObserver.observe(item));
    }

    // Stop the typing loop when the tab is hidden.
    document.addEventListener('visibilitychange', () => {
        if (document.hidden) window.clearTimeout(typingTimer);
        else if (!prefersReducedMotion && typed && !charIndex) typePrompt();
    });
})();
