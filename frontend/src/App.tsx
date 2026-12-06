import { useEffect, useRef, useState } from 'react';
import { useTypewriter } from './useTypewriter';

const VIDEO_SRC = 'https://YOUR-HOST/coco-parrot-scrub.mp4';
const SENSITIVITY = 0.8;
const EMAIL = 'hello@allo.example';
const LINKS = [
  { label: 'Lessons', href: '#course-path' },
  { label: 'Practice', href: '#features' },
  { label: 'Community', href: '#about' },
  { label: 'Pricing', href: '#pricing' }
];

const reduceMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches ?? false;

const TYPE_TEXT = 'Glad you flew in. A little French each day goes a long way. So, shall we begin?';

function CopyIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true">
      <rect x="3.5" y="3.5" width="7" height="7" rx="1.5" stroke="currentColor" strokeWidth="1.2" />
      <path d="M8.5 2.5H2.5a1 1 0 0 0-1 1v6" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}

function Navbar({ open, setOpen }: { open: boolean; setOpen: (value: boolean) => void }) {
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
        <a href="/" className="hero-brand" style={{ fontFamily: 'var(--font-heading)' }}>
          <img src="/static/logo.svg" alt="" width="26" height="26" />
          <span>Allo</span>
        </a>

        <div className="hero-nav-links">
          {LINKS.map((link) => (
            <a key={link.label} href={link.href}>{link.label}</a>
          ))}
        </div>

        <a href="/signup" className="hero-nav-cta">Start learning</a>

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
        {LINKS.map((link, index) => (
          <a
            key={link.label}
            ref={index === 0 ? firstLinkRef : undefined}
            href={link.href}
            onClick={() => setOpen(false)}
            style={{ transitionDelay: open ? `${index * 60}ms` : '0ms' }}
          >{link.label}</a>
        ))}
        <a
          href="/signup"
          onClick={() => setOpen(false)}
          style={{ transitionDelay: open ? `${LINKS.length * 60}ms` : '0ms' }}
          className="mobile-menu-cta"
        >Start learning</a>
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

function ActionPills() {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    if (reduceMotion()) { setVisible(true); return; }
    const timer = window.setTimeout(() => setVisible(true), 400);
    return () => window.clearTimeout(timer);
  }, []);
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(EMAIL);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div className={`hero-actions ${visible ? 'hero-actions-in' : ''}`}>
      <a href="/signup" className="pill pill-primary">Start my first lesson</a>
      <a href="/signup" className="pill pill-quiet">Test my French level</a>
      <a href="/app" className="pill pill-quiet">Practice with Pip</a>
      <a href="#features" className="pill pill-quiet">See how it works</a>
      <button type="button" onClick={copy} className="pill pill-email">
        <span>Say bonjour: <span className="underline underline-offset-1">{EMAIL}</span>{copied ? ' copied' : ''}</span>
        <CopyIcon />
      </button>
    </div>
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
  const { displayed, done } = useTypewriter(TYPE_TEXT);

  useEffect(() => {
    document.documentElement.classList.toggle('hero-fallback', videoFailed);
    return () => document.documentElement.classList.remove('hero-fallback');
  }, [videoFailed]);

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
      <Navbar open={menuOpen} setOpen={setMenuOpen} />

      <section className="hero relative flex h-screen flex-col justify-center overflow-hidden px-5 pb-12 pt-24 sm:px-8 md:px-10 max-md:justify-end">
        {!videoFailed ? (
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
        ) : (
          <img
            src="/static/mascot.svg"
            alt=""
            aria-hidden="true"
            className="hero-pip"
          />
        )}
        {!videoFailed && <div className="pointer-events-none fixed inset-0 z-0 bg-wine-deep/45" aria-hidden="true" />}

        <SpeechBubble />

        <div className="relative z-10 max-w-xl">
          <p className="hero-kicker">
            Allo, meet Pip,<br />
            Allo's very own French-speaking parrot
          </p>

          <h1 className="hero-h1">Speak French with confidence.</h1>

          <p className="hero-type">
            {displayed}
            {!done && <span className="blink" />}
          </p>

          <ActionPills />
        </div>
      </section>
    </>
  );
}
