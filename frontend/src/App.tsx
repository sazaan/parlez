import { useEffect, useRef, useState } from 'react';
import { useTypewriter } from './useTypewriter';

const VIDEO_SRC = 'https://YOUR-HOST/coco-parrot-scrub.mp4';
const SENSITIVITY = 0.8;

type Lang = 'en' | 'fr';

const reduceMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches ?? false;

const NAV = [
  { href: '#course-path', en: 'Lessons', fr: 'Leçons' },
  { href: '#features', en: 'Practice', fr: 'Pratique' },
  { href: '#about', en: 'Community', fr: 'Communauté' },
  { href: '#pricing', en: 'Pricing', fr: 'Tarifs' }
];

const COPY = {
  cta: { en: 'Start learning', fr: 'Commencer' },
  kicker: {
    en: "Allo, meet Pip,\nAllo's very own French-speaking parrot",
    fr: "Allo, voici Pip,\nle perroquet francophone d'Allo"
  },
  headline: { en: 'Speak French with confidence.', fr: 'Parlez français avec confiance.' },
  typed: {
    en: 'Glad you flew in. A little French each day goes a long way. So, shall we begin?',
    fr: "Content de vous voir. Un peu de français chaque jour porte loin. Alors, on commence ?"
  },
  actions: [
    { en: 'Start my first lesson', fr: 'Commencer ma première leçon', href: '/signup', primary: true },
    { en: 'See how it works', fr: 'Voir comment ça marche', href: '#features', primary: false }
  ],
  facts: {
    en: ['Free to start', 'A1–B2 practice pathways', 'TEF/TCF-style practice', 'English or French'],
    fr: ['Gratuit pour commencer', 'Parcours d’exercices A1–B2', 'Entraînement type TEF/TCF', 'En anglais ou en français']
  },
  tagline: {
    en: 'From your first bonjour\nto B2, at your own pace.',
    fr: "De votre premier bonjour\njusqu'au B2, à votre rythme."
  },
  scrollCue: { en: 'Scroll', fr: 'Défiler' }
};

function LanguageToggle({ lang, setLang }: { lang: Lang; setLang: (value: Lang) => void }) {
  return (
    <div className="hero-lang" role="group" aria-label="Language">
      {(['en', 'fr'] as Lang[]).map((code) => (
        <button
          key={code}
          type="button"
          className={lang === code ? 'hero-lang-active' : ''}
          aria-pressed={lang === code}
          onClick={() => setLang(code)}
        >{code.toUpperCase()}</button>
      ))}
    </div>
  );
}

function Navbar({ open, setOpen, lang, setLang }: {
  open: boolean; setOpen: (value: boolean) => void; lang: Lang; setLang: (value: Lang) => void;
}) {
  const [scrolled, setScrolled] = useState(false);
  const toggleRef = useRef<HTMLButtonElement>(null);
  const firstLinkRef = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > window.innerHeight * 0.7);
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
    return () => window.removeEventListener('scroll', onScroll);
  }, []);
  useEffect(() => {
    if (open) firstLinkRef.current?.focus();
    else toggleRef.current?.focus();
  }, [open]);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && open) setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, setOpen]);
  return (
    <>
      <nav className={`hero-nav ${scrolled ? 'nav-solid' : ''}`}>
        <a href="/" className="hero-brand">
          <img src="/static/logo.svg" alt="" width="26" height="26" />
          <span>Allo</span>
        </a>

        <div className="hero-nav-links">
          {NAV.map((link) => (
            <a key={link.href} href={link.href}>{lang === 'fr' ? link.fr : link.en}</a>
          ))}
        </div>

        <LanguageToggle lang={lang} setLang={setLang} />
        <a href="/signup" className="hero-nav-cta">{lang === 'fr' ? COPY.cta.fr : COPY.cta.en}</a>

        <button
          ref={toggleRef}
          type="button"
          aria-label="Toggle menu"
          aria-expanded={open}
          aria-controls="mobile-menu"
          onClick={() => setOpen(!open)}
          className="hero-burger"
        >
          <span className={open ? 'burger-open-top' : ''} />
          <span className={open ? 'burger-open-mid' : ''} />
          <span className={open ? 'burger-open-bottom' : ''} />
        </button>
      </nav>

      <div
        id="mobile-menu"
        {...(open ? {} : ({ inert: '' } as Record<string, string>))}
        style={{ visibility: open ? 'visible' : 'hidden' }}
        className={`mobile-menu md:hidden ${open ? 'mobile-menu-open' : ''}`}
        aria-hidden={!open}
      >
        {NAV.map((link, index) => (
          <a
            key={link.href}
            ref={index === 0 ? firstLinkRef : undefined}
            href={link.href}
            onClick={() => setOpen(false)}
            style={{ transitionDelay: open ? `${index * 60}ms` : '0ms' }}
          >{lang === 'fr' ? link.fr : link.en}</a>
        ))}
        <a
          href="/signup"
          onClick={() => setOpen(false)}
          style={{ transitionDelay: open ? `${NAV.length * 60}ms` : '0ms' }}
          className="mobile-menu-cta"
        >{lang === 'fr' ? COPY.cta.fr : COPY.cta.en}</a>
      </div>
    </>
  );
}

function SpeechBubble() {
  const [visible, setVisible] = useState(false);
  const [typing, setTyping] = useState(true);
  useEffect(() => {
    if (reduceMotion()) { setVisible(true); setTyping(false); return; }
    const showTimer = window.setTimeout(() => setVisible(true), 1000);
    const typeTimer = window.setTimeout(() => setTyping(false), 1800);
    return () => { window.clearTimeout(showTimer); window.clearTimeout(typeTimer); };
  }, []);
  return (
    <div className={`hero-bubble ${visible ? 'hero-bubble-in' : ''}`} aria-hidden="true">
      <span className="hero-bubble-sender">Pip</span>
      {typing ? (
        <span className="hero-bubble-dots"><i /><i /><i /></span>
      ) : (
        <span className="hero-bubble-text" style={{ fontFamily: 'var(--font-body)' }}>Allo!</span>
      )}
      <i className="hero-bubble-tail" />
    </div>
  );
}

function HeroActions({ lang }: { lang: Lang }) {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    if (reduceMotion()) { setVisible(true); return; }
    const timer = window.setTimeout(() => setVisible(true), 400);
    return () => window.clearTimeout(timer);
  }, []);
  return (
    <div className={`hero-actions ${visible ? 'hero-actions-in' : ''}`}>
      {COPY.actions.map((action) => (
        <a
          key={action.en}
          href={action.href}
          className={`pill ${action.primary ? 'pill-primary' : 'pill-quiet'}`}
        >{lang === 'fr' ? action.fr : action.en}</a>
      ))}
    </div>
  );
}

function HeroFacts({ lang }: { lang: Lang }) {
  const facts = lang === 'fr' ? COPY.facts.fr : COPY.facts.en;
  return (
    <ul className="hero-facts">
      {facts.map((fact) => <li key={fact}>{fact}</li>)}
    </ul>
  );
}

function ScrollCue({ lang }: { lang: Lang }) {
  return (
    <a href="#features" className="scroll-cue" aria-hidden="true" tabIndex={-1}>
      <span>{lang === 'fr' ? COPY.scrollCue.fr : COPY.scrollCue.en}</span>
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 5v14" /><path d="m19 12-7 7-7-7" />
      </svg>
    </a>
  );
}

/* Tagline reveal: words wake one at a time as the section scrolls into view. */
function TaglineReveal({ lang }: { lang: Lang }) {
  const ref = useRef<HTMLParagraphElement>(null);
  const [inView, setInView] = useState(false);
  const text = lang === 'fr' ? COPY.tagline.fr : COPY.tagline.en;
  const lines = text.split('\n').map((line) => line.split(' '));

  useEffect(() => {
    if (reduceMotion()) { setInView(true); return; }
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) {
        setInView(true);
        observer.disconnect();
      }
    }, { threshold: 0.5 });
    if (ref.current) observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);

  let wordIndex = 0;
  return (
    <section className="tagline section" id="why-allo" aria-label="Why Allo">
      <div className="container">
        <p ref={ref} className={inView ? 'tagline-in' : ''}>
          {lines.map((words, lineIndex) => (
            <span key={lineIndex}>
              {words.map((word) => {
                const delay = wordIndex * 60;
                const accent = word === 'B2,';
                wordIndex += 1;
                return (
                  <span
                    key={`${lineIndex}-${word}-${delay}`}
                    className={`tagline-word${accent ? ' tagline-accent' : ''}${inView ? ' on' : ''}`}
                    style={{ transitionDelay: `${delay}ms` }}
                  >{word}{' '}</span>
                );
              })}
              {lineIndex < lines.length - 1 && <br />}
            </span>
          ))}
        </p>
      </div>
    </section>
  );
}

export default function App() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const targetTime = useRef(0);
  const previousX = useRef<number | null>(null);
  const seeking = useRef(false);
  const seekWatchdog = useRef<number | undefined>(undefined);
  const [videoFailed, setVideoFailed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [lang, setLang] = useState<Lang>(() =>
    window.localStorage.getItem('allo-lang') === 'fr' ? 'fr' : 'en');
  const typed = lang === 'fr' ? COPY.typed.fr : COPY.typed.en;
  const { displayed, done } = useTypewriter(typed);

  useEffect(() => {
    document.documentElement.lang = lang;
    window.localStorage.setItem('allo-lang', lang);
    document.querySelectorAll<HTMLElement>('[data-fr]').forEach((element) => {
      if (element.dataset.en === undefined) element.dataset.en = element.textContent ?? '';
      element.textContent = lang === 'fr' ? (element.dataset.fr ?? '') : (element.dataset.en ?? '');
    });
  }, [lang]);

  useEffect(() => {
    document.documentElement.classList.toggle('hero-fallback', videoFailed);
    return () => document.documentElement.classList.remove('hero-fallback');
  }, [videoFailed]);

  /* Scroll reveals for the static sections below the hero. */
  useEffect(() => {
    const elements = Array.from(document.querySelectorAll('[data-reveal]'));
    if (reduceMotion()) {
      elements.forEach((element) => element.classList.add('revealed'));
      return;
    }
    const observer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add('revealed');
          observer.unobserve(entry.target);
        }
      });
    }, { rootMargin: '0px 0px -8% 0px' });
    elements.forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, []);

  const queueSeek = (video: HTMLVideoElement) => {
    if (Math.abs(video.currentTime - targetTime.current) > 0.01) {
      seeking.current = true;
      video.currentTime = targetTime.current;
      window.clearTimeout(seekWatchdog.current);
      seekWatchdog.current = window.setTimeout(() => { seeking.current = false; }, 600);
    }
  };

  useEffect(() => {
    const onMove = (event: MouseEvent) => {
      const video = videoRef.current;
      if (!video || !video.duration || videoFailed) return;
      if (previousX.current === null) {
        previousX.current = event.clientX;
        return;
      }
      const delta = event.clientX - previousX.current;
      previousX.current = event.clientX;
      targetTime.current = Math.max(0, Math.min(video.duration,
        targetTime.current + (delta / window.innerWidth) * SENSITIVITY * video.duration));
      if (!seeking.current) queueSeek(video);
    };
    window.addEventListener('mousemove', onMove);
    return () => window.removeEventListener('mousemove', onMove);
  }, [videoFailed]);

  const onSeeked = () => {
    const video = videoRef.current;
    if (!video) return;
    seeking.current = false;
    window.clearTimeout(seekWatchdog.current);
    queueSeek(video);
  };

  return (
    <>
      <Navbar open={menuOpen} setOpen={setMenuOpen} lang={lang} setLang={setLang} />

      <section className="hero relative flex min-h-svh flex-col justify-center overflow-hidden px-5 pb-16 pt-24 sm:px-8 md:px-10 max-md:justify-end">
        {!videoFailed ? (
          <>
            <video
              ref={videoRef}
              src={VIDEO_SRC}
              muted
              playsInline
              preload="auto"
              onSeeked={onSeeked}
              onError={() => setVideoFailed(true)}
              className="fixed inset-0 z-0 h-full w-full"
              style={{ objectFit: 'cover', objectPosition: '70% center' }}
              aria-hidden="true"
            />
            <SpeechBubble />
          </>
        ) : (
          <div className="hero-pip-stage" aria-hidden="true">
            <img src="/static/mascot.svg" alt="" className="hero-pip-img" />
            <SpeechBubble />
          </div>
        )}
        {!videoFailed && <div className="pointer-events-none fixed inset-0 z-0 bg-wine-deep/45" aria-hidden="true" />}

        <div className="hero-copy relative z-10">
          <p className="hero-kicker" style={{ whiteSpace: 'pre-line' }}>
            {lang === 'fr' ? COPY.kicker.fr : COPY.kicker.en}
          </p>

          <h1 className="hero-h1 heading-1">{lang === 'fr' ? COPY.headline.fr : COPY.headline.en}</h1>

          <p className="hero-type">
            {displayed}
            {!done && <span className="blink" />}
          </p>

          <HeroActions lang={lang} />
          <HeroFacts lang={lang} />
        </div>

        <ScrollCue lang={lang} />
      </section>

      <TaglineReveal lang={lang} />
    </>
  );
}
