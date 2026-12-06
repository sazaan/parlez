// ============================================================
// Allo — landing page behaviour
// Progressive enhancement: the page is fully readable without JS.
// Motion is load-in only (CSS); nothing fades in on scroll.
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

    // Close the menu after choosing a destination on mobile.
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

    // ---------------- Smooth anchor scrolling ----------------
    // Close the menu first so the destination is not scrolled under an open panel.

    document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
        anchor.addEventListener('click', (event) => {
            const href = anchor.getAttribute('href');
            if (!href || href === '#') return;
            const target = document.querySelector(href);
            if (!target) return;
            event.preventDefault();
            setNavOpen(false);
            target.scrollIntoView({
                behavior: prefersReducedMotion ? 'auto' : 'smooth',
                block: 'start'
            });
            // Move focus for keyboard and screen-reader users.
            target.setAttribute('tabindex', '-1');
            target.focus({ preventScroll: true });
        });
    });

    // ---------------- Navbar hairline on scroll ----------------

    const navbar = document.getElementById('navbar');
    if (navbar) {
        const syncNavbar = () => navbar.classList.toggle('is-stuck', window.scrollY > 8);
        syncNavbar();
        window.addEventListener('scroll', syncNavbar, { passive: true });
    }
})();

// ============================================================
// Allo — two-scene hero motion engine.
// Every animated value is computed in render(now); no CSS keyframes.
// ============================================================

(() => {
    'use strict';

    const frame = document.getElementById('frame');
    const scene = document.getElementById('scene');
    if (!frame || !scene) return;

    const el = (id) => document.getElementById(id);
    const wBack = el('wBack'), wFront = el('wFront'), cloudA = el('cloudA');
    const t1 = el('t1'), h2 = el('h2'), p2 = el('p2'), btn2 = el('btn2');
    const boat = el('boat'), island = el('island'), pip = el('pip');
    const books = el('books'), frondsL = el('frondsL'), frondsR = el('frondsR');
    const shade = el('shade'), ping = el('ping'), cur = el('cur');
    const logo = document.querySelector('.navbar .brand') || document.querySelector('.brand');
    const SVG_NS = 'http://www.w3.org/2000/svg';

    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches ?? false;
    const fine = window.matchMedia?.('(hover: hover) and (pointer: fine)')?.matches ?? false;
    if (fine) document.documentElement.classList.add('fine');

    const LAY = {
        land: {
            w: 1600, h: 900,
            wave: {y0: 748, y1: 272, gap0: 1, gap1: .6},
            ship: {x0: 1130, w0: 710, x1: 1345, w1: 176},
            palm: {x: -92, y: -112, w: 620}, capt: {x: 120, y: 318, w: 540}, chest: {x: 640, y: 628, w: 200},
            bushL: {x: 96, y: 716, w: 700}, bushR: {x: 1370, y: 740, w: 300}
        },
        port: {
            w: 800, h: 1500,
            wave: {y0: 1300, y1: 430, gap0: 1, gap1: .7},
            ship: {x0: 420, w0: 620, x1: 640, w1: 150},
            palm: {x: -150, y: -60, w: 560}, capt: {x: 20, y: 440, w: 600}, chest: {x: 560, y: 830, w: 190},
            bushL: {x: -40, y: 1330, w: 520}, bushR: {x: 570, y: 1340, w: 260}
        }
    };
    const BACK = [
        {dy: -100, a: 20, k: 1.5, v: .9, ph: 0, fill: '#DCD7C7'},
        {dy: -52, a: 23, k: 1.9, v: 1.15, ph: 1.7, fill: '#FFFFFF'}
    ];
    const FRONT = [
        {dy: 0, a: 25, k: 1.7, v: 1.3, ph: 3.1, fill: '#F7F6F4'},
        {dy: 26, a: 18, k: 2.4, v: 1, ph: 4.4, span: [.06, .44]},
        {dy: 48, a: 22, k: 1.45, v: 1.4, ph: .6, fill: '#FFFFFF'},
        {dy: 76, a: 15, k: 2.1, v: 1.2, ph: 5.1, span: [.52, .97]},
        {dy: 104, a: 24, k: 1.8, v: 1.25, ph: 2.2, fill: '#FFFFFF'},
        {dy: 130, a: 14, k: 2.7, v: 1, ph: 1.1, span: [.0, .62]},
        {dy: 158, a: 20, k: 1.6, v: 1.1, ph: 3.8}
    ];
    const ART = {
        boat: [420, 300], island: [560, 360], pip: [158, 256],
        books: [220, 180], frondsL: [420, 220], frondsR: [420, 220]
    };
    const PIP_W = 220;

    const mix = (a, b, k) => a + (b - a) * k;
    const clamp = (v) => Math.max(0, Math.min(1, v));
    const seg = (p, a, b) => clamp((p - a) / (b - a));
    const io = (k) => k < .5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    const out = (k) => 1 - Math.pow(1 - k, 3);
    const back = (k) => 1 + 2.4 * Math.pow(k - 1, 3) + 1.4 * Math.pow(k - 1, 2);

    let L = LAY.land, S = 1, DX = 0, DY = 0, DW = 1600, DH = 900;
    let p = 0, pFrom = 0, pTo = 0, pT0 = 0, wheelLocked = false;
    let DUR = 2100;
    if (reduced) DUR = 1;
    const t0 = performance.now();
    const paths = [];

    function yAt(l, x, t, prog) {
        const W = L.wave;
        const base = mix(W.y0, W.y1, prog) + l.dy * mix(W.gap0, W.gap1, prog);
        const a = l.a * mix(1, .72, prog);
        const f = 2 * Math.PI / 1100 * l.k * (1 - .35 * prog);
        return base + a * Math.sin(f * x + t * l.v + l.ph) + a * .45 * Math.sin(f * 2.3 * x - t * l.v * .7 + l.ph * 1.7);
    }

    function go(to) {
        if (to === pTo) return;
        pFrom = p; pTo = to; pT0 = performance.now();
    }

    function resize() {
        const W = frame.clientWidth, H = frame.clientHeight;
        const portrait = H > W;
        document.documentElement.classList.toggle('portrait', portrait);
        L = portrait ? LAY.port : LAY.land;
        S = Math.min(W / L.w, H / L.h);
        DW = W / S; DH = H / S;
        DX = (DW - L.w) / 2; DY = (DH - L.h) / 2;
        scene.style.width = L.w + 'px';
        scene.style.height = L.h + 'px';
        scene.style.transform = `translate(${DX * S}px, ${DY * S}px) scale(${S})`;

        for (const svg of [wBack, wFront]) {
            svg.setAttribute('viewBox', `${-DX - 20} ${-DY - 40} ${DW + 40} ${DH + 80}`);
            svg.setAttribute('width', DW + 40);
            svg.setAttribute('height', DH + 80);
            svg.style.left = (-DX - 20) + 'px';
            svg.style.top = (-DY - 40) + 'px';
        }
        paths.length = 0;
        for (const [svg, layers] of [[wBack, BACK], [wFront, FRONT]]) {
            while (svg.firstChild) svg.removeChild(svg.firstChild);
            for (const layer of layers) {
                const path = document.createElementNS(SVG_NS, 'path');
                path.setAttribute('stroke', '#191512');
                path.setAttribute('stroke-width', '3.2');
                path.setAttribute('stroke-linecap', 'round');
                svg.appendChild(path);
                paths.push([path, layer]);
            }
        }
        for (const key of Object.keys(ART)) {
            const node = el(key);
            if (node) { node.style.left = '0px'; node.style.top = '0px'; }
        }
        drawShade();
    }

    function waveD(l, t, prog) {
        const x0 = -DX - 20, x1 = L.w + DX + 20;
        const a = l.span ? mix(x0, x1, l.span[0]) : x0;
        const b = l.span ? mix(x0, x1, l.span[1]) : x1;
        let d = '';
        for (let x = a; x <= b + 1; x += 22) {
            d += (d ? 'L' : 'M') + x.toFixed(1) + ' ' + yAt(l, Math.min(x, b), t, prog).toFixed(1) + ' ';
        }
        if (l.fill) d += `L ${b.toFixed(1)} ${DH + 40} L ${a.toFixed(1)} ${DH + 40} Z`;
        return d.trim();
    }

    function drawShade() {
        if (!shade) return;
        const ctx = shade.getContext('2d');
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.scale(.5, .5);
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(0, 0, 128, 72);
        ctx.strokeStyle = 'rgba(120,114,96,.9)';
        ctx.lineCap = 'round';
        const strokes = [
            [-10, 26, 38, -8, 8], [-8, 46, 58, -2, 5], [-10, 62, 74, 6, 4],
            [14, 78, 96, 16, 4], [40, 82, 118, 22, 3], [78, 80, 140, 34, 5],
            [-12, 74, 22, 56, 6]
        ];
        for (const [x0, y0, x1, y1, width] of strokes) {
            ctx.lineWidth = width;
            ctx.beginPath();
            ctx.moveTo(x0, y0);
            ctx.quadraticCurveTo((x0 + x1) / 2 + 6, (y0 + y1) / 2 + 8, x1, y1);
            ctx.stroke();
        }
    }

    function sizeSprite(node, key, width) {
        if (!node) return;
        const [aw, ah] = ART[key];
        node.setAttribute('width', width);
        node.setAttribute('height', width * ah / aw);
    }

    function setTransform(node, x, y, rotation, scale) {
        if (!node) return;
        const s = scale === undefined ? '' : ` scale(${scale})`;
        const r = rotation ? ` rotate(${rotation}deg)` : '';
        node.style.transform = `translate(${x}px, ${y}px)${r}${s}`;
    }

    let curX = window.innerWidth / 2, curY = window.innerHeight / 2;
    let targetX = curX, targetY = curY, pressed = false, overLink = false;
    let pingT = 0, pingX = 0, pingY = 0;

    if (fine) {
        document.addEventListener('pointermove', (event) => {
            targetX = event.clientX; targetY = event.clientY;
            overLink = Boolean(event.target.closest?.('a, button'));
        }, {passive: true});
        document.addEventListener('pointerdown', (event) => {
            pressed = true;
            pingT = performance.now(); pingX = event.clientX; pingY = event.clientY;
        }, {passive: true});
        document.addEventListener('pointerup', () => { pressed = false; }, {passive: true});
    }

    function render(now) {
        const k = seg(now, pT0, pT0 + DUR);
        p = mix(pFrom, pTo, io(k));
        let t = (now - t0) / 1000;
        if (reduced) t = 0;

        for (const [path, layer] of paths) {
            path.setAttribute('d', waveD(layer, t, p));
            path.style.fill = layer.fill || 'none';
        }

        const c = L.ship;
        const sw = mix(c.w0, c.w1, p);
        const sx = mix(c.x0, c.x1, p);
        const sh = sw * 2002 / 1961;
        const wy = yAt(FRONT[0], sx, t, p);
        const slope = (yAt(FRONT[0], sx + 90, t, p) - yAt(FRONT[0], sx - 90, t, p)) / 180;
        sizeSprite(boat, 'boat', sw);
        boat.style.transformOrigin = '50% 100%';
        setTransform(boat, sx - sw / 2, wy + sw * .05 - sh, Math.atan(slope) * 57.3 * .75);

        if (cloudA) {
            const left = ((L.w * .72 - t * 16) % (L.w + 700) + (L.w + 700)) % (L.w + 700) - 400;
            cloudA.style.opacity = String(1 - seg(p, .3, .7));
            setTransform(cloudA, left, L === LAY.port ? 110 : 150, 0);
        }

        let intro = reduced ? 1 : out(seg(now, t0 + 200, t0 + 1100));
        if (t1) {
            t1.style.opacity = String(intro * (1 - seg(p, .62, .7)));
            setTransform(t1, 0, (1 - intro) * 26 - p * 40, 0);
            t1.style.pointerEvents = p > .1 ? 'none' : '';
            t1.style.visibility = p > .7 ? 'hidden' : 'visible';
        }
        if (logo) logo.style.opacity = String(1 - seg(p, .12, .3));

        const e = io(seg(p, .04, .92));
        sizeSprite(island, 'island', L.palm.w);
        setTransform(island, L.palm.x + mix(-L.palm.w - 80, 0, e), L.palm.y + mix(-170, 0, e), Math.sin(t * .8) * .7);
        const islandH = L.palm.w * 360 / 560;
        const pipH = PIP_W * 256 / 158;
        sizeSprite(pip, 'pip', PIP_W);
        setTransform(pip, L.palm.x + L.palm.w * .55 + mix(-L.capt.w - 160, 0, e),
            L.palm.y + islandH - pipH + mix(-170, 0, e), Math.sin(t * 1.1) * .5 * p);
        sizeSprite(books, 'books', L.chest.w);
        setTransform(books, L.chest.x + mix(-L.chest.w - 720, 0, e), L.chest.y + mix(120, 0, e), 0);

        const b = out(seg(p, .5, 1));
        sizeSprite(frondsL, 'frondsL', L.bushL.w);
        setTransform(frondsL, L.bushL.x, L.bushL.y + mix(340, 0, b), 0);
        sizeSprite(frondsR, 'frondsR', L.bushR.w);
        setTransform(frondsR, L.bushR.x, L.bushR.y + mix(300, 0, b), 0);

        const hk = seg(p, .42, .82);
        if (h2) { h2.style.opacity = String(hk * hk); setTransform(h2, 0, mix(70, 0, out(hk)), 0); }
        const pk = seg(p, .76, .92);
        if (p2) { p2.style.opacity = String(pk); setTransform(p2, 0, mix(16, 0, pk), 0); }
        const bk = seg(p, .86, 1);
        if (btn2) {
            btn2.style.opacity = String(bk);
            btn2.style.transform = `scale(${mix(.7, 1, back(bk))})`;
        }
        if (t2) {
            t2.style.pointerEvents = p > .9 ? '' : 'none';
            t2.style.visibility = p > .9 ? 'visible' : 'hidden';
        }

        if (shade && !reduced) {
            shade.style.transform = `translate(${Math.sin(t * .35) * 2.2}%, ${Math.cos(t * .27) * 1.6}%) rotate(${Math.sin(t * .22) * .8}deg)`;
        }

        if (fine && cur) {
            const dt = Math.min(.05, (now - (cur.last || now)) / 1000);
            cur.last = now;
            const f = 1 - Math.exp(-dt * 22);
            curX += (targetX - curX) * f;
            curY += (targetY - curY) * f;
            const scale = pressed ? .7 : overLink ? 1.35 : 1;
            cur.style.transform = `translate(${curX}px, ${curY}px) scale(${scale})`;
            if (ping) {
                const age = now - pingT;
                if (age >= 0 && age < 650) {
                    const kp = out(age / 650);
                    ping.style.transform = `translate(${pingX}px, ${pingY}px) scale(${1 + kp * 1.9})`;
                    ping.style.opacity = String(1 - age / 650);
                } else {
                    ping.style.opacity = '0';
                }
            }
        }
    }

    document.querySelectorAll('[data-go]').forEach((node) => {
        node.addEventListener('click', (event) => {
            event.preventDefault();
            if (Number(node.getAttribute('data-go')) === 1) go(1);
            else go(0);
        });
    });

    window.addEventListener('wheel', (event) => {
        const box = frame.getBoundingClientRect();
        if (box.bottom <= 0 || box.top >= window.innerHeight || p === 1) return;
        if (Math.abs(event.deltaY) <= 8) return;
        event.preventDefault();
        if (wheelLocked) return;
        wheelLocked = true;
        window.setTimeout(() => { wheelLocked = false; }, 1200);
        if (event.deltaY > 8) go(1); else go(0);
    }, {passive: false});

    window.__alloHeroState = () => ({p, reduced});
    resize();
    window.addEventListener('resize', resize);
    (function loop(n) { render(n); requestAnimationFrame(loop); })(t0);
})();
