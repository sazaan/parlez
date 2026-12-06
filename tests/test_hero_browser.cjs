// Browser checks for the Allo video-scrub hero. Run with:
// NODE_PATH=/tmp/opencode/node_modules node tests/test_hero_browser.cjs
// (playwright-core is installed outside this repo's node_modules)
const { chromium } = require('playwright-core');
const assert = require('node:assert/strict');

const EXE = process.env.HOME + '/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell';
const URL = process.env.HERO_URL || 'http://127.0.0.1:8765/';

(async () => {
  const browser = await chromium.launch({ executablePath: EXE, args: ['--no-sandbox'] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  await page.goto(URL, { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(1500);

  const fallback = await page.evaluate(() => {
    const hero = document.querySelector('section.hero');
    const h1 = hero.querySelector('.hero-h1');
    const pip = document.querySelector('.hero-pip');
    return {
      bg: getComputedStyle(hero).backgroundColor,
      color: getComputedStyle(h1).color,
      pipHeight: pip ? pip.getBoundingClientRect().height / window.innerHeight : 1,
      fallback: !!pip
    };
  });
  assert.equal(fallback.fallback, true, 'placeholder video should fall back to static Pip');
  assert.equal(fallback.bg, 'rgb(253, 251, 247)', 'fallback hero uses the cream paper base');
  assert.equal(fallback.color, 'rgb(124, 45, 63)', 'headline carries the Allo wine brand color');
  assert.ok(fallback.pipHeight <= 0.47, 'Pip must not dominate the hero');

  const navText = await page.evaluate(() => document.querySelector('.hero-nav-links')?.textContent ?? '');
  assert.ok(!navText.includes(','), 'nav links must not be comma separated');

  const navGeometry = await page.evaluate(() => {
    const nav = document.querySelector('nav.hero-nav');
    const brand = document.querySelector('.hero-brand').getBoundingClientRect();
    const links = document.querySelector('.hero-nav-links').getBoundingClientRect();
    const cta = document.querySelector('.hero-nav-cta').getBoundingClientRect();
    return {
      navWidth: nav.getBoundingClientRect().width,
      viewport: window.innerWidth,
      gapBrandToLinks: links.left - brand.right,
      gapLinksToCta: cta.left - links.right,
      linksCenterOffset: Math.abs((links.left + links.right) / 2 - window.innerWidth / 2)
    };
  });
  assert.equal(navGeometry.navWidth, navGeometry.viewport, 'nav must span the full viewport');
  assert.ok(navGeometry.gapBrandToLinks >= 16, 'brand and links must not overlap');
  assert.ok(navGeometry.gapLinksToCta >= 16, 'links and CTA must not overlap');
  assert.ok(navGeometry.linksCenterOffset <= 60, 'links sit centred in the nav');

  const proximity = await page.evaluate(() => {
    const copy = document.querySelector('.hero-copy').getBoundingClientRect();
    const pip = document.querySelector('.hero-pip').getBoundingClientRect();
    return {
      gap: Math.round(pip.left - copy.right),
      copyLeft: Math.round(copy.left),
      pipRightGap: Math.round(window.innerWidth - pip.right)
    };
  });
  assert.ok(proximity.gap >= 40 && proximity.gap <= 300,
    `hero copy and Pip should sit close, gap is ${proximity.gap}px`);
  assert.ok(proximity.copyLeft >= 80, 'text keeps a gap from the left edge');
  assert.ok(proximity.pipRightGap >= 24, 'Pip keeps a gap from the right edge');

  const noEmail = await page.evaluate(() => !document.body.innerText.includes('hello@allo.example'));
  assert.equal(noEmail, true, 'the email pill is removed');

  await page.click('.hero-lang button:nth-child(2)');
  await page.waitForTimeout(300);
  const fr = await page.evaluate(() => ({
    htmlLang: document.documentElement.lang,
    headline: document.querySelector('.hero-h1').textContent,
    footer: document.querySelector('.footer-col h3').textContent
  }));
  assert.equal(fr.htmlLang, 'fr', 'switching to French sets the document language');
  assert.equal(fr.headline, 'Parlez français avec confiance.');
  assert.equal(fr.footer, 'Produit');

  await page.click('.hero-lang button:nth-child(1)');
  await page.waitForTimeout(300);
  const en = await page.evaluate(() => ({
    htmlLang: document.documentElement.lang,
    headline: document.querySelector('.hero-h1').textContent
  }));
  assert.equal(en.htmlLang, 'en', 'switching back restores English');
  assert.equal(en.headline, 'Speak French with confidence.');

  const anchorsResolve = await page.evaluate(() =>
    [...document.querySelectorAll('nav a[href^="#"]')].every(a => !!document.querySelector(a.getAttribute('href'))));
  assert.equal(anchorsResolve, true, 'all nav anchors must resolve');

  await page.mouse.move(1200, 400);
  await page.mouse.move(300, 400);
  await page.waitForTimeout(150);
  assert.deepEqual(errors, [], 'mouse scrub must not throw with a failed video');

  const overlayClosed = await page.evaluate(() => ({
    inert: document.getElementById('mobile-menu').hasAttribute('inert'),
    visibility: getComputedStyle(document.getElementById('mobile-menu')).visibility
  }));
  assert.equal(overlayClosed.inert, true);
  assert.equal(overlayClosed.visibility, 'hidden');

  const rm = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
  const rmPage = await rm.newPage();
  await rmPage.goto(URL, { waitUntil: 'domcontentloaded' });
  await rmPage.waitForTimeout(150);
  const reduced = await rmPage.evaluate(() => ({
    text: document.body.innerText.includes('So, shall we begin?'),
    bar: getComputedStyle(document.querySelector('nav button span')).transitionDuration
  }));
  assert.equal(reduced.text, true, 'reduced motion shows the full line');
  assert.equal(reduced.bar, '0s', 'reduced motion disables hamburger transition');

  console.log('hero browser checks passed');
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
