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
      <nav className={`fixed inset-x-0 top-0 z-10 flex items-center justify-between px-5 py-4 text-white sm:px-8 sm:py-5 ${scrolled ? 'nav-solid' : ''}`}>
        <a href="/" className="flex items-center gap-3" style={{ fontFamily: 'var(--font-heading)' }}>
          <span className="text-[21px] tracking-tight sm:text-[26px]">Allo</span>
          <span className="select-none text-[25px] text-white sm:text-[30px]" style={{ letterSpacing: '-0.02em' }}>❦</span>
        </a>

        <div className="hidden items-center text-[23px] md:flex">
          {LINKS.map((link, index) => (
            <span key={link.label}>
              <a href={link.href} className="transition-opacity hover:opacity-60">{link.label}</a>
              {index < LINKS.length - 1 && <span className="mx-2">,</span>}
            </span>
          ))}
        </div>

        <a href="/signup" className="hidden text-[23px] underline underline-offset-2 transition-opacity hover:opacity-60 md:block">
          Start learning
        </a>

        <button
          type="button"
          ref={toggleRef}
          aria-label="Toggle menu"
          aria-expanded={open}
          aria-controls="mobile-menu"
          onClick={() => setOpen(!open)}
          className="flex flex-col gap-[5px] md:hidden"
        >
          <span className={`h-[2px] w-6 bg-white transition-all duration-300 ${open ? 'translate-y-[7px] rotate-45' : ''}`} />
          <span className={`h-[2px] w-6 bg-white transition-all duration-300 ${open ? 'opacity-0' : ''}`} />
          <span className={`h-[2px] w-6 bg-white transition-all duration-300 ${open ? '-translate-y-[7px] -rotate-45' : ''}`} />
        </button>
      </nav>

      <div
        id="mobile-menu"
        {...(open ? {} : ({ inert: '' } as Record<string, string>))}
        style={{ visibility: open ? 'visible' : 'hidden' }}
        className={`fixed inset-0 z-[9] flex flex-col items-start justify-center gap-8 bg-black/90 px-8 backdrop-blur-md transition-opacity duration-300 md:hidden ${open ? 'pointer-events-auto opacity-100' : 'pointer-events-none opacity-0'}`}
        aria-hidden={!open}
      >
        {LINKS.map((link, index) => (
          <a
            key={link.label}
            ref={index === 0 ? firstLinkRef : undefined}
            href={link.href}
            onClick={() => setOpen(false)}
            className="text-[32px] font-medium text-white"
          >{link.label}</a>
        ))}
        <a href="/signup" onClick={() => setOpen(false)} className="text-[32px] font-medium text-white underline underline-offset-2">Start learning</a>
      </div>
    </>
  );
}

function SpeechBubble() {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    if (reduceMotion()) { setVisible(true); return; }
    const timer = window.setTimeout(() => setVisible(true), 1000);
    return () => window.clearTimeout(timer);
  }, []);
  return (
    <div
      className={`pointer-events-none absolute right-5 top-[18%] z-10 select-none rounded-2xl bg-white px-4 py-2 text-black transition-all duration-[400ms] ease md:right-[14%] md:top-[26%] sm:px-5 ${visible ? 'float opacity-100 scale-100' : 'opacity-0 scale-[.8]'}`}
      style={{ fontFamily: 'var(--font-body)' }}
    >
      <span className="text-[20px] sm:text-[26px]">Allo!</span>
      <span className="absolute -bottom-1 left-8 h-3 w-3 rotate-45 bg-white" />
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
  const pills = [
    { label: 'Start my first lesson', href: '/signup' },
    { label: 'Test my French level', href: '/signup' },
    { label: 'Practice with Pip', href: '/app' },
    { label: 'See how it works', href: '#features' }
  ];
  return (
    <div className={`flex flex-wrap gap-y-1 transition-all duration-[400ms] ease ${visible ? 'translate-y-0 opacity-100' : 'translate-y-2 opacity-0'}`}>
      {pills.map((pill) => (
        <a
          key={pill.label}
          href={pill.href}
          className="mx-[0.2em] mb-[0.4em] inline-flex items-center justify-center whitespace-nowrap rounded-full border border-black/10 bg-white px-4 py-[0.3em] text-[13px] text-black transition-colors duration-200 hover:bg-black hover:text-white sm:px-5 sm:text-[15px]"
        >
          {pill.label}
        </a>
      ))}
      <button
        type="button"
        onClick={copy}
        className="mx-[0.2em] mb-[0.4em] inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-full border border-white bg-transparent px-4 py-[0.3em] text-[13px] text-white transition-colors duration-200 hover:bg-white hover:text-black sm:gap-3 sm:px-5 sm:text-[15px]"
      >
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

      <section className="hero relative flex h-screen flex-col overflow-hidden px-5 pb-12 pt-24 sm:px-8 md:justify-center md:pb-0 md:px-10">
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
            className="fixed right-[4%] top-1/2 z-0 h-[86vh] w-auto max-w-none -translate-y-1/2"
          />
        )}
        <div className="pointer-events-none fixed inset-0 z-0 bg-wine-deep/30" aria-hidden="true" />

        <SpeechBubble />

        <div className="relative z-10 max-w-xl">
          <p className="blurred-intro pointer-events-none mb-5 select-none text-white sm:mb-6" style={{ fontSize: 'clamp(18px, 4vw, 26px)', lineHeight: 1.3, fontWeight: 400 }}>
            Allo, meet Pip,<br />
            Allo's very own French-speaking parrot
          </p>

          <p className="mb-5 text-white sm:mb-6" style={{ fontSize: 'clamp(18px, 4vw, 26px)', lineHeight: 1.35, fontWeight: 400, minHeight: 54 }}>
            {displayed}
            {!done && <span className="blink ml-[2px] inline-block h-[1.1em] w-[2px] bg-white align-middle" />}
          </p>

          <ActionPills />
        </div>
      </section>
    </>
  );
}
