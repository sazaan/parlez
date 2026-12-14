// ============================================================
// Authentication
// ============================================================
// Auth is cookie-only (HttpOnly, set by /api/auth/login on main.py).
// Storing the JWT in localStorage would defeat the HttpOnly protection
// and let any XSS payload exfiltrate it (S8). The backend reads the
// cookie via get_current_user; apiFetch uses credentials: 'same-origin'
// so the browser sends it automatically.
let currentUser = null;

// One-shot context for the next chat message, set when the learner opens a
// lesson or a speaking scenario. Without this the backend never receives
// mode/lesson_id/scenario_id and falls back to brittle keyword detection.
let chatContext = {};

function setAppUrl() {
    if (window.location.pathname.replace(/\/$/, '') !== '/app') {
        history.replaceState({}, '', '/app');
    }
}

function setAuthUrl(signup) {
    const path = signup ? '/signup' : '/login';
    if (window.location.pathname.replace(/\/$/, '') !== path) {
        history.replaceState({}, '', path);
    }
}

async function checkAuth() {
    try {
        const r = await fetch('/api/auth/me', { credentials: 'same-origin' });
        if (r.ok) {
            currentUser = await r.json();
            showApp();
            setAppUrl();
            initApp();
            if (typeof setupDelegatedHandlers === 'function' && !window.__alloHandlersInstalled) {
                setupDelegatedHandlers();
                window.__alloHandlersInstalled = true;
            }
            return true;
        } else {
            showAuthScreen();
            setAuthUrl(false);
            return false;
        }
    } catch(e) {
        showAuthScreen();
        setAuthUrl(false);
        return false;
    }
}

// Landing CTAs link to /signup (older links used /login?mode=signup).
// Without this, every "Get Started" button silently landed on the Log In form.
let authModeFromUrl = false;

function showAuthScreen() {
    document.getElementById('authScreen').style.display = 'flex';
    document.getElementById('appContainer').style.display = 'none';
    if (authModeFromUrl) return;
    authModeFromUrl = true;
    if (window.location.pathname.replace(/\/$/, '') === '/signup'
        || new URLSearchParams(window.location.search).get('mode') === 'signup') {
        setAuthMode(true);
    }
}

function showApp() {
    document.getElementById('authScreen').style.display = 'none';
    document.getElementById('appContainer').style.display = 'flex';
}

function authHeaders() {
    return { 'Content-Type': 'application/json' };
}

async function apiFetch(url, options = {}) {
    const headers = { ...authHeaders(), ...options.headers };
    const r = await fetch(url, { ...options, headers, credentials: 'same-origin' });
    if (r.status === 401) {
        logout();
        throw new Error('Session expired');
    }
    return r;
}

// Auth form handling
let isSignup = false;
const authForm = document.getElementById('authForm');
const authTitle = document.getElementById('authTitle');
const authSubtitle = document.getElementById('authSubtitle');
const authSubmit = document.getElementById('authSubmit');
const authToggleLink = document.getElementById('authToggleLink');
const authToggle = document.getElementById('authToggle');
const authError = document.getElementById('authError');
const nameGroup = document.getElementById('nameGroup');
const emailGroup = document.getElementById('emailGroup');
const authEmail = document.getElementById('authEmail');
const acceptTerms = document.getElementById('acceptTerms');
const termsGroup = document.getElementById('termsGroup');

// Task 5.3 (F7 fix): delegate the toggle click instead of rewriting
// innerHTML and re-binding to a detached node each time. One listener on
// the container survives the innerHTML reset, so we never accumulate
// listeners on orphaned anchor nodes.
function setAuthMode(signup) {
    isSignup = signup;
    authTitle.textContent = signup ? 'Create Account' : 'Welcome Back';
    authSubtitle.textContent = signup ? 'Sign up to start learning French' : 'Log in to continue learning French';
    authSubmit.textContent = signup ? 'Sign Up' : 'Log In';
    authToggle.innerHTML = signup
        ? 'Already have an account? <a href="#" id="authToggleLink">Log In</a>'
        : 'Don\'t have an account? <a href="#" id="authToggleLink">Sign Up</a>';
    nameGroup.style.display = signup ? 'block' : 'none';
    emailGroup.style.display = signup ? 'block' : 'none';
    if (termsGroup) termsGroup.style.display = signup ? 'block' : 'none';
    if (acceptTerms) acceptTerms.checked = false;
    authEmail.disabled = !signup;
    authEmail.required = signup;
    const passwordInput = document.getElementById('authPassword');
    passwordInput.minLength = signup ? 8 : 1;
    passwordInput.autocomplete = signup ? 'new-password' : 'current-password';
    authError.style.display = 'none';
}
authToggle?.addEventListener('click', (e) => {
    if (e.target.closest('#authToggleLink')) {
        e.preventDefault();
        setAuthMode(!isSignup);
    }
});

authForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    if (authSubmit.disabled) return;
    authError.style.display = 'none';
    if (!authForm.reportValidity()) return;
    
    const username = document.getElementById('authUsername').value.trim();
    const password = document.getElementById('authPassword').value;
    const name = document.getElementById('authName').value.trim();
    
    if (!username || !password) {
        authError.textContent = 'Please fill in all fields';
        authError.style.display = 'block';
        return;
    }
    
    authSubmit.disabled = true;
    try {
        const endpoint = isSignup ? '/api/auth/signup' : '/api/auth/login';
        if (isSignup && acceptTerms && !acceptTerms.checked) {
            authError.textContent = 'Please read and accept the terms and disclaimers.';
            authError.style.display = 'block';
            authSubmit.disabled = false;
            return;
        }
        const refCode = new URLSearchParams(window.location.search).get('ref');
        const body = isSignup
            ? {
                username, password, name, email: authEmail.value.trim(),
                accept_terms: Boolean(acceptTerms && acceptTerms.checked),
                ...(refCode ? { ref: refCode } : {}),
            }
            : { username, password };
        
        const r = await fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body)
        });
        
        const data = await r.json();
        
        if (!r.ok) {
            authError.textContent = Array.isArray(data.detail)
                ? data.detail.map(error => `${error.loc.at(-1)}: ${error.msg}`).join(' · ')
                : (data.detail || 'Authentication failed');
            authError.style.display = 'block';
            return;
        }
        
        // Backend sets HttpOnly cookie; we just track the user object.
        currentUser = data.user;
        showApp();
        setAppUrl();
        // Install delegated event handlers if this is the first successful auth
        // (they are normally installed only by checkAuth on an existing session).
        if (typeof setupDelegatedHandlers === 'function' && !window.__alloHandlersInstalled) {
            setupDelegatedHandlers();
            window.__alloHandlersInstalled = true;
        }
        // Initialize the authenticated app and load user settings.
        initApp();
    } catch(e) {
        authError.textContent = 'Network error. Please try again.';
        authError.style.display = 'block';
    } finally {
        authSubmit.disabled = false;
    }
});

// ============================================================
// Delegated event handlers (Tasks 2.2)
// ============================================================
// All interactive blocks built with innerHTML use data-action / data-*
// attributes; a single document-level listener dispatches to the existing
// global functions. This is what makes it safe to interpolate untrusted
// text into HTML — there is no inline onclick with `${...}` interpolation.
function setupDelegatedHandlers() {
    document.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-action]');
        if (!btn) return;
        const action = btn.dataset.action;
        switch (action) {
            case 'speak':
                if (btn.dataset.text) speakText(btn.dataset.text);
                break;
            case 'play-exam-audio': {
                const qid = btn.dataset.qid;
                const onePlay = btn.dataset.singlePlay === 'true';
                if (onePlay && examState.playedAudioIds?.has(qid)) break;
                if (onePlay) {
                    examState.playedAudioIds.add(qid);
                    btn.disabled = true;
                    btn.innerHTML = alloIcon('speaker', 'inline-ico') + ' Generated practice audio played';
                }
                if (btn.dataset.text) speakText(btn.dataset.text);
                break;
            }
            case 'quiz-answer':
                if (typeof window.checkQuizAnswer === 'function') window.checkQuizAnswer(btn);
                break;
            case 'practice-scenario':
                showChatView();
                chatContext = { mode: 'conversation', scenario_id: btn.dataset.id };
                sendMessage(`Let's practice a conversation scenario: ${btn.dataset.label} - ${btn.dataset.desc}`);
                break;
            case 'check-exercise': {
                const id = btn.dataset.id;
                const input = btn.previousElementSibling;
                if (id && typeof window.checkExercise === 'function') window.checkExercise(id, input);
                break;
            }
            case 'select-exam-answer':
                if (typeof window.selectExamAnswer === 'function') {
                    window.selectExamAnswer(btn.dataset.qid, parseInt(btn.dataset.idx || '0', 10), btn);
                }
                break;
            case 'submit-content-ingest':
                if (typeof window.submitContentIngest === 'function') window.submitContentIngest();
                break;
            case 'delete-comment':
                if (typeof window.deleteComment === 'function') window.deleteComment(btn.dataset.id);
                break;
            case 'copy-share-link':
                if (navigator.clipboard) {
                    navigator.clipboard.writeText(`${window.location.origin}/share/${btn.dataset.shareId}`).then(() => {
                        const original = btn.textContent;
                        btn.textContent = '✓ Copied!';
                        setTimeout(() => { btn.textContent = original; }, 2000);
                    });
                }
                break;
            case 'delete-share':
                if (typeof window.deleteShare === 'function') window.deleteShare(btn.dataset.id);
                break;
            case 'check-reorder':
                if (typeof window.checkReorder === 'function') window.checkReorder(btn.dataset.id);
                break;
            case 'check-matching':
                if (typeof window.checkMatching === 'function') window.checkMatching(btn.dataset.id, parseInt(btn.dataset.count || '0', 10));
                break;
            case 'add-reorder':
                if (typeof window.addReorderWord === 'function') window.addReorderWord(btn.dataset.id, btn);
                break;
            case 'open-courses':
                if (typeof window.openCourses === 'function') window.openCourses();
                break;
            case 'select-course-level':
                if (typeof window.selectCourseLevel === 'function') window.selectCourseLevel(btn.dataset.level);
                break;
            case 'retry-courses':
                if (typeof window.openCourses === 'function') window.openCourses(btn.dataset.level);
                break;
            case 'start-lesson-view':
                if (typeof window.startLessonView === 'function') window.startLessonView(btn.dataset.level, btn.dataset.id);
                break;
            case 'start-lesson-practice':
                if (typeof window.startLessonPractice === 'function') window.startLessonPractice(btn.dataset.level, btn.dataset.id);
                break;
            case 'review-card':
                if (typeof window.reviewCurrentCard === 'function') window.reviewCurrentCard(parseInt(btn.dataset.quality || '0', 10));
                break;
            case 'toggle-flipped':
                btn.classList.toggle('flipped');
                break;
            case 'start-exam-section':
                if (typeof window.startExamSection === 'function') window.startExamSection(btn.dataset.type, btn.dataset.section, btn.dataset.set);
                break;
            case 'start-exam-task':
                if (typeof window.startExamTask === 'function') window.startExamTask(btn.dataset.type, btn.dataset.section, btn.dataset.task);
                break;
            case 'start-exam-writing-section':
                if (typeof window.startExamWritingSection === 'function') window.startExamWritingSection(btn.dataset.type, btn);
                break;
            case 'finish-writing-section':
                if (typeof window.finishExamWritingSection === 'function') window.finishExamWritingSection();
                break;
            case 'submit-writing-section-feedback':
                if (typeof window.submitExamWritingSectionFeedback === 'function') window.submitExamWritingSectionFeedback(parseInt(btn.dataset.idx || '0', 10));
                break;
            case 'start-task-timer':
                if (typeof window.startExamTaskTimer === 'function') window.startExamTaskTimer(btn);
                break;
            case 'submit-writing-task':
                if (typeof window.submitExamWritingTask === 'function') window.submitExamWritingTask();
                break;
            case 'toggle-exam-pause':
                if (typeof window.toggleExamPause === 'function') window.toggleExamPause();
                break;
            case 'go-exam-question': {
                const idx = parseInt(btn.dataset.idx || '0', 10);
                if (typeof window.goToExamQuestion === 'function') window.goToExamQuestion(idx);
                break;
            }
            case 'submit-exam':
                if (typeof window.submitExam === 'function') window.submitExam();
                break;
            case 'resume-exam':
                if (typeof window.resumeExam === 'function') window.resumeExam();
                break;
            case 'start-vocab-quiz':
                if (typeof window.startVocabQuiz === 'function') window.startVocabQuiz();
                break;
            case 'start-conj-quiz':
                if (typeof window.startConjQuiz === 'function') window.startConjQuiz();
                break;
            case 'start-flashcard-review':
                if (typeof window.startFlashcardReview === 'function') window.startFlashcardReview();
                break;
            case 'show-word-of-day':
                if (typeof window.showWordOfDay === 'function') window.showWordOfDay();
                break;
            case 'show-adaptive-analysis':
                if (typeof window.showAdaptiveAnalysis === 'function') window.showAdaptiveAnalysis();
                break;
            case 'copy-referral':
                if (navigator.clipboard && btn.dataset.link) {
                    navigator.clipboard.writeText(`${window.location.origin}${btn.dataset.link}`)
                        .then(() => showToast('Invite link copied.'));
                }
                break;
            case 'enable-reminder':
                if (!('Notification' in window)) {
                    showToast('This browser does not support notifications.');
                } else {
                    Notification.requestPermission().then(permission => {
                        if (permission === 'granted') {
                            localStorage.setItem('alloReminder', '1');
                            showToast('Daily streak reminder enabled.');
                        } else {
                            showToast('Notifications were not allowed.');
                        }
                    });
                }
                break;
            case 'resume-last-tool':
                if (typeof window.resumeLastTool === 'function') window.resumeLastTool();
                break;
            case 'prompt-content-ingest':
                if (typeof window.promptContentIngest === 'function') window.promptContentIngest();
                break;
            case 'show-test-stats':
                if (typeof window.showTestStats === 'function') window.showTestStats();
                break;
            case 'show-exam-formats':
                if (typeof window.showExamFormats === 'function') window.showExamFormats();
                break;
            case 'start-speaking-practice':
                if (typeof window.startSpeakingPractice === 'function') window.startSpeakingPractice();
                break;
            case 'show-rewards':
                if (typeof window.showRewards === 'function') window.showRewards();
                break;
            case 'speaking-prompt': {
                const field = document.getElementById('speakingText');
                if (field) { field.value = btn.dataset.text || ''; field.focus(); }
                break;
            }
            case 'speaking-listen':
                if (typeof window.startSpeakingListen === 'function') window.startSpeakingListen(btn);
                break;
            case 'speaking-send':
                if (typeof window.sendSpeakingAnswer === 'function') window.sendSpeakingAnswer();
                break;
            case 'start-mock-test':
                if (typeof window.startMockTest === 'function') window.startMockTest(btn.dataset.type);
                break;
            case 'send-quick-message':
                if (typeof window.sendQuickMessage === 'function') window.sendQuickMessage(btn.dataset.text);
                break;
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Enter') return;
        const input = e.target.closest('[data-submit-on-enter]');
        if (!input) return;
        e.preventDefault();
        const id = input.dataset.exerciseId;
        if (id && typeof window.checkExercise === 'function') window.checkExercise(id, input);
    });

    document.addEventListener('input', (e) => {
        const countId = e.target.id === 'examTaskResponse'
            ? 'examTaskWordCount'
            : e.target.dataset.wordCountTarget;
        if (!countId) return;
        const count = document.getElementById(countId);
        if (!count) return;
        const text = e.target.value.trim();
        const words = text ? text.split(/\s+/).length : 0;
        const wordHint = e.target.dataset.wordCountHint;
        count.textContent = `${words} word${words === 1 ? '' : 's'}${wordHint ? ` · ${wordHint}` : ''}`;
    });
}

async function logout() {
    try {
        await fetch('/api/auth/logout', { method: 'POST' });
    } catch(e) { showToast('Could not load user (network error).', { retry: loadUser }); }
    currentUser = null;
    showAuthScreen();
    setAuthUrl(false);
}

// ============================================================
// Main App
// ============================================================
const messagesContainer = document.getElementById('messages');
const messageInput = document.getElementById('messageInput');
const sendButton = document.getElementById('sendButton');
const chatTitle = document.getElementById('chatTitle');
const sidebar = document.getElementById('sidebar');
const sidebarBackdrop = document.getElementById('sidebarBackdrop');
const toggleSidebar = document.getElementById('toggleSidebar');
const collapseSidebar = document.getElementById('collapseSidebar');
const reopenSidebar = document.getElementById('reopenSidebar');
const appContainer = document.getElementById('appContainer');
const newChatBtn = document.getElementById('newChat');
const chatList = document.getElementById('chatList');
const coursesNav = document.getElementById('coursesNav');
const scenarioList = document.getElementById('scenarioList');
const settingsModal = document.getElementById('settingsModal');
const closeSettings = document.getElementById('closeSettings');
const clearHistoryBtn = document.getElementById('clearHistory');
const levelSelector = document.getElementById('levelSelector');
const btnBackToChat = document.getElementById('btnBackToChat');
const voiceButton = document.getElementById('voiceButton');

let currentConvId = null;
let currentLevel = 'A1';
let isGenerating = false;
let recognition = null;
let speakingRecognition = null;
let isRecording = false;

let LEVEL_NAMES = { 'A1': 'Débutant' };
let AVAILABLE_COURSE_LEVELS = [{ level: 'A1', title: 'Débutant' }];
let selectedCourseLevel = 'A1';
let activeMainSection = 'chat';
let toolViewBackTarget = 'chat';
let courseLoadRequestId = 0;
let lastToolSnapshot = null;

// ============================================================
// TTS
// ============================================================
let currentUtterance = null; // Keep a reference while native speech is active.
let currentSpeakingText = '';
let currentSpeakingLang = '';
let speechRequestId = 0;

async function loadVoices() {
    if (!window.speechSynthesis) return [];
    const synth = window.speechSynthesis;
    const voices = synth.getVoices();
    if (voices.length) return voices;
    return new Promise((resolve) => {
        let timer;
        const finish = () => {
            clearTimeout(timer);
            synth.removeEventListener('voiceschanged', handler);
            resolve(synth.getVoices());
        };
        const handler = () => { if (synth.getVoices().length) finish(); };
        synth.addEventListener('voiceschanged', handler);
        timer = setTimeout(finish, 1000);
    });
}

function pickVoice(voices, lang) {
    const language = lang.toLowerCase().split('-')[0];
    const matches = voices.filter(v => v.lang && v.lang.toLowerCase().split('-')[0] === language);
    return matches.find(v => /google|microsoft|apple/i.test(v.name)) || matches[0] || null;
}

function stopSpeaking() {
    // Invalidate pending voice loading as well as active playback.
    speechRequestId += 1;
    currentUtterance = null;
    currentSpeakingText = '';
    currentSpeakingLang = '';
    if (window.speechSynthesis) window.speechSynthesis.cancel();
}

function finishSpeaking(requestId) {
    if (requestId !== speechRequestId) return;
    currentUtterance = null;
    currentSpeakingText = '';
    currentSpeakingLang = '';
}

async function speakWithBrowserTTS(text, lang, requestId) {
    if (!window.speechSynthesis) {
        finishSpeaking(requestId);
        showToast('Audio unavailable. Check your connection and try again.', { kind: 'error' });
        return;
    }
    const voices = await loadVoices();
    if (requestId !== speechRequestId) return;
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = lang === 'fr' ? 'fr-FR' : lang;
    const voice = pickVoice(voices, lang);
    // Let the browser select by language if no matching voice is installed;
    // never force an English voice to read French (or vice versa).
    if (voice) utterance.voice = voice;
    utterance.rate = 0.92;
    utterance.onend = () => finishSpeaking(requestId);
    utterance.onerror = (event) => {
        if (requestId !== speechRequestId) return;
        finishSpeaking(requestId);
        if (!['canceled', 'interrupted'].includes(event.error)) {
            showToast('Browser speech failed. Check audio permissions and install a voice for this language.', { kind: 'error' });
        }
    };
    currentUtterance = utterance;
    try {
        window.speechSynthesis.speak(utterance);
    } catch (error) {
        finishSpeaking(requestId);
        showToast('Browser speech could not start. Allow sound for this site and try again.', { kind: 'error' });
    }
}

async function speakText(text, lang = 'fr') {
    text = String(text || '').trim();
    if (!text) return;
    const isSame = currentSpeakingText === text && currentSpeakingLang === lang;
    stopSpeaking();
    if (isSame) return; // Toggle pending, server, and browser speech alike.

    const requestId = speechRequestId;
    currentSpeakingText = text;
    currentSpeakingLang = lang;
    // Phase 4 (ALL-10): the uncontracted Google Translate server TTS was
    // removed; voice output is the browser's speech synthesis (Web Speech
    // API) only. No audio or text leaves the app to a speech provider.
    await speakWithBrowserTTS(text, lang, requestId);
}

// ============================================================
// Voice Input
// ============================================================
let isVoiceStarting = false;

function setVoiceRecording(active) {
    isRecording = active;
    voiceButton.classList.toggle('recording', active);
    voiceButton.setAttribute('aria-pressed', String(active));
    document.getElementById('voiceStatus').style.display = active ? 'inline' : 'none';
}

function voiceErrorMessage(error) {
    const messages = {
        'not-allowed': 'Microphone access was blocked. Use HTTPS and allow microphone access in your browser’s site settings.',
        'service-not-allowed': 'Speech recognition is blocked by your browser. Try Chrome or Edge and check site permissions.',
        'audio-capture': 'No microphone is available. Connect a microphone and check your device settings.',
        'network': 'Speech recognition could not connect. Check your connection; your browser may require an online speech service.',
        'no-speech': 'No speech detected. Click the microphone and try speaking again.',
        'language-not-supported': 'French speech recognition is unavailable in this browser.'
    };
    return messages[error] || 'Voice input failed. Check microphone permissions and try again.';
}

function initVoice() {
    if (recognition) return;
    voiceButton.setAttribute('aria-pressed', 'false');
    if (!window.isSecureContext) {
        voiceButton.title = 'Microphone input requires HTTPS (or localhost on your own computer)';
        return;
    }
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) {
        voiceButton.title = 'Speech recognition is not supported in this browser';
        return;
    }
    try {
        recognition = new SR();
        recognition.continuous = false;
        recognition.interimResults = true;
        recognition.lang = 'fr-FR';
        recognition.onstart = () => { isVoiceStarting = false; setVoiceRecording(true); };
        recognition.onresult = (event) => {
            messageInput.value = Array.from(event.results).map(r => r[0].transcript).join('');
            autoResize();
            updateSendButton();
        };
        recognition.onend = () => { isVoiceStarting = false; setVoiceRecording(false); };
        recognition.onerror = (event) => {
            isVoiceStarting = false;
            setVoiceRecording(false);
            if (event.error !== 'aborted') showToast(voiceErrorMessage(event.error), { kind: 'error', timeout: 7000 });
        };
    } catch (error) {
        recognition = null;
        voiceButton.title = 'Speech recognition could not be initialized';
        console.warn('Voice initialization failed:', error);
    }
}

function toggleVoice() {
    if (!window.isSecureContext) {
        showToast('Microphone input requires HTTPS. Open the secure site URL; HTTP on a server IP does not allow microphone access.', { kind: 'error', timeout: 7000 });
        return;
    }
    if (!recognition) {
        showToast('Voice input is not supported here. Try Chrome or Edge, or type your message.', { kind: 'error' });
        return;
    }
    try {
        if (isRecording || isVoiceStarting) {
            recognition.abort();
            isVoiceStarting = false;
            setVoiceRecording(false);
        } else {
            stopSpeaking(); // Avoid transcribing the app's own audio.
            isVoiceStarting = true;
            recognition.start();
        }
    } catch (error) {
        isVoiceStarting = false;
        setVoiceRecording(false);
        showToast(voiceErrorMessage(error.name === 'NotAllowedError' ? 'not-allowed' : error.name), { kind: 'error' });
    }
}

// ============================================================
// Exercise Rendering - All 14 Types
// ============================================================
function renderExercise(d, rawJson) {
    // XSS-safe (Tasks 2.1 + 2.2): every interpolated field is escaped; all
    // handlers are wired via data-action/data-* attributes consumed by the
    // delegated listener installed in setupDelegatedHandlers().
    const id = 'ex-' + Math.random().toString(36).substr(2, 8);
    const type = d.type || 'fill_blank';

    // Store exercise data for grading
    window._exercises = window._exercises || {};
    window._exercises[id] = d;

    let h = `<div class="exercise-container" id="${escapeHtml(id)}" data-type="${escapeHtml(type)}">`;

    // Type badge (literal string lookup table — no escaping needed)
    const typeLabels = {
        'multiple_choice': 'Multiple Choice', 'fill_blank': 'Fill in the Blank',
        'translate_to_fr': 'Translate to French', 'translate_to_en': 'Translate to English',
        'true_false': '✓ True or False', 'reorder': 'Reorder Words',
        'matching': 'Matching', 'word_bank': 'Word Bank',
        'dictation': 'Dictation', 'conjugation': 'Conjugation',
        'article_choice': 'Article Choice', 'pronoun_replace': 'Pronoun Replace',
        'transformation': '⚡ Transformation', 'short_answer': 'Short Answer',
    };
    h += `<div class="exercise-type-badge">${typeLabels[type] || 'Exercise'}</div>`;
    h += `<div class="exercise-prompt">${escapeHtml(d.prompt)}</div>`;
    if (d.promptFr) h += `<div class="exercise-prompt-fr">${escapeHtml(d.promptFr)}</div>`;
    if (d.hint) h += `<div class="exercise-hint">${alloIcon('bulb')} Hint: ${escapeHtml(d.hint)}</div>`;

    switch(type) {
        case 'multiple_choice':
        case 'article_choice':
        case 'pronoun_replace':
            h += '<div class="quiz-options">';
            (d.options || []).forEach((o, j) => {
                h += `<button class="quiz-option" data-correct="${escapeHtml(d.answer)}" data-selected="${j}" data-action="quiz-answer">${String.fromCharCode(65+j)}. ${escapeHtml(o)}</button>`;
            });
            h += '</div><div class="quiz-feedback" style="display:none"></div>';
            break;

        case 'true_false':
            h += '<div class="quiz-options">';
            (d.options || ['True', 'False']).forEach((o, j) => {
                h += `<button class="quiz-option" data-correct="${escapeHtml(d.answer)}" data-selected="${j}" data-action="quiz-answer">${escapeHtml(o)}</button>`;
            });
            h += '</div><div class="quiz-feedback" style="display:none"></div>';
            break;

        case 'fill_blank':
        case 'translate_to_fr':
        case 'translate_to_en':
        case 'short_answer':
        case 'transformation':
            h += `<div class="exercise-input-row">`;
            h += `<input class="exercise-input" data-submit-on-enter data-exercise-id="${escapeHtml(id)}" placeholder="${type.includes('translate') ? 'Type translation...' : 'Type your answer...'}">`;
            h += `<button class="exercise-submit" data-action="check-exercise" data-id="${escapeHtml(id)}">Check</button>`;
            h += `</div><div class="exercise-feedback" style="display:none"></div>`;
            break;

        case 'conjugation':
            h += `<div class="exercise-input-row">`;
            h += `<input class="exercise-input" data-submit-on-enter data-exercise-id="${escapeHtml(id)}" placeholder="Type the conjugated form...">`;
            h += `<button class="exercise-submit" data-action="check-exercise" data-id="${escapeHtml(id)}">Check</button>`;
            h += `</div><div class="exercise-feedback" style="display:none"></div>`;
            break;

        case 'dictation':
            if (d.audioText) {
                h += `<button class="btn-speak" data-action="speak" data-text="${escapeHtml(d.audioText)}" style="margin:0.5rem 0">${alloIcon('speaker')} Listen</button>`;
            }
            h += `<div class="exercise-input-row">`;
            h += `<input class="exercise-input" data-submit-on-enter data-exercise-id="${escapeHtml(id)}" placeholder="Type what you hear...">`;
            h += `<button class="exercise-submit" data-action="check-exercise" data-id="${escapeHtml(id)}">Check</button>`;
            h += `</div><div class="exercise-feedback" style="display:none"></div>`;
            break;

        case 'reorder':
            if (d.words && d.words.length) {
                const shuffled = [...d.words].sort(() => Math.random() - 0.5);
                h += `<div class="reorder-selected" id="${escapeHtml(id)}-selected" style="min-height:40px;padding:0.5rem;border:1px dashed var(--border);border-radius:8px;margin-bottom:0.5rem;display:flex;flex-wrap:wrap;gap:0.375rem"></div>`;
                h += `<div class="reorder-bank" id="${escapeHtml(id)}-bank">`;
                shuffled.forEach(w => {
                    h += `<span class="word-chip reorder-chip" data-action="add-reorder" data-id="${escapeHtml(id)}">${escapeHtml(w)}</span>`;
                });
                h += '</div>';
                h += `<button class="exercise-submit" data-action="check-reorder" data-id="${escapeHtml(id)}" style="margin-top:0.5rem">Check</button>`;
                h += `<div class="exercise-feedback" style="display:none"></div>`;
            }
            break;

        case 'word_bank':
            if (d.wordBank && d.wordBank.length) {
                const shuffled = [...d.wordBank].sort(() => Math.random() - 0.5);
                h += `<div class="reorder-selected" id="${escapeHtml(id)}-selected" style="min-height:40px;padding:0.5rem;border:1px dashed var(--border);border-radius:8px;margin-bottom:0.5rem;display:flex;flex-wrap:wrap;gap:0.375rem"></div>`;
                h += `<div class="reorder-bank" id="${escapeHtml(id)}-bank">`;
                shuffled.forEach(w => {
                    h += `<span class="word-chip reorder-chip" data-action="add-reorder" data-id="${escapeHtml(id)}">${escapeHtml(w)}</span>`;
                });
                h += '</div>';
                h += `<button class="exercise-submit" data-action="check-reorder" data-id="${escapeHtml(id)}" style="margin-top:0.5rem">Check</button>`;
                h += `<div class="exercise-feedback" style="display:none"></div>`;
            }
            break;

        case 'matching':
            if (d.pairs && d.pairs.length) {
                h += '<div class="matching-container">';
                const shuffledRight = [...d.pairs].sort(() => Math.random() - 0.5);
                d.pairs.forEach((p, i) => {
                    h += `<div class="matching-row">`;
                    h += `<span class="matching-left">${escapeHtml(p.left)}</span>`;
                    h += `<span class="matching-arrow">→</span>`;
                    h += `<select class="matching-select" data-correct="${escapeHtml(p.right)}" id="${escapeHtml(id)}-match-${i}">`;
                    h += `<option value="">Select...</option>`;
                    shuffledRight.forEach(rp => {
                        h += `<option value="${escapeHtml(rp.right)}">${escapeHtml(rp.right)}</option>`;
                    });
                    h += '</select></div>';
                });
                h += '</div>';
                h += `<button class="exercise-submit" data-action="check-matching" data-id="${escapeHtml(id)}" data-count="${d.pairs.length}" style="margin-top:0.5rem">Check</button>`;
                h += `<div class="exercise-feedback" style="display:none"></div>`;
            }
            break;

        default:
            h += `<div class="exercise-input-row">`;
            h += `<input class="exercise-input" data-submit-on-enter data-exercise-id="${escapeHtml(id)}" placeholder="Type your answer...">`;
            h += `<button class="exercise-submit" data-action="check-exercise" data-id="${escapeHtml(id)}">Check</button>`;
            h += `</div><div class="exercise-feedback" style="display:none"></div>`;
    }

    h += '</div>';
    return h;
}

// ============================================================
// Markdown & Interactive Block Rendering
// ============================================================
function parseMarkdown(text) {
    // XSS-safe markdown (Tasks 2.1 + 2.2):
    //   1. Extract fenced blocks (JSON content) and render them with
    //      escapeHtml on every field; replace the original match with a
    //      placeholder so the rendered HTML survives the next step.
    //   2. Escape the remaining raw text (between fenced blocks).
    //   3. Run the standard markdown transformations on the already-escaped
    //      text. Markdown chars (*, #, `, |) are unaffected by escapeHtml;
    //      HTML-special chars (<, >, &, ", ') are already entities.
    //   4. Substitute the placeholders back with their (unescaped) HTML.
    //   5. Wrap bare text in <p>...</p>, leaving HTML blocks alone.
    const fenceOutputs = [];
    const FENCE_TOKEN_RE = /\u0000ALLOFENCE(\d+)\u0000/g;

    let html = text.replace(/```(vocabulary|conjugation|dialogue|quiz|exercise|practiceset|cultural)\s*([\s\S]*?)```/g, (match, type, body) => {
        let blockHtml = '';
        try {
            const d = JSON.parse(body.trim());
            switch (type) {
                case 'vocabulary':    blockHtml = renderVocabBlock(d); break;
                case 'conjugation':   blockHtml = renderConjugationBlock(d); break;
                case 'dialogue':      blockHtml = renderDialogueBlock(d); break;
                case 'quiz':          blockHtml = renderQuizBlock(d); break;
                case 'exercise':      blockHtml = renderExercise(d, body); break;
                case 'practiceset':   blockHtml = renderPracticeSetBlock(d); break;
                case 'cultural':      blockHtml = renderCulturalBlock(body); break;
            }
        } catch (e) {
            // On JSON parse failure, render the raw match escaped so any
            // embedded HTML is rendered as text rather than executed.
            blockHtml = escapeHtml(match);
        }
        const idx = fenceOutputs.length;
        fenceOutputs.push(blockHtml);
        return '\u0000ALLOFENCE' + idx + '\u0000';
    });

    // Escape the remaining raw text (between fenced blocks).
    html = escapeHtml(html);

    // Standard markdown — operates on already-escaped text. $N captures are
    // already escaped; that is correct for inline-text output and benign
    // inside <code>/<pre>.
    html = html.replace(/```(\w*)\n([\s\S]*?)```/g, '<pre><code>$2</code></pre>');
    html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
    html = html.replace(/^### (.+)$/gm, '<h3>$1</h3>');
    html = html.replace(/^## (.+)$/gm, '<h2>$1</h2>');
    html = html.replace(/^# (.+)$/gm, '<h1>$1</h1>');
    html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    html = html.replace(/\*(.+?)\*/g, '<em>$1</em>');
    html = html.replace(/^\* (.+)$/gm, '<li>$1</li>');
    html = html.replace(/^- (.+)$/gm, '<li>$1</li>');
    html = html.replace(/(<li>[\s\S]*?<\/li>)/gs, '<ul>$1</ul>');
    html = html.replace(/<\/ul>\s*<ul>/g, '');
    html = html.replace(/^---$/gm, '<hr>');

    // Markdown tables — cells are already escaped, do NOT double-escape.
    html = html.replace(/^(\|.+\|)\n(\|[-| :]+\|)\n((?:\|.+\|\n?)*)/gm, (_, header, separator, body) => {
        const headers = header.split('|').filter(c => c.trim());
        const rows = body.trim().split('\n').map(r => r.split('|').filter(c => c.trim()));
        let table = '<div style="overflow-x:auto;margin:0.75rem 0"><table class="md-table"><thead><tr>';
        headers.forEach(h => { table += `<th>${h.trim()}</th>`; });
        table += '</tr></thead><tbody>';
        rows.forEach(row => {
            table += '<tr>';
            row.forEach(cell => { table += `<td>${cell.trim()}</td>`; });
            table += '</tr>';
        });
        table += '</tbody></table></div>';
        return table;
    });

    // Substitute fence placeholders back BEFORE paragraph wrapping so the
    // startsWith('<div') / '<h' etc. checks below can recognize block-level
    // HTML produced by fenced blocks.
    html = html.replace(FENCE_TOKEN_RE, (_, idx) => fenceOutputs[parseInt(idx, 10)] || '');

    // Paragraph wrapping.
    const ps = html.split(/\n\n+/);
    html = ps.map(p => {
        p = p.trim();
        if (!p) return '';
        if (p.startsWith('<h') || p.startsWith('<ul') || p.startsWith('<pre') || p.startsWith('<hr') || p.startsWith('<div')) return p;
        return '<p>' + p.replace(/\n/g, '<br>') + '</p>';
    }).filter(p => p).join('\n');

    return html;
}

// ============================================================
// Fenced-block renderers (each field is escapeHtml'd; speak buttons
// use data-action/data-text instead of inline onclick handlers)
// ============================================================
function renderVocabBlock(d) {
    if (!d.words) return '';
    let h = '<div class="vocab-container">';
    let lastCat = '';
    d.words.forEach(w => {
        if (w.category && w.category !== lastCat) {
            lastCat = w.category;
            h += `<div class="vocab-category">${escapeHtml(w.category)}</div>`;
        }
        h += `<div class="vocab-word">`;
        h += `<span class="vocab-fr">${escapeHtml(w.fr)}</span>`;
        if (w.ipa) h += `<span class="vocab-ipa">${escapeHtml(w.ipa)}</span>`;
        h += `<span class="vocab-en">${escapeHtml(w.en)}</span>`;
        h += `</div>`;
        if (w.example) h += `<div class="vocab-example">${escapeHtml(w.example)}${w.exampleEn ? ' — ' + escapeHtml(w.exampleEn) : ''}</div>`;
    });
    return h + '</div>';
}

function renderConjugationBlock(d) {
    let h = '<div class="conj-container">';
    h += `<div class="conj-verb">${escapeHtml(d.verb)} — ${escapeHtml(d.tense)} (${escapeHtml(d.translation)})</div>`;
    h += '<table class="conj-table"><thead><tr><th>Pronoun</th><th>Form</th></tr></thead><tbody>';
    (d.forms || []).forEach(f => {
        h += `<tr><td>${escapeHtml(f.pronoun)}</td><td><strong>${escapeHtml(f.form)}</strong></td></tr>`;
    });
    h += '</tbody></table>';
    if (d.rule) h += `<div class="conj-rule">${escapeHtml(d.rule)}</div>`;
    return h + '</div>';
}

function renderDialogueBlock(d) {
    let h = '<div class="dialogue-container">';
    (d.lines || []).forEach(l => {
        h += `<div class="dialogue-line">`;
        h += `<span class="dialogue-speaker">${escapeHtml(l.name || l.speaker || '')}:</span>`;
        h += `<div><div class="dialogue-fr">${escapeHtml(l.fr)}</div>`;
        h += `<div class="dialogue-en">${escapeHtml(l.en)}</div></div>`;
        // data-speak holds the raw text; delegated listener picks it up.
        h += `<button class="btn-speak" data-action="speak" data-text="${escapeHtml(l.fr)}">${alloIcon('speaker')}</button>`;
        h += `</div>`;
    });
    return h + '</div>';
}

function renderQuizBlock(d) {
    let h = '<div class="quiz-container">';
    if (d.title) h += `<div class="quiz-title">${escapeHtml(d.title)}</div>`;
    (d.questions || []).forEach((q, i) => {
        h += `<div class="quiz-question"><p>${i + 1}. ${escapeHtml(q.question)}</p>`;
        h += '<div class="quiz-options">';
        (q.options || []).forEach((o, j) => {
            h += `<button class="quiz-option" data-correct="${escapeHtml(q.correct)}" data-selected="${j}" data-action="quiz-answer">${String.fromCharCode(65 + j)}. ${escapeHtml(o)}</button>`;
        });
        h += '</div><div class="quiz-feedback" style="display:none"></div></div>';
    });
    return h + '</div>';
}

function renderPracticeSetBlock(d) {
    let h = '<div class="practiceset-container">';
    if (d.title) h += `<div class="quiz-title">${escapeHtml(d.title)}</div>`;
    (d.exercises || []).forEach((ex, i) => {
        h += `<div class="practiceset-item">`;
        h += `<div class="practiceset-number">${i + 1}</div>`;
        h += renderExercise(ex, JSON.stringify(ex));
        h += '</div>';
    });
    return h + '</div>';
}

function renderCulturalBlock(body) {
    return `<div class="cultural-note"><div class="cultural-note-title">${alloIcon('globe')} Cultural Note</div>${escapeHtml(body.trim())}</div>`;
}


// ============================================================
// Interactive Block Handlers
// ============================================================
window.checkQuizAnswer = function(btn) {
    const q = btn.closest('.quiz-question') || btn.closest('.exercise-container');
    if (!q) return;
    const correct = parseInt(btn.dataset.correct);
    const selected = parseInt(btn.dataset.selected);
    const fb = q.querySelector('.quiz-feedback');
    if (!fb) return;
    q.querySelectorAll('.quiz-option').forEach(o => o.disabled = true);
    btn.classList.add('selected');
    if (selected === correct) {
        btn.classList.add('correct');
        setFeedback(fb, true, '✓ Correct! Très bien!');
    } else {
        btn.classList.add('incorrect');
        const options = q.querySelectorAll('.quiz-option');
        if (options[correct]) options[correct].classList.add('correct');
        setFeedback(fb, false, '✗ Incorrect. The correct answer is marked above.');
    }
    fb.style.display = 'block';
};

window.checkExercise = function(id, input, onResult) {
    const exercise = window._exercises?.[id];
    if (!exercise) return;
    const answer = input.value.trim();
    if (!answer) return;

    return apiFetch('/api/check-exercise', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ exercise_id: id, answer, exercise_data: exercise })
    })
    .then(r => r.json())
    .then(d => {
        const container = document.getElementById(id);
        const fb = container.querySelector('.exercise-feedback');
        fb.style.display = 'block';
        if (d.correct) {
            setFeedback(fb, true, '✓ Correct! +10 XP');
        } else {
            setFeedback(fb, false, d.explanation || '✗ Incorrect. Try again!');
        }
        updateXP(d.total_xp);
        if (typeof onResult === 'function') onResult(d);
    });
};

// Reorder / Word Bank handlers
window.addReorderWord = function(id, chip) {
    const selected = document.getElementById(id + '-selected');
    if (!selected || chip.classList.contains('used')) return;
    chip.classList.add('used');
    const clone = chip.cloneNode(true);
    clone.onclick = function() { removeReorderWord(id, this, chip); };
    selected.appendChild(clone);
};

function removeReorderWord(id, clone, original) {
    clone.remove();
    if (original) original.classList.remove('used');
}

window.checkReorder = function(id) {
    const exercise = window._exercises?.[id];
    if (!exercise) return;
    const selected = document.getElementById(id + '-selected');
    if (!selected) return;
    const words = Array.from(selected.querySelectorAll('.word-chip')).map(c => c.textContent.trim());
    const userAnswer = words.join(' ');
    
    apiFetch('/api/check-exercise', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ exercise_id: id, answer: userAnswer, exercise_data: exercise })
    })
    .then(r => r.json())
    .then(d => {
        const container = document.getElementById(id);
        const fb = container.querySelector('.exercise-feedback');
        fb.style.display = 'block';
        if (d.correct) {
            setFeedback(fb, true, '✓ Correct! +10 XP');
        } else {
            setFeedback(fb, false, d.explanation || `✗ The correct order is: ${exercise.answer || exercise.words?.join(' ')}`);
        }
        updateXP(d.total_xp);
    });
};

// Matching handler
window.checkMatching = function(id, pairCount) {
    const exercise = window._exercises?.[id];
    if (!exercise) return;
    let allCorrect = true;
    for (let i = 0; i < pairCount; i++) {
        const sel = document.getElementById(`${id}-match-${i}`);
        if (!sel || sel.value !== sel.dataset.correct) {
            allCorrect = false;
            break;
        }
    }
    const container = document.getElementById(id);
    const fb = container.querySelector('.exercise-feedback');
    fb.style.display = 'block';
    if (allCorrect) {
        setFeedback(fb, true, '✓ All correct! Très bien! +10 XP');
        // Disable selects
        for (let i = 0; i < pairCount; i++) {
            document.getElementById(`${id}-match-${i}`).disabled = true;
        }
        apiFetch('/api/check-exercise', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ exercise_id: id, answer: 'correct', exercise_data: exercise })
        }).then(r => r.json()).then(d => { if (d.total_xp) updateXP(d.total_xp); });
    } else {
        setFeedback(fb, false, '✗ Some matches are incorrect. Try again!');
    }
};

// ============================================================
// Message Handling
// ============================================================
function addMessage(content, role) {
    const welcome = document.querySelector('.welcome-message');
    if (welcome) welcome.remove();

    const message = document.createElement('div');
    message.className = `message ${role}`;

    if (role === 'assistant') {
        const av = document.createElement('div');
        av.className = 'message-avatar';
        av.textContent = 'A';
        message.appendChild(av);
    }

    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content';

    const bubble = document.createElement('div');
    bubble.className = 'message-bubble';
    bubble.innerHTML = role === 'assistant' ? parseMarkdown(content) : escapeHtml(content);
    contentDiv.appendChild(bubble);

    if (role === 'assistant') {
        const actions = document.createElement('div');
        actions.className = 'message-actions';
        const speakBtn = document.createElement('button');
        speakBtn.className = 'btn-speak';
        speakBtn.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4V5Z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/></svg>';
        speakBtn.title = 'Listen';
        speakBtn.setAttribute('aria-label', 'Listen to this response');
        speakBtn.addEventListener('click', () => {
            const t = content.replace(/```[\s\S]*?```/g, '').replace(/[*_#`]/g, '').trim();
            speakText(t);
        });
        actions.appendChild(speakBtn);
        contentDiv.appendChild(actions);
    }

    message.appendChild(contentDiv);
    if (role === 'user') {
        const av = document.createElement('div');
        av.className = 'message-avatar';
        av.textContent = 'U';
        message.appendChild(av);
    }

    messagesContainer.appendChild(message);
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

function addTypingIndicator(msg = 'Thinking...') {
    const welcome = document.querySelector('.welcome-message');
    if (welcome) welcome.remove();
    const indicator = document.createElement('div');
    indicator.className = 'typing-indicator';
    indicator.id = 'typingIndicator';
    indicator.innerHTML = `<div class="message-avatar" style="background:var(--primary);color:white">A</div><div class="typing-dots"><div class="progress-status"><span class="progress-text">${msg}</span><div class="progress-bar"><div class="progress-fill progress-indeterminate"></div></div></div></div>`;
    messagesContainer.appendChild(indicator);
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

function removeTypingIndicator() {
    const ind = document.getElementById('typingIndicator');
    if (ind) ind.remove();
}

// Placeholder bubble shown while an SSE response is arriving. It is replaced
// by the normal message renderer once the final event arrives.
function addStreamingMessage() {
    const welcome = document.querySelector('.welcome-message');
    if (welcome) welcome.remove();
    const message = document.createElement('div');
    message.className = 'message assistant';
    const av = document.createElement('div');
    av.className = 'message-avatar';
    av.textContent = 'A';
    const contentDiv = document.createElement('div');
    contentDiv.className = 'message-content';
    const bubble = document.createElement('div');
    bubble.className = 'message-bubble streaming-bubble';
    contentDiv.appendChild(bubble);
    message.appendChild(av);
    message.appendChild(contentDiv);
    messagesContainer.appendChild(message);
    return { message, bubble };
}

async function sendChatStreaming(payload, signal, onDelta) {
    const r = await apiFetch('/api/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        signal
    });
    if (!r.ok || !r.body) throw new Error('stream unavailable');
    const reader = r.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let final = null;
    let serverError = null;
    while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buffer.indexOf('\n\n')) >= 0) {
            const block = buffer.slice(0, idx);
            buffer = buffer.slice(idx + 2);
            const line = block.split('\n').find(l => l.startsWith('data:'));
            if (!line) continue;
            let event;
            try { event = JSON.parse(line.slice(5).trim()); } catch (e) { continue; }
            if (event.delta) onDelta(event.delta);
            if (event.done) final = event;
            if (event.error) serverError = event.error;
        }
    }
    if (serverError) throw new Error(serverError);
    if (!final) throw new Error('incomplete stream');
    return final;
}

function updateSendButton() {
    sendButton.disabled = !messageInput.value.trim() || isGenerating;
}

function autoResize() {
    messageInput.style.height = 'auto';
    messageInput.style.height = Math.min(messageInput.scrollHeight, 200) + 'px';
}

function updateXP(xp) {
    const topXp = document.getElementById('topXp');
    if (topXp) topXp.textContent = xp || 0;
    const mascot = document.querySelector('.app-mascot');
    if (mascot) {
        mascot.classList.remove('mascot-celebrate');
        void mascot.offsetWidth; // restart the CSS animation
        mascot.classList.add('mascot-celebrate');
        setTimeout(() => mascot.classList.remove('mascot-celebrate'), 700);
    }
}

// ============================================================
// View Management
// ============================================================
let sectionLoaderDepth = 0;
function showSectionLoader(message) {
    const el = document.getElementById('sectionLoader');
    if (!el) return;
    sectionLoaderDepth += 1;
    if (message) {
        const text = el.querySelector('.loader-text');
        if (text) text.textContent = message;
    }
    el.hidden = false;
}
function hideSectionLoader() {
    sectionLoaderDepth = Math.max(0, sectionLoaderDepth - 1);
    if (sectionLoaderDepth === 0) {
        const el = document.getElementById('sectionLoader');
        if (el) el.hidden = true;
    }
}
async function withSectionLoader(task, message) {
    showSectionLoader(message);
    try {
        return await task();
    } finally {
        setTimeout(hideSectionLoader, 180);
    }
}

function animateView(element) {
    if (!element) return;
    element.classList.remove('view-enter');
    void element.offsetWidth;
    element.classList.add('view-enter');
    setTimeout(() => element.classList.remove('view-enter'), 320);
}

function setBottomNav(key) {
    document.querySelectorAll('[data-nav]').forEach(b => {
        b.classList.toggle('active', b.dataset.nav === key);
    });
}

function getToolContent() { return document.getElementById('toolContent'); }

function setCoursesNavActive(active) {
    if (!coursesNav) return;
    coursesNav.classList.toggle('active', active);
    if (active) coursesNav.setAttribute('aria-current', 'page');
    else coursesNav.removeAttribute('aria-current');
}

function setToolViewBackTarget(target) {
    toolViewBackTarget = target;
    const label = target === 'courses' ? 'Back to courses' : 'Back to chat';
    btnBackToChat.title = label;
    btnBackToChat.setAttribute('aria-label', label);
}

function showToolView(title, html, options = {}) {
    if (typeof examState !== 'undefined' && examState.phase === 'taking' && !examState.paused) {
        pauseExam();
    }
    if (typeof stopExamWritingSectionTimer === 'function') stopExamWritingSectionTimer();
    courseLoadRequestId += 1;
    // Only one primary view may be visible at a time.
    document.getElementById('learnView').style.display = 'none';
    setBottomNav(options.section === 'courses' ? 'learn' : 'practice');
    activeMainSection = options.section || 'tool';
    setCoursesNavActive(activeMainSection === 'courses');
    setToolViewBackTarget(options.backTarget || 'chat');
    document.getElementById('chatView').style.display = 'none';
    document.getElementById('toolView').style.display = 'flex';
    getToolContent().innerHTML = `<div class="tool-header"><h2>${options.icon ? alloIcon(options.icon, 'tool-icon') : ''}${title}</h2></div>` + html;
    document.getElementById('chatTitle').textContent = title;
    document.getElementById('btnBackToChat').style.display = 'flex';
    animateView(document.getElementById('toolView'));
    // Reset scroll so the user sees the top of the new view
    getToolContent().scrollTop = 0;
}

function showChatView() {
    // Pause an active mock test instead of clearing its timer
    if (typeof examState !== 'undefined' && examState.phase === 'taking' && !examState.paused) {
        pauseExam();
    }
    if (typeof stopExamWritingSectionTimer === 'function') stopExamWritingSectionTimer();
    courseLoadRequestId += 1;
    // Bug fix: the Learn view used to stay visible, pushing chat halfway down.
    document.getElementById('learnView').style.display = 'none';
    setBottomNav('tutor');
    animateView(document.getElementById('chatView'));
    activeMainSection = 'chat';
    setCoursesNavActive(false);
    setToolViewBackTarget('chat');
    document.getElementById('toolView').style.display = 'none';
    document.getElementById('chatView').style.display = 'flex';
    document.getElementById('chatTitle').textContent = 'Allo — French AI Tutor';
    document.getElementById('btnBackToChat').style.display = 'none';
    // Reset scroll so the user sees the latest messages / welcome
    messagesContainer.scrollTop = messagesContainer.scrollHeight;
}

function handleToolViewBack() {
    if (toolViewBackTarget === 'courses' && typeof window.openCourses === 'function') {
        window.openCourses(selectedCourseLevel);
        return;
    }
    // Keep a snapshot so an interrupted exercise can be resumed from chat.
    const content = getToolContent();
    if (content && content.querySelector('.tool-header') && toolViewBackTarget !== 'courses') {
        lastToolSnapshot = {
            title: document.getElementById('chatTitle').textContent,
            html: content.innerHTML,
            backTarget: toolViewBackTarget
        };
    }
    showChatView();
    updateResumeButton();
}

function updateResumeButton() {
    const btn = document.getElementById('resumeActivityBtn');
    if (btn) btn.hidden = !lastToolSnapshot;
}

window.resumeLastTool = function() {
    if (!lastToolSnapshot) return;
    const snapshot = lastToolSnapshot;
    activeMainSection = 'tool';
    setCoursesNavActive(false);
    setToolViewBackTarget(snapshot.backTarget || 'chat');
    document.getElementById('chatView').style.display = 'none';
    document.getElementById('toolView').style.display = 'flex';
    getToolContent().innerHTML = snapshot.html;
    document.getElementById('chatTitle').textContent = snapshot.title;
    document.getElementById('btnBackToChat').style.display = 'flex';
    getToolContent().scrollTop = 0;
};

btnBackToChat?.addEventListener('click', handleToolViewBack);

// ============================================================
// Welcome message (single source of truth)
// ============================================================
function welcomeHTML() { return `
<div class="welcome-message">
    <div class="welcome-icon" aria-hidden="true"><img class="app-mascot" src="/static/mascot.svg" alt=""></div>
    <p class="welcome-eyebrow">Your ${escapeHtml(currentLevel || 'A1')} French companion</p>
    <h2>Allo! Let’s make French feel natural.</h2>
    <p>Practise a little at a time with friendly explanations, useful lessons and conversations that meet you where you are.</p>
    <div class="quick-actions">
        <button class="quick-action" data-action="send-quick-message" data-text="Teach me French greetings"><span class="quick-index">01</span> Learn greetings</button>
        <button class="quick-action" data-action="send-quick-message" data-text="Show me numbers 1-20 in French"><span class="quick-index">02</span> Numbers 1–20</button>
        <button class="quick-action" data-action="send-quick-message" data-text="Practice conversation at a café"><span class="quick-index">03</span> Café conversation</button>
        <button class="quick-action" data-action="send-quick-message" data-text="Give me a French quiz"><span class="quick-index">04</span> Try a quick quiz</button>
        <button class="quick-action resume-action" data-action="resume-last-tool" id="resumeActivityBtn" hidden><span class="quick-index">↺</span> Resume last activity</button>
    </div>
</div>`; }

function resetChatToWelcome() {
    currentConvId = null;
    chatTitle.textContent = 'Allo — French AI Tutor';
    messagesContainer.innerHTML = welcomeHTML();
    updateResumeButton();
}

// ============================================================
// Session Management
// ============================================================// ============================================================
// Chat
// ============================================================
async function sendMessage(text) {
    if (!text.trim() || isGenerating) return;
    isGenerating = true;
    updateSendButton();
    addMessage(text, 'user');
    messageInput.value = '';
    messageInput.placeholder = 'Ask me anything about French...';
    autoResize();
    addTypingIndicator();

    if (!currentConvId) await createConversation();
    
    // Detect content ingestion: long text that looks like French content
    const hasFrenchChars = /[\u00C0-\u024F]/.test(text);
    const isLongText = text.length > 150;
    const isContentIngestion = isLongText && hasFrenchChars;
    
    // Detect writing correction: user explicitly asks for correction or long French text
    const isWritingCorrection = /correct|corriger|corrige|fix|review|check.*writing|rewrite/i.test(text) && hasFrenchChars;
    
    if (isContentIngestion && !isWritingCorrection) {
        try {
            removeTypingIndicator();
            await ingestFrenchContent(text);
        } catch(e) {
            removeTypingIndicator();
            addMessage('Error processing content.', 'assistant');
        } finally {
            isGenerating = false;
            updateSendButton();
        }
        return;
    }
    
    if (isWritingCorrection) {
        try {
            removeTypingIndicator();
            await correctMyWriting(text);
        } catch(e) {
            removeTypingIndicator();
            addMessage('Error correcting writing.', 'assistant');
        } finally {
            isGenerating = false;
            updateSendButton();
        }
        return;
    }

    const context = chatContext;
    chatContext = {};
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 120000);
    const payload = { message: text, conv_id: currentConvId, level: currentLevel, ...context };
    let streamView = null;

    try {
        const final = await sendChatStreaming(payload, controller.signal, (delta) => {
            if (!streamView) {
                removeTypingIndicator();
                streamView = addStreamingMessage();
            }
            streamView.bubble.textContent += delta;
            messagesContainer.scrollTop = messagesContainer.scrollHeight;
        });
        if (streamView) streamView.message.remove();
        addMessage(final.response, 'assistant');
        if (final.total_xp) updateXP(final.total_xp);
        await loadConversations();
    } catch (e) {
        if (streamView) streamView.message.remove();
        removeTypingIndicator();
        if (e && e.name === 'AbortError') {
            addMessage('That took longer than expected. Please try again.', 'assistant');
        } else {
            // Streams can be blocked by proxies; fall back to the plain JSON endpoint.
            try {
                const r = await apiFetch('/api/chat', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(payload),
                    signal: controller.signal
                });
                const d = await r.json();
                if (!r.ok) throw new Error(d.detail || 'Chat failed');
                addMessage(d.response, 'assistant');
                if (d.total_xp) updateXP(d.total_xp);
                await loadConversations();
            } catch (e2) {
                addMessage('Sorry, I encountered an error. Please try again.', 'assistant');
            }
        }
    } finally {
        clearTimeout(timeoutId);
        isGenerating = false;
        updateSendButton();
    }
}

window.sendQuickMessage = function(text) {
    sendMessage(text);
};

async function createConversation() {
    const r = await apiFetch('/api/conversations', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ level: currentLevel })
    });
    const conv = await r.json();
    currentConvId = conv.id;
    chatTitle.textContent = conv.title;
    await loadConversations();
}

async function loadConversations() {
    try {
        const r = await apiFetch('/api/conversations');
        const convs = await r.json();
        chatList.innerHTML = convs.length ? '' : '<div class="no-data">No conversations</div>';
        convs.forEach(c => {
            const item = document.createElement('div');
            item.className = `chat-item ${c.id === currentConvId ? 'active' : ''}`;
            item.innerHTML = `<span class="chat-item-title">${escapeHtml(c.title||'Untitled')}</span><button class="btn-delete" data-id="${c.id}">×</button>`;
            item.addEventListener('click', (e) => {
                if (!e.target.classList.contains('btn-delete')) loadConversation(c.id);
            });
            item.querySelector('.btn-delete').addEventListener('click', (e) => {
                e.stopPropagation();
                deleteConversation(c.id);
            });
            chatList.appendChild(item);
        });
        if (!currentConvId && convs.length > 0 && messagesContainer.children.length === 0) {
            // Only auto-load the most-recent chat on initial app load,
            // when messages area is empty. After explicit "New Chat" or
            // "Clear All", the welcome screen is already showing, so skip.
            await loadConversation(convs[0].id);
        }
    } catch (e) { showToast('Could not load conversations (network error).', { retry: loadConversations }); }
}

async function loadConversation(convId) {
    currentConvId = convId;
    showChatView(); // bring chat to the front — was getting hidden behind tool view
    const conv = await apiFetch(`/api/conversations/${convId}`).then(r => r.json());
    chatTitle.textContent = conv.title || 'Chat';
    messagesContainer.innerHTML = '';
    (conv.messages || []).forEach(m => addMessage(m.content, m.role));
    await loadConversations();
}

async function deleteConversation(convId) {
    if (!await confirmDialog('Delete this conversation?')) return;
    await apiFetch(`/api/conversations/${convId}`, { method: 'DELETE' });
    if (currentConvId === convId) {
        showChatView();
        resetChatToWelcome();
    }
    await loadConversations();
}

// ============================================================
// Courses
// ============================================================
async function loadAvailableCourseLevels() {
    try {
        const response = await fetch('/api/courses', { credentials: 'same-origin' });
        if (!response.ok) throw new Error('Could not load published course levels');
        const levels = await response.json();
        if (!Array.isArray(levels) || !levels.length) return;

        AVAILABLE_COURSE_LEVELS = levels
            .filter(item => item && item.level)
            .map(item => ({ ...item, level: String(item.level) }));
        if (!AVAILABLE_COURSE_LEVELS.length) return;
        LEVEL_NAMES = Object.fromEntries(AVAILABLE_COURSE_LEVELS.map(item => [item.level, item.title || item.level]));

        if (levelSelector) {
            levelSelector.innerHTML = '';
            AVAILABLE_COURSE_LEVELS.forEach(item => {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = `level-btn${item.level === currentLevel ? ' active' : ''}`;
                button.dataset.level = item.level;
                const small = document.createElement('small');
                small.textContent = item.title || item.level;
                button.append(document.createTextNode(item.level), document.createElement('br'), small);
                levelSelector.appendChild(button);
            });
        }
        const note = document.getElementById('levelAvailabilityNote');
        if (note) note.style.display = AVAILABLE_COURSE_LEVELS.length > 1 ? 'none' : '';
    } catch (e) {
        // A1 remains a safe static fallback if the public catalog is unavailable.
        console.warn('Could not load published course levels', e);
    }
}

function renderCourseLevelPicker(activeLevel) {
    const levels = AVAILABLE_COURSE_LEVELS.length
        ? AVAILABLE_COURSE_LEVELS
        : [{ level: activeLevel || 'A1', title: LEVEL_NAMES[activeLevel] || activeLevel || 'Débutant' }];

    return `<nav class="course-level-picker" aria-label="Choose a course level">${levels.map(item => `
        <button type="button" class="course-level-option${item.level === activeLevel ? ' active' : ''}"
            data-action="select-course-level" data-level="${escapeHtml(item.level)}"
            aria-pressed="${item.level === activeLevel}">
            <span class="course-level-code">${escapeHtml(item.level)}</span>
            <span class="course-level-copy"><strong>${escapeHtml(item.title || item.level)}</strong></span>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 18 6-6-6-6"/></svg>
        </button>`).join('')}</nav>`;
}

function renderCourseNotice(course) {
    if (course.contentStatus === 'draft') {
        return '<aside class="course-integrity-note"><strong>Draft course.</strong> This practice content still needs independent French-educator review. It is not an official CEFR assessment.</aside>';
    }
    if (course.contentStatus === 'published_unattested') {
        return '<aside class="course-integrity-note"><strong>Published without a reviewer attestation.</strong> No reviewer name or qualification is recorded. This original practice content is not an official CEFR, NCLC, TEF, or TCF assessment or certification.</aside>';
    }
    return '<aside class="course-integrity-note">Practice content only — not an official CEFR, NCLC, TEF, or TCF assessment or certification.</aside>';
}

function renderCourseLesson(lesson, index, level) {
    const titleFr = lesson.titleFr || lesson.title || `Lesson ${index + 1}`;
    const titleEn = lesson.titleFr && lesson.title && lesson.titleFr !== lesson.title ? lesson.title : '';
    const minutes = Number(lesson.estimatedMinutes) || 30;
    const exerciseCount = Number(lesson.exerciseCount) || 0;
    const lessonId = escapeHtml(lesson.id);
    const safeLevel = escapeHtml(level);

    return `<article class="course-lesson-row">
        <span class="course-lesson-number" aria-hidden="true">${String(index + 1).padStart(2, '0')}</span>
        <div class="course-lesson-copy">
            <strong>${escapeHtml(titleFr)}</strong>
            ${titleEn ? `<span class="course-lesson-translation">${escapeHtml(titleEn)}</span>` : ''}
            <small>${minutes} min <span aria-hidden="true">·</span> ${exerciseCount} practice item${exerciseCount === 1 ? '' : 's'}</small>
        </div>
        <div class="course-lesson-actions">
            <button type="button" class="course-action course-action-primary" data-action="start-lesson-view"
                data-level="${safeLevel}" data-id="${lessonId}" aria-label="Learn: ${escapeHtml(titleFr)}">Learn</button>
            <button type="button" class="course-action" data-action="start-lesson-practice"
                data-level="${safeLevel}" data-id="${lessonId}" aria-label="Practice: ${escapeHtml(titleFr)}">Practice</button>
        </div>
    </article>`;
}

function renderCourseUnit(unit, index, level) {
    const lessons = Array.isArray(unit.lessons) ? unit.lessons : [];
    const titleFr = unit.titleFr || unit.title || `Unit ${index + 1}`;
    const titleEn = unit.titleFr && unit.title && unit.titleFr !== unit.title ? unit.title : '';
    const lessonCount = lessons.length;
    let html = `<details class="course-unit-card"${index === 0 ? ' open' : ''}>
        <summary class="course-unit-summary">
            <span class="course-unit-number">${String(index + 1).padStart(2, '0')}</span>
            <span class="course-unit-heading">
                <strong>${escapeHtml(titleFr)}</strong>
                ${titleEn ? `<small>${escapeHtml(titleEn)}</small>` : ''}
            </span>
            <span class="course-unit-count">${lessonCount} lesson${lessonCount === 1 ? '' : 's'}</span>
            <svg class="course-unit-chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="m7 10 5 5 5-5"/></svg>
        </summary>
        <div class="course-unit-body">`;

    if (unit.description) html += `<p class="course-unit-mission">${escapeHtml(unit.description)}</p>`;
    if (Array.isArray(unit.skillTags) && unit.skillTags.length) {
        html += '<div class="course-skill-tags">' + unit.skillTags.map(tag => `<span>${escapeHtml(tag)}</span>`).join('') + '</div>';
    }
    if (Array.isArray(unit.outcomes) && unit.outcomes.length) {
        html += '<h4 class="course-section-label">By the end, I can…</h4><ul class="course-outcomes">';
        unit.outcomes.forEach(outcome => { html += `<li>${escapeHtml(outcome)}</li>`; });
        html += '</ul>';
    }
    if (unit.capstone) {
        html += `<div class="course-capstone"><strong>Mission finale</strong><p>${escapeHtml(unit.capstone)}</p>`;
        if (Array.isArray(unit.capstoneCriteria) && unit.capstoneCriteria.length) {
            html += '<ul>' + unit.capstoneCriteria.map(criterion => `<li>${escapeHtml(criterion)}</li>`).join('') + '</ul>';
        }
        html += '</div>';
    }

    html += '<div class="course-lesson-list" aria-label="Lessons">';
    if (lessons.length) {
        lessons.forEach((lesson, lessonIndex) => {
            html += renderCourseLesson(lesson, lessonIndex, level);
        });
    } else {
        html += '<p class="no-data">No lessons are available in this unit yet.</p>';
    }
    html += '</div></div></details>';
    return html;
}

function renderCourseCatalog(course) {
    const units = Array.isArray(course.units) ? course.units : [];
    const lessonCount = units.reduce((count, unit) => count + (Array.isArray(unit.lessons) ? unit.lessons.length : 0), 0);
    const level = course.level || selectedCourseLevel;
    const levelName = LEVEL_NAMES[level] || level;
    const outcomes = Array.isArray(course.levelOutcomes) ? course.levelOutcomes : [];
    const availableLevelCount = Math.max(AVAILABLE_COURSE_LEVELS.length, 1);
    const unitMarkup = units.length
        ? units.map((unit, index) => renderCourseUnit(unit, index, level)).join('')
        : '<div class="course-empty-state"><p>No units are published for this course yet.</p></div>';

    let html = `<div class="course-hub">
        <header class="course-library-heading">
            <div>
                <p class="course-eyebrow">The Allo course library</p>
                <h2>Find your next lesson</h2>
                <p>Choose a level, explore a unit, and learn through practical French.</p>
            </div>
            <span class="course-level-count">${availableLevelCount} learning path${availableLevelCount === 1 ? '' : 's'}</span>
        </header>
        ${renderCourseLevelPicker(level)}
        <section class="course-overview-card" aria-label="${escapeHtml(course.title || `${level} course`)} overview">
            <div class="course-overview-copy">
                <p class="course-overview-kicker">${escapeHtml(level)} <span aria-hidden="true">·</span> ${escapeHtml(levelName)}</p>
                <h3>${escapeHtml(course.title || `${level} French course`)}</h3>
                <p>${escapeHtml(course.description || '')}</p>
            </div>
            <div class="course-overview-stats" aria-label="Course contents">
                <span><strong>${units.length}</strong><small>units</small></span>
                <span><strong>${lessonCount}</strong><small>lessons</small></span>
            </div>
        </section>
        ${renderCourseNotice(course)}
        ${outcomes.length ? `<details class="course-level-outcomes"><summary>What you’ll be able to do</summary><ul>${outcomes.map(outcome => `<li>${escapeHtml(outcome)}</li>`).join('')}</ul></details>` : ''}
        <section class="course-path-section" aria-label="Course units">
            <div class="course-path-heading">
                <div><p class="course-eyebrow">Your learning path</p><h3>Units</h3></div>
                <span>Open a unit to see its lessons</span>
            </div>
            <div class="course-unit-list">${unitMarkup}</div>
        </section>
    </div>`;
    getToolContent().innerHTML = html;
}

async function loadCourses(level = selectedCourseLevel) {
    const requestedLevel = level || currentLevel || 'A1';
    selectedCourseLevel = requestedLevel;
    const requestId = ++courseLoadRequestId;
    const content = getToolContent();
    content.scrollTop = 0;
    content.innerHTML = spinnerHTML(`Loading ${requestedLevel} course…`, false);

    try {
        const response = await apiFetch(`/api/courses/${encodeURIComponent(requestedLevel)}`);
        if (!response.ok) throw new Error('Could not load course');
        const course = await response.json();
        if (requestId !== courseLoadRequestId) return;
        selectedCourseLevel = course.level || requestedLevel;
        renderCourseCatalog(course);
    } catch (e) {
        if (requestId !== courseLoadRequestId) return;
        content.innerHTML = `<div class="course-load-error">
            <p class="course-eyebrow">Course unavailable</p>
            <h2>We couldn’t load this course.</h2>
            <p>Check your connection and try again.</p>
            <button type="button" class="course-action course-action-primary" data-action="retry-courses" data-level="${escapeHtml(requestedLevel)}">Try again</button>
        </div>`;
    }
}

// One catalog only: the old separate "Courses" tool is gone. Every entry
// point now lands on the unified interactive learning path.
window.openCourses = function(level) {
    if (typeof showLearnView !== 'function') return;
    showLearnView().then(() => {
        if (!level) return;
        const select = document.getElementById('learnLevel');
        if (select && [...select.options].some(option => option.value === level && !option.disabled)) {
            select.value = level;
            select.dispatchEvent(new Event('change'));
        }
    });
};

window.selectCourseLevel = function(level) {
    window.openCourses(level);
};

// ============================================================
// Lesson View — read content (vocab, grammar, conjugation, dialogue, cultural)
// ============================================================
window.startLessonView = async function(level, lessonId) {
    if (typeof showLearnView === 'function') await showLearnView();
    if (typeof window.startLearnSession === 'function') window.startLearnSession(level, lessonId);
};
window.startLessonPractice = function(level, lessonId) {
    window.startLessonView(level, lessonId);
};
window.__legacyStartLessonView = async function(level, lessonId) {
    showToolView('Lesson', spinnerHTML('Loading lesson…', false), { section: 'courses', backTarget: 'courses', icon: 'book' });
    try {
        const r = await apiFetch(`/api/courses/${level}/lessons/${lessonId}`);
        const lesson = await r.json();
        // If the learner asks the tutor about this lesson, ground the answer
        // in the real lesson content instead of keyword-guessing.
        chatContext = { mode: 'lesson', lesson_id: lessonId, level: level };
        renderLessonView(lesson, level);
    } catch (e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('book', 'tool-icon') + ' Lesson</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Could not load this lesson. Please try again.</p>';
    }
};

function escapeHtml(s) {
    if (s == null) return '';
    return String(s)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

// Task 5.4 (F8 dedup): spinnerHTML centralizes the 14+ near-duplicate
// 'text-align:center;padding:2rem' + typing-dots wrappers that were
// copy-pasted across showToolView callers.
function spinnerHTML(msg, withProgressBar) {
    const bar = withProgressBar
        ? '<div class="progress-bar"><div class="progress-fill progress-indeterminate"></div></div>'
        : '';
    return '<div style="text-align:center;padding:2rem"><div class="typing-dots"><div class="progress-status"><span class="progress-text">'
        + escapeHtml(msg)
        + '</span>' + bar + '</div></div></div>';
}

function setFeedback(fb, correct, text) {
    if (!fb) return;
    const base = fb.classList.contains('quiz-feedback') ? 'quiz-feedback' : 'exercise-feedback';
    fb.className = base + ' ' + (correct ? 'correct' : 'incorrect');
    fb.style.display = 'block';
    const clean = String(text == null ? '' : text).replace(/^[✓✗]\s*/, '');
    fb.innerHTML = alloIcon(correct ? 'star' : 'repeat', 'feedback-icon') + ' ' + escapeHtml(clean);
}

// Task 5.4 (F8 dedup): feedbackHTML centralizes the 25+ .quiz-feedback /
// .exercise-feedback class toggling + emoji prefix patterns.
function feedbackHTML(correct, text) {
    const cls = correct ? 'correct' : 'incorrect';
    return '<div class="quiz-feedback ' + cls + '">' + alloIcon(correct ? 'star' : 'repeat', 'feedback-icon') + ' ' + escapeHtml(String(text).replace(/^[✓✗]\s*/, '')) + '</div>';
}

// Task 4.10 (F4 fix): surface load failures to the user instead of silently
// rendering an empty UI. showToast stacks a dismissable banner with an
// optional Retry button that re-runs the failed loader.
function showToast(message, opts) {
    opts = opts || {};
    let host = document.getElementById('toastHost');
    if (!host) {
        host = document.createElement('div');
        host.id = 'toastHost';
        document.body.appendChild(host);
    }
    const el = document.createElement('div');
    el.className = 'toast toast-' + (opts.kind || 'error');
    el.textContent = message;
    if (opts.retry) {
        const btn = document.createElement('button');
        btn.textContent = 'Retry';
        btn.className = 'btn-retry';
        btn.addEventListener('click', () => { el.remove(); opts.retry(); });
        el.appendChild(btn);
    }
    const progress = document.createElement('div');
    progress.className = 'toast-progress';
    el.appendChild(progress);
    const close = document.createElement('button');
    close.textContent = '×';
    close.className = 'btn-close toast-close';
    close.addEventListener('click', () => el.remove());
    el.appendChild(close);
    host.appendChild(el);
    if (opts.timeout) setTimeout(() => el.remove(), opts.timeout);
    else setTimeout(() => el.remove(), 4000);
}

// Accessible in-app replacement for native confirm()/alert() dialogs.
function confirmDialog(message) {
    return new Promise(resolve => {
        const overlay = document.createElement('div');
        overlay.className = 'confirm-overlay';
        overlay.setAttribute('role', 'dialog');
        overlay.setAttribute('aria-modal', 'true');
        const box = document.createElement('div');
        box.className = 'confirm-box';
        const text = document.createElement('p');
        text.textContent = message;
        const actions = document.createElement('div');
        actions.className = 'confirm-actions';
        const cancel = document.createElement('button');
        cancel.className = 'btn-secondary';
        cancel.textContent = 'Cancel';
        const ok = document.createElement('button');
        ok.className = 'btn-danger';
        ok.textContent = 'Delete';
        const close = (result) => {
            overlay.remove();
            document.removeEventListener('keydown', onKey);
            resolve(result);
        };
        const onKey = (e) => { if (e.key === 'Escape') close(false); };
        cancel.addEventListener('click', () => close(false));
        ok.addEventListener('click', () => close(true));
        overlay.addEventListener('click', (e) => { if (e.target === overlay) close(false); });
        document.addEventListener('keydown', onKey);
        actions.append(cancel, ok);
        box.append(text, actions);
        overlay.appendChild(box);
        document.body.appendChild(overlay);
        ok.focus();
    });
}

function renderLessonView(lesson, level) {
    const titleFr = lesson.titleFr || lesson.title || 'Leçon';
    const titleEn = lesson.titleFr && lesson.title ? lesson.title : '';

    let html = `<div class="tool-header lesson-tool-header"><h2><span class="lesson-title-fr-large">${escapeHtml(titleFr)}</span>${titleEn ? `<span class="lesson-title-en-sub">${escapeHtml(titleEn)}</span>` : ''}</h2></div>`;
    html += `<div class="lesson-view">`;

    // Tab nav
    const tabs = [];
    tabs.push({ id: 'overview', label: 'Overview' });
    if (lesson.vocabulary && lesson.vocabulary.length) tabs.push({ id: 'vocabulary', label: `Vocab (${lesson.vocabulary.length})` });
    if (lesson.grammar && lesson.grammar.length) tabs.push({ id: 'grammar', label: `Grammar (${lesson.grammar.length})` });
    if (lesson.conjugation && lesson.conjugation.verbs && lesson.conjugation.verbs.length) tabs.push({ id: 'conjugation', label: `Conjugation (${lesson.conjugation.verbs.length})` });
    if (lesson.dialogue && lesson.dialogue.length) tabs.push({ id: 'dialogue', label: `Dialogue (${lesson.dialogue.length})` });
    if (lesson.culturalNote) tabs.push({ id: 'cultural', label: 'Cultural' });
    tabs.push({ id: 'practice', label: 'Practice' });

    html += `<nav class="lesson-tabs">`;
    tabs.forEach((t, i) => {
        html += `<button class="lesson-tab ${i === 0 ? 'active' : ''}" data-tab="${t.id}">${t.label}</button>`;
    });
    html += `</nav>`;

    // Sections — all rendered, only the first visible
    // Overview
    html += `<section class="lesson-section" data-section="overview">`;
    html += `<div class="lesson-overview">`;
    if (lesson.description) html += `<p class="lesson-description">${escapeHtml(lesson.description)}</p>`;
    if (lesson.objectives && lesson.objectives.length) {
        html += `<h3>Learning objectives · Objectifs</h3><ul class="lesson-objectives">`;
        lesson.objectives.forEach(o => { html += `<li>${escapeHtml(o)}</li>`; });
        html += `</ul>`;
    }
    if (lesson.skillTags && lesson.skillTags.length) {
        html += '<div class="course-skill-tags lesson-skill-tags">' + lesson.skillTags.map(tag => `<span>${escapeHtml(tag)}</span>`).join('') + '</div>';
    }
    if (lesson.transferTask) {
        html += `<div class="lesson-transfer-task"><h3>Use it · Mission pratique</h3><p>${escapeHtml(lesson.transferTask)}</p><p class="unscored-note">Open practice task — not automatically scored.</p>`;
        if (lesson.selfCheck && lesson.selfCheck.length) {
            html += '<ul>' + lesson.selfCheck.map(item => `<li>${escapeHtml(item)}</li>`).join('') + '</ul>';
        }
        html += '</div>';
    }
    html += `<div class="lesson-overview-meta">${alloIcon('timer')} ${lesson.estimatedMinutes || 30} min · ${(lesson.vocabulary||[]).length} words · ${(lesson.grammar||[]).length} grammar · ${(lesson.exercises||[]).length} exercises</div>`;
    html += `<div class="lesson-cta"><button class="lesson-learn-btn" data-action="start-lesson-practice" data-level="${level}" data-id="${lesson.id}">Start Practice →</button></div>`;
    html += `</div></section>`;

    // Vocabulary
    if (lesson.vocabulary && lesson.vocabulary.length) {
        html += `<section class="lesson-section" data-section="vocabulary" style="display:none">`;
        // Group by category for readability
        const byCat = {};
        lesson.vocabulary.forEach(v => {
            const c = v.category || 'Vocabulary';
            if (!byCat[c]) byCat[c] = [];
            byCat[c].push(v);
        });
        Object.keys(byCat).forEach(cat => {
            html += `<h3>${escapeHtml(cat)}</h3>`;
            html += `<div class="lesson-vocab-grid">`;
            byCat[cat].forEach(v => {
                html += `<div class="lesson-vocab-card">`;
                html += `<div class="lesson-vocab-fr">${escapeHtml(v.fr)}</div>`;
                if (v.ipa) html += `<div class="lesson-vocab-ipa">${escapeHtml(v.ipa)}</div>`;
                html += `<div class="lesson-vocab-en">${escapeHtml(v.en)}</div>`;
                if (v.example) html += `<div class="lesson-vocab-example">${escapeHtml(v.example)}${v.exampleEn ? ` — <em>${escapeHtml(v.exampleEn)}</em>` : ''}</div>`;
                html += `<button class="lesson-vocab-speak" data-action="speak" data-text="${escapeHtml(v.fr)}" title="Listen">${alloIcon('speaker')}</button>`;
                html += `</div>`;
            });
            html += `</div>`;
        });
        html += `</section>`;
    }

    // Grammar
    if (lesson.grammar && lesson.grammar.length) {
        html += `<section class="lesson-section" data-section="grammar" style="display:none">`;
        lesson.grammar.forEach(g => {
            html += `<div class="lesson-grammar-card">`;
            html += `<h3>${escapeHtml(g.title)}</h3>`;
            if (g.explanation) html += `<p>${escapeHtml(g.explanation)}</p>`;
            if (g.examples && g.examples.length) {
                html += `<div class="lesson-grammar-examples">`;
                g.examples.forEach(ex => {
                    html += `<div class="lesson-grammar-example"><div class="fr">${escapeHtml(ex.fr)}</div><div class="en">${escapeHtml(ex.en)}</div></div>`;
                });
                html += `</div>`;
            }
            if (g.table && g.table.headers && g.table.rows && g.table.rows.length) {
                html += `<table class="lesson-grammar-table"><thead><tr>`;
                g.table.headers.forEach(h => { html += `<th>${escapeHtml(h)}</th>`; });
                html += `</tr></thead><tbody>`;
                g.table.rows.forEach(row => {
                    html += `<tr>`;
                    row.forEach(cell => { html += `<td>${escapeHtml(cell)}</td>`; });
                    html += `</tr>`;
                });
                html += `</tbody></table>`;
                if (g.table.caption) html += `<div class="lesson-grammar-caption">${escapeHtml(g.table.caption)}</div>`;
            }
            if (g.tip) html += `<div class="lesson-grammar-tip">${alloIcon('bulb')} ${escapeHtml(g.tip)}</div>`;
            html += `</div>`;
        });
        html += `</section>`;
    }

    // Conjugation
    if (lesson.conjugation && lesson.conjugation.verbs && lesson.conjugation.verbs.length) {
        html += `<section class="lesson-section" data-section="conjugation" style="display:none">`;
        lesson.conjugation.verbs.forEach(v => {
            html += `<div class="lesson-conj-card">`;
            html += `<h3>${escapeHtml(v.infinitive)} — ${escapeHtml(v.tense || '')} <span class="lesson-conj-translation">(${escapeHtml(v.translation || '')})</span></h3>`;
            // v.conjugations is a list[{pronoun, form}, ...] — iterate, don't Object.entries()
            const forms = Array.isArray(v.conjugations) ? v.conjugations : [];
            if (forms.length) {
                html += `<table class="lesson-conj-table"><tbody>`;
                forms.forEach(entry => {
                    const pronoun = entry && entry.pronoun != null ? entry.pronoun : '';
                    const form = entry && entry.form != null ? entry.form : '';
                    html += `<tr><td class="pronoun">${escapeHtml(String(pronoun))}</td><td><strong>${escapeHtml(String(form))}</strong></td></tr>`;
                });
                html += `</tbody></table>`;
                if (forms.length < 6) {
                    html += `<div class="lesson-conj-note">${alloIcon('doc')} Partial table — only ${forms.length} form${forms.length === 1 ? '' : 's'} available in this lesson. Full conjugation practice is available in the Practice tab.</div>`;
                }
            } else {
                html += `<div class="lesson-conj-note">No conjugation forms in this lesson.</div>`;
            }
            if (v.sentenceRule) html += `<div class="lesson-conj-rule">${escapeHtml(v.sentenceRule)}</div>`;
            if (v.sentenceExamples && v.sentenceExamples.length) {
                html += `<div class="lesson-conj-examples">`;
                v.sentenceExamples.forEach(ex => {
                    html += `<div class="lesson-conj-example"><div class="fr">${escapeHtml(ex.fr)}</div><div class="en">${escapeHtml(ex.en)}</div></div>`;
                });
                html += `</div>`;
            }
            html += `</div>`;
        });
        html += `</section>`;
    }

    // Dialogue
    if (lesson.dialogue && lesson.dialogue.length) {
        html += `<section class="lesson-section" data-section="dialogue" style="display:none">`;
        html += `<div class="lesson-dialogue">`;
        lesson.dialogue.forEach(d => {
            const speakerLabel = d.name || d.speaker || '';
            html += `<div class="lesson-dialogue-line">`;
            if (speakerLabel) html += `<div class="lesson-dialogue-speaker">${escapeHtml(speakerLabel)}:</div>`;
            html += `<div class="lesson-dialogue-bubble">`;
            html += `<div class="fr">${escapeHtml(d.fr)}</div>`;
            if (d.en) html += `<div class="en">${escapeHtml(d.en)}</div>`;
            html += `<button class="lesson-vocab-speak" data-action="speak" data-text="${escapeHtml(d.fr)}" title="Listen">${alloIcon('speaker')}</button>`;
            html += `</div></div>`;
        });
        html += `</div></section>`;
    }

    // Cultural note
    if (lesson.culturalNote) {
        html += `<section class="lesson-section" data-section="cultural" style="display:none">`;
        html += `<div class="lesson-cultural">`;
        html += `<h3>${alloIcon('globe')} Note culturelle · Cultural note</h3>`;
        html += `<p>${escapeHtml(lesson.culturalNote)}</p>`;
        html += `</div></section>`;
    }

    // Practice CTA
    html += `<section class="lesson-section" data-section="practice" style="display:none">`;
    html += `<div class="lesson-practice-cta">`;
    html += `<h3>Ready to practice?</h3>`;
    html += `<p>You've reviewed the lesson content. Time to test your understanding with ${(lesson.exercises||[]).length + (lesson.conjugation?.practice?.length || 0) + (lesson.activities||[]).length} exercises.</p>`;
    html += `<button class="lesson-learn-btn" data-action="start-lesson-practice" data-level="${level}" data-id="${lesson.id}">${alloIcon('pen')} Start Practice</button>`;
    html += `</div></section>`;

    html += `</div>`; // end .lesson-view
    getToolContent().innerHTML = html;

    // Wire up tab clicks
    const tabs_ = getToolContent().querySelectorAll('.lesson-tab');
    const sections_ = getToolContent().querySelectorAll('.lesson-section');
    tabs_.forEach(tab => {
        tab.addEventListener('click', () => {
            tabs_.forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            const target = tab.getAttribute('data-tab');
            sections_.forEach(s => {
                s.style.display = s.getAttribute('data-section') === target ? 'block' : 'none';
            });
            // Reset scroll to top of content when switching tabs
            getToolContent().scrollTop = 0;
        });
    });
}

window.__legacyStartLessonPractice = async function(level, lessonId) {
    showToolView('Lesson Practice', spinnerHTML('Loading lesson exercises...', false), { section: 'courses', backTarget: 'courses', icon: 'doc' });
    try {
        const r = await apiFetch(`/api/practice/lesson/${level}/${lessonId}`, { method: 'POST' });
        const d = await r.json();
        
        if (!d.exercises || d.exercises.length === 0) {
            getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('doc', 'tool-icon') + ' Lesson Practice</h2></div><p style="color:var(--muted-foreground);text-align:center;padding:2rem">No exercises available for this lesson yet.</p>';
            return;
        }
        
        let html = `<div class="tool-header"><h2>${alloIcon('doc', 'tool-icon')} Practice: ${d.lesson.title} (${d.lesson.titleFr})</h2></div>`;
        html += `<div class="practiceset-container">`;
        html += `<div style="font-size:0.8rem;color:var(--muted-foreground);margin-bottom:1rem">${d.total} exercises</div>`;
        
        d.exercises.forEach((ex, i) => {
            html += `<div class="practiceset-item">`;
            html += `<div class="practiceset-number">${i+1}</div>`;
            html += renderExercise(ex, JSON.stringify(ex));
            html += '</div>';
        });
        
        html += '</div>';
        getToolContent().innerHTML = html;
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('doc', 'tool-icon') + ' Lesson Practice</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Error loading lesson practice. Try again.</p>';
    }
};
window.startLessonPractice = function(level, lessonId) {
    window.startLessonView(level, lessonId);
};

// ============================================================
// Scenarios
// ============================================================
async function loadScenarios() {
    if (!scenarioList) return; // scenarios now live in the unified Practice hub
    try {
        const r = await apiFetch('/api/scenarios');
        const scenarios = await r.json();
        scenarioList.innerHTML = '';
        scenarios.forEach(s => {
            const item = document.createElement('div');
            item.className = 'scenario-item';
            item.innerHTML = `<span class="scenario-item-icon">${escapeHtml(s.icon)}</span><div class="course-item-info"><div class="course-item-title">${escapeHtml(s.labelFr)}</div><div class="course-item-desc">${escapeHtml(s.description)}</div></div>`;
            item.addEventListener('click', () => {
                // Scenario is a chat exercise — switch to chat view first so the message isn't hidden behind tool view
                showChatView();
                chatContext = { mode: 'conversation', scenario_id: s.id };
                sendMessage(`Let's practice a conversation scenario: ${s.labelFr} - ${s.description}`);
            });
            scenarioList.appendChild(item);
        });
    } catch (e) { showToast('Could not load scenarios (network error).', { retry: loadScenarios }); }
}

// ============================================================
// Unified Practice hub — scenarios + quick drills in one place
// ============================================================
window.showPractice = async function() {
    showSectionLoader('Pip is laying out your drills…');
    try {
    showToolView('Practice', spinnerHTML('Loading your practice hub…', false), { section: 'practice', icon: 'practice' });
    const quick = `
        <div class="practice-grid">
            <button class="practice-card" data-action="start-vocab-quiz"><span class="card-icon">${alloIcon('doc')}</span><strong>Vocab Quiz</strong><small>Quick multiple choice</small></button>
            <button class="practice-card" data-action="start-conj-quiz"><span class="card-icon">${alloIcon('repeat')}</span><strong>Conjugation Drill</strong><small>Verb forms</small></button>
            <button class="practice-card" data-action="start-flashcard-review"><span class="card-icon">${alloIcon('cards')}</span><strong>Flashcards</strong><small>Spaced review</small></button>
            <button class="practice-card" data-action="show-word-of-day"><span class="card-icon">${alloIcon('calendar')}</span><strong>Word of the Day</strong><small>One useful word</small></button>
        </div>`;
    let scenariosHtml = '<p class="session-text">Loading scenarios…</p>';
    try {
        const scenarios = await apiFetch('/api/scenarios').then(r => r.json());
        scenariosHtml = scenarios.length
            ? `<div class="practice-grid">${scenarios.map(s => `
                <button class="practice-card" data-action="practice-scenario" data-id="${escapeHtml(s.id)}" data-label="${escapeHtml(s.labelFr)}" data-desc="${escapeHtml(s.description)}" data-icon="${escapeHtml(s.icon)}">
                    <span>${escapeHtml(s.icon)}</span><strong>${escapeHtml(s.labelFr)}</strong><small>${escapeHtml(s.description)}</small>
                </button>`).join('')}</div>`
            : '<p class="session-text">No scenarios available yet.</p>';
    } catch (e) {
        scenariosHtml = '<p class="session-text">Could not load scenarios.</p>';
    }
    getToolContent().innerHTML = `
        <div class="practice-hub">
            <div class="practice-hub-head"><p class="session-kicker">Daily drills</p><h2 class="session-title">Practice</h2></div>
            ${quick}
            <div class="practice-hub-head"><p class="session-kicker">Conversation scenarios</p><h3>Talk about real situations</h3></div>
            ${scenariosHtml}
        </div>`;
    } finally {
        setTimeout(hideSectionLoader, 180);
    }
};

// ============================================================
// Settings
// ============================================================
function syncLevelSelection(level) {
    currentLevel = level || 'A1';
    selectedCourseLevel = currentLevel;
    document.getElementById('currentLevel').textContent = currentLevel;
    document.getElementById('levelName').textContent = LEVEL_NAMES[currentLevel] || '';
    document.querySelectorAll('.level-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.level === currentLevel);
    });
}

async function loadUser() {
    try {
        const r = await apiFetch('/api/user');
        const user = await r.json();
        syncLevelSelection(user.level || 'A1');
        document.getElementById('userName').value = user.name || '';
    } catch(e) { showToast('Could not load user (network error).', { retry: loadUser }); }
}

async function storage_user_level(level) {
    syncLevelSelection(level);
    try {
        await apiFetch('/api/user', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ level })
        });
    } catch(e) { showToast('Could not load user (network error).', { retry: loadUser }); }
}

async function changePasswordSubmit() {
    const currentInput = document.getElementById('settingsCurrentPassword');
    const newInput = document.getElementById('settingsNewPassword');
    const current = currentInput ? currentInput.value : '';
    const next = newInput ? newInput.value : '';
    if (!current || !next) {
        showToast('Enter your current and new password.', { kind: 'error' });
        return;
    }
    try {
        // Phase 4 (ALL-10): bumps the server-side token_version, signing
        // out every other session.
        const r = await apiFetch('/api/auth/change-password', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ current_password: current, new_password: next })
        });
        if (!r.ok) {
            const err = await r.json().catch(() => ({}));
            showToast(err.detail || 'Could not change password. Check your current password.', { kind: 'error' });
            return;
        }
        currentInput.value = '';
        newInput.value = '';
        showToast('Password changed. Your other sessions were signed out.', { kind: 'success' });
    } catch(e) {
        if (e && e.message === 'Session expired') return;
        showToast('Could not change password (network error).', { kind: 'error' });
    }
}

async function exportAllDataSubmit() {
    try {
        // Phase 4 follow-up 3: one portable JSON document with everything
        // stored with the account (docs/PRIVACY.md §5).
        const r = await apiFetch('/api/account/export');
        if (!r.ok) {
            showToast('Could not export your data.', { kind: 'error' });
            return;
        }
        const data = await r.json();
        const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `allo-account-export-${new Date().toISOString().slice(0, 10)}.json`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        showToast('Account export downloaded.', { kind: 'success' });
    } catch(e) {
        if (e && e.message === 'Session expired') return;
        showToast('Could not export your data (network error).', { kind: 'error' });
    }
}

async function deleteAccountSubmit() {
    const passwordInput = document.getElementById('settingsDeletePassword');
    const password = passwordInput ? passwordInput.value : '';
    if (!password) {
        showToast('Enter your password to confirm deletion.', { kind: 'error' });
        return;
    }
    if (!window.confirm('Permanently delete your account and all your data? This cannot be undone.')) return;
    try {
        // Phase 4 (ALL-10): deletes the account and propagates the
        // deletion to every stored record (see docs/PRIVACY.md).
        const r = await apiFetch('/api/auth/me', {
            method: 'DELETE',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ password })
        });
        if (!r.ok) {
            const err = await r.json().catch(() => ({}));
            showToast(err.detail || 'Could not delete account. Check your password.', { kind: 'error' });
            return;
        }
        if (passwordInput) passwordInput.value = '';
        currentUser = null;
        showAuthScreen();
        setAuthUrl(false);
        showToast('Your account has been deleted.', { kind: 'success' });
    } catch(e) {
        if (e && e.message === 'Session expired') return;
        showToast('Could not delete account (network error).', { kind: 'error' });
    }
}

async function loadProgress() {
    try {
        const [p, s, stats] = await Promise.all([
            apiFetch('/api/progress').then(r => r.json()),
            apiFetch('/api/streaks').then(r => r.json()),
            apiFetch('/api/exercise-stats').then(r => r.json()).catch(() => ({accuracy: 0}))
        ]);
        const accuracyDisplay = document.getElementById('accuracyDisplay');
        if (accuracyDisplay) accuracyDisplay.textContent = stats.accuracy || 0;
    } catch(e) { showToast('Could not load user (network error).', { retry: loadUser }); }
}

// ============================================================
// Sidebar collapse
// ============================================================
document.querySelectorAll('.section-header').forEach(header => {
    header.addEventListener('click', event => {
        if (event.target.closest('.btn-icon')) return;
        const targetId = header.getAttribute('data-target');
        if (!targetId) return;
        const content = document.getElementById(targetId);
        const icon = header.querySelector('.collapse-icon');
        if (content) {
            content.classList.toggle('collapsed');
            if (icon) icon.style.transform = content.classList.contains('collapsed') ? 'rotate(-90deg)' : '';
        }
    });
});

// ============================================================
// Mobile sidebar helpers
// ============================================================
function isMobile() {
    // Matches the CSS breakpoint where the sidebar becomes a fixed drawer.
    return window.innerWidth <= 1023;
}

function syncSidebarToggleLabel() {
    const expanded = isMobile()
        ? sidebar.classList.contains('open')
        : !sidebar.classList.contains('collapsed');
    toggleSidebar.setAttribute('aria-expanded', String(expanded));
    toggleSidebar.setAttribute('aria-label', expanded
        ? (isMobile() ? 'Close navigation' : 'Collapse navigation')
        : 'Open navigation');
}

function openMobileSidebar() {
    sidebar.classList.add('open');
    if (sidebarBackdrop) sidebarBackdrop.classList.add('open');
    syncSidebarToggleLabel();
}

function closeMobileSidebar() {
    sidebar.classList.remove('open');
    if (sidebarBackdrop) sidebarBackdrop.classList.remove('open');
    syncSidebarToggleLabel();
}

function toggleSidebarState() {
    if (isMobile()) {
        sidebar.classList.toggle('open');
        if (sidebarBackdrop) sidebarBackdrop.classList.toggle('open');
    } else {
        sidebar.classList.toggle('collapsed');
        if (appContainer) appContainer.classList.toggle('sidebar-collapsed', sidebar.classList.contains('collapsed'));
        try {
            localStorage.setItem('alloSidebarCollapsed', sidebar.classList.contains('collapsed') ? '1' : '0');
        } catch (e) { /* storage may be disabled */ }
        if (collapseSidebar) {
            collapseSidebar.textContent = sidebar.classList.contains('collapsed') ? '»' : '«';
            collapseSidebar.setAttribute('aria-label', sidebar.classList.contains('collapsed') ? 'Expand navigation' : 'Collapse navigation');
        }
    }
    syncSidebarToggleLabel();
}

// ============================================================
// Event Listeners
// ============================================================
try {
    if (localStorage.getItem('alloSidebarCollapsed') === '1' && !isMobile()) {
        sidebar.classList.add('collapsed');
        if (appContainer) appContainer.classList.add('sidebar-collapsed');
        if (collapseSidebar) collapseSidebar.textContent = '»';
    }
} catch (e) { /* storage may be disabled */ }
syncSidebarToggleLabel();
toggleSidebar.addEventListener('click', toggleSidebarState);
if (collapseSidebar) collapseSidebar.addEventListener('click', toggleSidebarState);
if (reopenSidebar) reopenSidebar.addEventListener('click', toggleSidebarState);
document.getElementById('topAvatar')?.addEventListener('click', () => {
    if (typeof window.showRewards === 'function') window.showRewards();
});
if (sidebarBackdrop) {
    sidebarBackdrop.addEventListener('click', closeMobileSidebar);
}

// Close mobile sidebar when a navigation item is selected
sidebar.addEventListener('click', (e) => {
    if (!isMobile()) return;
    const clickable = e.target.closest('.chat-item, .sidebar-nav-link, .course-item, .scenario-item, .practice-item, .lesson-learn-btn, .lesson-practice-btn, .btn-new-chat');
    if (clickable) closeMobileSidebar();
});

window.addEventListener('resize', () => {
    if (!isMobile()) {
        closeMobileSidebar();
    } else {
        sidebar.classList.remove('collapsed');
        if (appContainer) appContainer.classList.remove('sidebar-collapsed');
        syncSidebarToggleLabel();
    }
});

document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && isMobile() && sidebar.classList.contains('open')) {
        closeMobileSidebar();
        toggleSidebar.focus();
    }
});

newChatBtn.addEventListener('click', () => {
    showChatView();        // bring chat to the front
    resetChatToWelcome();
    loadConversations();
});

document.getElementById('btnSettings').addEventListener('click', () => settingsModal.style.display = 'flex');
closeSettings.addEventListener('click', () => settingsModal.style.display = 'none');
document.getElementById('btnLogout')?.addEventListener('click', () => { settingsModal.style.display = 'none'; logout(); });
document.getElementById('btnChangePassword')?.addEventListener('click', changePasswordSubmit);
document.getElementById('btnExportAll')?.addEventListener('click', exportAllDataSubmit);
document.getElementById('btnDeleteAccount')?.addEventListener('click', deleteAccountSubmit);
settingsModal.addEventListener('click', (e) => { if (e.target === settingsModal) settingsModal.style.display = 'none'; });

levelSelector?.addEventListener('click', async (event) => {
    const btn = event.target.closest('.level-btn');
    if (!btn || !levelSelector.contains(btn)) return;
    document.querySelectorAll('.level-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    await storage_user_level(btn.dataset.level);
    if (activeMainSection === 'courses' && toolViewBackTarget === 'chat') {
        await loadCourses(btn.dataset.level);
    }
});

document.getElementById('userName').addEventListener('change', async (e) => {
    try {
        await apiFetch('/api/user', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: e.target.value })
        });
    } catch(err) {}
});

clearHistoryBtn.addEventListener('click', async () => {
    if (await confirmDialog('Clear all conversations?')) {
        await apiFetch('/api/history', { method: 'DELETE' });
        showChatView();
        resetChatToWelcome();
        loadConversations();
    }
});

voiceButton.addEventListener('click', toggleVoice);

sendButton.addEventListener('click', () => sendMessage(messageInput.value));
messageInput.addEventListener('input', () => { autoResize(); updateSendButton(); });
messageInput.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendButton.click(); } });

// ============================================================
// Init
// ============================================================
updateSendButton();
async function maybeShowStreakReminder() {
    try {
        if (!('Notification' in window) || Notification.permission !== 'granted') return;
        if (localStorage.getItem('alloReminder') !== '1') return;
        const today = new Date().toISOString().slice(0, 10);
        if (localStorage.getItem('alloReminderShown') === today) return;
        const streaks = await apiFetch('/api/streaks').then(r => r.json());
        const last = streaks?.last_active;
        if (last && last < today) {
            new Notification('Allo — keep your streak lit', {
                body: 'A five-minute lesson today keeps your French streak alive.',
                icon: '/static/mascot.svg', tag: 'allo-streak',
            });
            localStorage.setItem('alloReminderShown', today);
        }
    } catch (e) { /* notifications are decorative */ }
}

async function initApp() {
    await loadAvailableCourseLevels();
    await loadUser();
    loadScenarios();
    loadConversations();
    loadProgress();
    apiFetch('/api/rewards/summary').then(r => r.json()).then(data => {
        const topXp = document.getElementById('topXp');
        const topStreak = document.getElementById('topStreak');
        if (topXp) topXp.textContent = data.total_xp || 0;
        if (topStreak) topStreak.textContent = data.streak || 0;
        const avatar = document.getElementById('topAvatar');
        if (avatar && currentUser?.name) avatar.textContent = currentUser.name.slice(0, 1).toUpperCase();
    }).catch(() => {});
    updateResumeButton();
    maybeShowStreakReminder();
    initVoice();
    messageInput.focus();
    if (window.speechSynthesis) {
        window.speechSynthesis.getVoices();
        window.speechSynthesis.onvoiceschanged = () => window.speechSynthesis.getVoices();
    }
}

// Check auth on page load
checkAuth();

// PWA: cache the shell so a learner can reopen lessons offline.
if ('serviceWorker' in navigator && location.protocol === 'https:') {
    navigator.serviceWorker.register('/static/sw.js').catch(() => {});
}

// ============================================================
// Practice Functions
// ============================================================

window.startVocabQuiz = async function() {
    showToolView('Vocabulary Quiz', spinnerHTML('Generating quiz...', true), { icon: 'doc' });
    try {
        const r = await apiFetch('/api/practice/vocab-quiz', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ level: currentLevel, count: 5 })
        });
        const d = await r.json();
        
        if (!d.quiz) {
            getToolContent().innerHTML = `<div class="tool-header"><h2>${alloIcon('doc', 'tool-icon')} Vocabulary Quiz</h2></div><p style="color:var(--muted-foreground);text-align:center;padding:2rem">${d.message || 'No vocabulary available for this level yet.'}</p>`;
            return;
        }
        
        let html = '<div class="tool-header"><h2>' + alloIcon('doc', 'tool-icon') + ' Vocabulary Quiz</h2></div>';
        html += '<div class="quiz-container">';
        d.quiz.questions.forEach((q, i) => {
            html += `<div class="quiz-question"><p>${i+1}. ${q.question}</p><div class="quiz-options">`;
            q.options.forEach((o, j) => {
                html += `<button class="quiz-option" data-correct="${q.correct}" data-selected="${j}" data-action="quiz-answer">${String.fromCharCode(65+j)}. ${o}</button>`;
            });
            html += '</div><div class="quiz-feedback" style="display:none"></div></div>';
        });
        html += '</div>';
        
        getToolContent().innerHTML = html;
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('doc', 'tool-icon') + ' Vocabulary Quiz</h2></div><p style="color:var(--incorrect)">Error generating quiz. Try again.</p>';
    }
};

window.startConjQuiz = async function() {
    showToolView('Conjugation Drill', spinnerHTML('Generating drill...', true), { icon: 'repeat' });
    try {
        const r = await apiFetch('/api/practice/conj-quiz', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ level: currentLevel, count: 5 })
        });
        const d = await r.json();
        if (!d.quiz) {
            getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('repeat', 'tool-icon') + ' Conjugation Drill</h2></div><p style="color:var(--muted-foreground);text-align:center;padding:2rem">No conjugation data available.</p>';
            return;
        }
        let html = '<div class="tool-header"><h2>' + alloIcon('repeat', 'tool-icon') + ' Conjugation Drill</h2></div><div class="quiz-container">';
        d.quiz.questions.forEach((q, i) => {
            html += `<div class="quiz-question"><p>${i+1}. ${q.question}</p><div class="quiz-options">`;
            q.options.forEach((o, j) => { html += `<button class="quiz-option" data-correct="${q.correct}" data-selected="${j}" data-action="quiz-answer">${String.fromCharCode(65+j)}. ${o}</button>`; });
            html += '</div><div class="quiz-feedback" style="display:none"></div></div>';
        });
        html += '</div>';
        getToolContent().innerHTML = html;
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('repeat', 'tool-icon') + ' Conjugation Drill</h2></div><p style="color:var(--incorrect)">Error. Try again.</p>';
    }
};

window.startFlashcardReview = async function() {
    showToolView('Flashcard Review', spinnerHTML('Loading flashcards...', true), { icon: 'cards' });
    try {
        const [dueRes, statsRes] = await Promise.all([
            apiFetch('/api/flashcards/due').then(r => r.json()),
            apiFetch('/api/flashcards/stats').then(r => r.json())
        ]);
        
        if (dueRes.length === 0) {
            getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('cards', 'tool-icon') + ' Flashcard Review</h2></div><p style="color:var(--muted-foreground);text-align:center;padding:2rem">No flashcards due for review! ' + alloIcon('party') + ' Create flashcards by learning vocabulary, or ask me to generate some flashcards for you.</p>';
            return;
        }
        
        renderFlashcardReview(dueRes, statsRes);
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('cards', 'tool-icon') + ' Flashcard Review</h2></div><p style="color:var(--incorrect)">Error loading flashcards. Try again.</p>';
    }
};

let currentFlashcards = [];
let flashcardIndex = 0;

function renderFlashcardReview(cards, stats) {
    currentFlashcards = cards;
    flashcardIndex = 0;
    
    let html = '<div class="tool-header"><h2>' + alloIcon('cards', 'tool-icon') + ' Flashcard Review</h2></div>';
    html += '<div class="flashcard-review">';
    html += '<div class="flashcard-stats">';
    html += `<div class="flashcard-stat"><div class="flashcard-stat-value">${stats.due}</div><div class="flashcard-stat-label">Due</div></div>`;
    html += `<div class="flashcard-stat"><div class="flashcard-stat-value">${stats.learning}</div><div class="flashcard-stat-label">Learning</div></div>`;
    html += `<div class="flashcard-stat"><div class="flashcard-stat-value">${stats.mature}</div><div class="flashcard-stat-label">Mature</div></div>`;
    html += '</div>';
    html += renderFlashcard(cards[0]);
    html += `<div class="flashcard-progress">${flashcardIndex + 1} of ${cards.length}</div>`;
    html += '</div>';
    
    getToolContent().innerHTML = html;
}

function renderFlashcard(card) {
    return `
        <div class="flashcard-card" data-action="toggle-flipped" id="currentFlashcard">
            <div class="flashcard-inner">
                <div class="flashcard-front">
                    <div class="flashcard-word">${escapeHtml(card.front)}</div>
                    ${card.meta?.ipa ? `<div class="flashcard-ipa">${escapeHtml(card.meta.ipa)}</div>` : ''}
                    <div class="flashcard-tap">Tap to reveal</div>
                </div>
                <div class="flashcard-back">
                    <div class="flashcard-translation">${escapeHtml(card.back)}</div>
                    ${card.meta?.example ? `<div class="flashcard-example">${escapeHtml(card.meta.example)}</div>` : ''}
                </div>
            </div>
        </div>
        <div class="flashcard-actions">
            <button class="flashcard-btn hard" data-action="review-card" data-quality="1">${alloIcon('repeat', 'feedback-icon')} Hard</button>
            <button class="flashcard-btn good" data-action="review-card" data-quality="3">${alloIcon('star', 'feedback-icon')} Good</button>
            <button class="flashcard-btn easy" data-action="review-card" data-quality="5">${alloIcon('sparkle', 'feedback-icon')} Easy</button>
        </div>
    `;
}

window.reviewCurrentCard = async function(quality) {
    if (flashcardIndex >= currentFlashcards.length) return;
    
    const card = currentFlashcards[flashcardIndex];
    try {
        const r = await apiFetch(`/api/flashcards/${card.id}/review`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ quality })
        });
        const d = await r.json();
        if (d.total_xp) updateXP(d.total_xp);
    } catch(e) { showToast('Could not load user (network error).', { retry: loadUser }); }
    
    flashcardIndex++;
    if (flashcardIndex >= currentFlashcards.length) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('cards', 'tool-icon') + ' Flashcard Review</h2></div><p style="text-align:center;padding:2rem;font-size:1.2rem">' + alloIcon('party') + ' Session complete! Great work reviewing your flashcards!</p>';
        return;
    }
    
    const cardHtml = '<div class="tool-header"><h2>' + alloIcon('cards', 'tool-icon') + ' Flashcard Review</h2></div><div class="flashcard-review">' +
        renderFlashcard(currentFlashcards[flashcardIndex]) +
        `<div class="flashcard-progress">${flashcardIndex + 1} of ${currentFlashcards.length}</div>` +
        '</div>';
    getToolContent().innerHTML = cardHtml;
};

window.showWordOfDay = async function() {
    showToolView('Word of the Day', spinnerHTML('Loading...', false), { icon: 'calendar' });
    try {
        const r = await apiFetch('/api/practice/word-of-day');
        const d = await r.json();
        
        if (!d.word) {
            getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('calendar', 'tool-icon') + ' Word of the Day</h2></div><p style="color:var(--muted-foreground);text-align:center;padding:2rem">No vocabulary available yet. Start learning to build your word bank!</p>';
            return;
        }
        
        let html = '<div class="tool-header"><h2>' + alloIcon('calendar', 'tool-icon') + ' Word of the Day</h2></div>';
        html += '<div style="text-align:center;padding:2rem">';
        html += `<div style="font-size:1.5rem;font-weight:700;color:var(--primary);font-family:'Playfair Display',serif">${d.word.fr}</div>`;
        if (d.word.ipa) html += `<div style="font-size:0.9rem;color:var(--muted-foreground);font-style:italic">${escapeHtml(d.word.ipa)}</div>`;
        html += `<div style="font-size:1.1rem;margin:0.5rem 0">${d.word.en}</div>`;
        if (d.word.example) html += `<div style="font-size:0.85rem;color:var(--muted-foreground);font-style:italic">"${escapeHtml(d.word.example)}"</div>`;
        html += `<button class="btn-speak" data-action="speak" data-text="${escapeHtml(d.word.fr)}">${alloIcon('speaker')} Listen</button>`;
        html += '</div>';
        
        getToolContent().innerHTML = html;
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('calendar', 'tool-icon') + ' Word of the Day</h2></div><p style="color:var(--incorrect)">Error loading word of the day.</p>';
    }
};

// ============================================================
// French Content Ingestion
// ============================================================
window.promptContentIngest = function() {
    showToolView('French Content Tool', '<div style="text-align:center;padding:2rem"><p style="color:var(--muted-foreground)">Paste any French text below (article, lyrics, recipe, etc.) and I\'ll extract vocabulary, create flashcards, and generate a quiz for you!</p><textarea id="contentInput" style="width:100%;min-height:150px;padding:1rem;border:1px solid var(--border);border-radius:10px;font-family:inherit;font-size:0.95rem;resize:vertical;background:var(--input);color:var(--foreground)" placeholder="Paste French content here..."></textarea><div style="margin-top:1rem"><select id="contentLevel" style="padding:0.5rem;border:1px solid var(--border);border-radius:8px;background:var(--input);color:var(--foreground);margin-right:0.5rem"><option value="A1">A1</option><option value="A2">A2</option><option value="B1" selected>B1</option><option value="B2">B2</option></select><button class="btn-primary" data-action="submit-content-ingest">Analyze Content</button></div></div>');
};

window.submitContentIngest = async function() {
    const text = document.getElementById('contentInput')?.value;
    if (!text || !text.trim()) return;
    const level = document.getElementById('contentLevel')?.value || currentLevel;
    
    getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('file', 'tool-icon') + ' French Content Tool</h2></div><div style="text-align:center;padding:2rem"><div class="typing-dots"><div class="progress-status"><span class="progress-text">Analyzing content...</span></div></div></div>';
    
    try {
        const r = await apiFetch('/api/content/ingest', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text, level })
        });
        const d = await r.json();
        
        let html = '<div class="tool-header"><h2>' + alloIcon('file', 'tool-icon') + ' Content Analysis</h2></div><div class="content-ingestion">';
        
        // Summary
        html += `<div style="margin:0.75rem 0;padding:0.75rem;background:rgba(0,0,0,0.02);border-radius:8px">`;
        html += `<div style="font-weight:600;margin-bottom:0.25rem">Summary</div>`;
        html += `<div style="font-size:0.85rem">${alloIcon('doc')} ${d.summary.word_count} words • ${d.summary.sentence_count} sentences</div>`;
        html += `<div style="font-size:0.85rem">${alloIcon('book')} ${d.summary.vocabulary_found} vocabulary items found • ${alloIcon('cards')} ${d.summary.flashcards_generated} flashcards created</div>`;
        html += '</div>';
        
        if (d.vocabulary && d.vocabulary.length > 0) {
            html += '<div style="margin:0.75rem 0"><div style="font-weight:600;margin-bottom:0.5rem">Vocabulary Found</div><div style="display:flex;flex-wrap:wrap;gap:0.375rem">';
            d.vocabulary.forEach(v => {
                html += `<span style="padding:0.25rem 0.5rem;background:var(--card);border:1px solid var(--border);border-radius:6px;font-size:0.85rem"><strong>${escapeHtml(v.fr)}</strong> = ${escapeHtml(v.en)}</span>`;
            });
            html += '</div></div>';
        }

        if (d.flashcards_count > 0) {
            html += `<div style="margin:0.75rem 0;padding:0.5rem;background:rgba(45,106,79,0.08);border-radius:6px;font-size:0.85rem">✓ ${d.flashcards_count} flashcards added to your deck!</div>`;
        }

        if (d.quiz && d.quiz.exercises && d.quiz.exercises.length > 0) {
            html += `<div style="margin:0.75rem 0"><div style="font-weight:600;margin-bottom:0.5rem">${alloIcon('doc')} Content Quiz</div>`;
            d.quiz.exercises.forEach((ex, i) => {
                const id = 'ci-' + Math.random().toString(36).substr(2, 8);
                // Store exercise data for grading (replaces broken inline <script> injection).
                window._exercises = window._exercises || {};
                window._exercises[id] = ex;
                html += `<div class="exercise-container" id="${escapeHtml(id)}">`;
                html += `<div class="exercise-prompt">${i + 1}. ${escapeHtml(ex.prompt)}</div>`;
                html += `<div class="exercise-input-row">`;
                html += `<input class="exercise-input" data-submit-on-enter data-exercise-id="${escapeHtml(id)}" placeholder="Type your answer...">`;
                html += `<button class="exercise-submit" data-action="check-exercise" data-id="${escapeHtml(id)}">Check</button>`;
                html += `</div><div class="exercise-feedback" style="display:none"></div>`;
                html += '</div>';
            });
            html += '</div>';
        }
        
        html += '</div>';
        getToolContent().innerHTML = html;
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('file', 'tool-icon') + ' French Content Tool</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Error processing content. Try again.</p>';
    }
};

// ============================================================
// Adaptive Difficulty Analysis
// ============================================================
window.showAdaptiveAnalysis = async function() {
    showToolView('Learning Analysis', spinnerHTML('Analyzing your performance...', false), { icon: 'chart' });
    try {
        const r = await apiFetch('/api/adaptive/analysis');
        const d = await r.json();
        
        const { analysis, adjustments } = d;
        
        let html = '<div class="tool-header"><h2>' + alloIcon('chart', 'tool-icon') + ' Your Learning Profile</h2></div><div class="adaptive-analysis">';
        
        html += `<div style="margin:0.75rem 0;padding:0.75rem;background:rgba(0,0,0,0.02);border-radius:8px">`;
        html += `<div class="flashcard-stats">`;
        html += `<div class="flashcard-stat"><div class="flashcard-stat-value">${analysis.total_exercises}</div><div class="flashcard-stat-label">Exercises Done</div></div>`;
        html += `<div class="flashcard-stat"><div class="flashcard-stat-value">${analysis.overall_accuracy}%</div><div class="flashcard-stat-label">Accuracy</div></div>`;
        html += `<div class="flashcard-stat"><div class="flashcard-stat-value">${analysis.recent_trend === 'improving' ? alloIcon('chart') : analysis.recent_trend === 'declining' ? alloIcon('chart') : '➡'}</div><div class="flashcard-stat-label">Trend</div></div>`;
        html += '</div></div>';
        
        if (analysis.weak_types.length > 0) {
            html += '<div style="margin:0.75rem 0"><div style="font-weight:600;margin-bottom:0.5rem;color:var(--incorrect)">Areas to Improve</div>';
            analysis.weak_types.forEach(w => {
                html += `<div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.375rem;font-size:0.85rem">`;
                html += `<span style="min-width:120px">${w.type.replace(/_/g, ' ')}</span>`;
                html += `<div style="flex:1;height:6px;background:var(--border);border-radius:3px;overflow:hidden"><div style="width:${w.accuracy}%;height:100%;background:var(--incorrect);border-radius:3px"></div></div>`;
                html += `<span style="min-width:40px;text-align:right">${w.accuracy}%</span></div>`;
            });
            html += '</div>';
        }
        
        if (analysis.strong_types.length > 0) {
            html += '<div style="margin:0.75rem 0"><div style="font-weight:600;margin-bottom:0.5rem;color:var(--correct)">Strengths</div>';
            analysis.strong_types.forEach(s => {
                html += `<div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.375rem;font-size:0.85rem">`;
                html += `<span style="min-width:120px">${s.type.replace(/_/g, ' ')}</span>`;
                html += `<div style="flex:1;height:6px;background:var(--border);border-radius:3px;overflow:hidden"><div style="width:${s.accuracy}%;height:100%;background:var(--correct);border-radius:3px"></div></div>`;
                html += `<span style="min-width:40px;text-align:right">${s.accuracy}%</span></div>`;
            });
            html += '</div>';
        }
        
        if (analysis.recommendations.length > 0) {
            html += '<div style="margin:0.75rem 0"><div style="font-weight:600;margin-bottom:0.5rem">' + alloIcon('bulb') + ' Recommendations</div>';
            analysis.recommendations.forEach(rec => {
                html += `<div style="padding:0.5rem;background:rgba(45,106,79,0.08);border-radius:6px;font-size:0.85rem;margin-bottom:0.375rem">${rec}</div>`;
            });
            html += '</div>';
        }
        
        html += '<div style="margin:0.75rem 0;padding:0.5rem;background:rgba(0,0,0,0.02);border-radius:6px;font-size:0.8rem">';
        html += `<div>${alloIcon('target')} Practice exercises: ${adjustments.practice_count} per concept</div>`;
        html += `<div>${alloIcon('globe')} Language ratio: ${Math.round(adjustments.french_ratio * 100)}% French / ${Math.round((1 - adjustments.french_ratio) * 100)}% English</div>`;
        html += `<div>${alloIcon('chart')} Complexity: ${adjustments.complexity}</div></div>`;
        
        html += '</div>';
        getToolContent().innerHTML = html;
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('chart', 'tool-icon') + ' Learning Analysis</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Error loading analysis.</p>';
    }
};

// ============================================================
// Writing Correction Mode
// ============================================================
window.correctMyWriting = async function(text) {
    if (!text.trim()) return;
    
    showToolView('Writing Correction', spinnerHTML('Correcting your French writing...', true), { icon: 'write' });
    try {
        const r = await apiFetch('/api/writing/correct', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text })
        });
        const d = await r.json();
        
        let html = '<div class="tool-header"><h2>' + alloIcon('write', 'tool-icon') + ' Writing Correction</h2></div>';
        
        if (d.formatted) {
            html += d.formatted;
        } else if (d.response) {
            html += '<div class="writing-correction">' + parseMarkdown(d.response) + '</div>';
        }
        
        if (d.total_xp) {
            html += `<div class="session-feedback good" style="text-align:center;justify-content:center;margin-top:1rem">${alloIcon('star', 'feedback-icon')} +${d.xp_earned || 0} XP</div>`;
            updateXP(d.total_xp);
        }
        
        getToolContent().innerHTML = html;
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('write', 'tool-icon') + ' Writing Correction</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Error correcting writing. Try again.</p>';
    }
};

// ============================================================
// Exam Simulation Mode
// ============================================================
let examState = { testType: null, sectionId: null, setNum: null, questions: [], answers: {}, timer: null, timeLeft: 0, startTime: 0, phase: 'idle', paused: false, currentIdx: 0, fullLengthSimulation: false, reusesShortPracticeItems: false, singlePlayAudio: false, playedAudioIds: new Set() };
let examWritingSectionState = { timer: null, timeLeft: 0, phase: 'idle' };
const examWritingSectionAttempts = { TEF: 0, TCF: 0 };

function stopExamWritingSectionTimer() {
    if (examWritingSectionState.timer) clearInterval(examWritingSectionState.timer);
    examWritingSectionState.timer = null;
    if (examWritingSectionState.phase === 'taking') examWritingSectionState.phase = 'interrupted';
}

window.startMockTest = async function(testType) {
    stopExamWritingSectionTimer();
    if (examTaskState.timer) clearInterval(examTaskState.timer);
    showToolView(`${testType} Exam`, spinnerHTML('Loading exam...', false), { icon: 'doc' });
    try {
        const r = await apiFetch(`/api/exam/sets/${encodeURIComponent(testType)}`);
        if (!r.ok) throw new Error('Could not load test format');
        const exam = await r.json();

        let html = '';
        html += `<div class="exam-header" style="border-left:4px solid ${escapeHtml(exam.color)};padding-left:1rem;margin-bottom:1rem">`;
        html += `<div style="font-size:1.1rem;font-weight:700;color:${escapeHtml(exam.color)}">${escapeHtml(exam.fullName)}</div>`;
        html += `<div style="font-size:0.85rem;color:var(--muted-foreground)">${escapeHtml(exam.description)}</div>`;
        html += `<div style="font-size:0.8rem;margin-top:0.25rem">${alloIcon('clipboard')} ${escapeHtml(exam.administeredBy)} | ${alloIcon('target')} ${escapeHtml(exam.usedFor)}</div>`;
        html += `<div class="exam-practice-notice">${escapeHtml(exam.practiceNotice || 'Original, unofficial practice. This is not an official test or a score prediction.')}`;
        if (exam.formatSourceUrl) html += ` <a href="${escapeHtml(exam.formatSourceUrl)}" target="_blank" rel="noopener noreferrer">Official provider format</a>`;
        html += '</div></div>';

        html += '<div class="exam-format-card">';
        html += '<div class="exam-format-heading">' + alloIcon('clipboard') + ' Official Exam Format</div>';
        html += '<div class="exam-format-subtitle">Format and timings are references; check the provider for current requirements.</div>';
        for (const [sid, section] of Object.entries(exam.sections || {})) {
            const countText = section.questionCount != null
                ? `${section.questionCount} questions`
                : `${section.taskCount || 0} tasks`;
            html += `<div class="exam-format-row">`;
            html += `<span>${escapeHtml(section.icon || '')}</span>`;
            html += `<span class="exam-format-name"><strong>${escapeHtml(section.title)}</strong> <span>${escapeHtml(section.titleFr)}</span></span>`;
            html += `<span class="exam-format-count">${escapeHtml(countText)} · ${escapeHtml(section.durationMinutes)} min</span>`;
            html += '</div>';
        }
        html += '</div>';

        const plan = Array.isArray(exam.studyPlan) ? exam.studyPlan : [];
        const preparation = exam.preparation || {};
        const modules = Array.isArray(preparation.modules) ? preparation.modules : [];
        if (plan.length || modules.length) {
            html += '<section class="exam-preparation">';
            html += `<h3>${escapeHtml(preparation.title || 'Guided exam preparation')}</h3>`;
            html += `<p class="exam-prep-intro">${escapeHtml(preparation.formatNote || '')} Lessons use original practice examples. Work through one skill at a time; these materials do not predict an official score or guarantee a pass.</p>`;
            if (plan.length) {
                html += '<details class="exam-study-plan"><summary>Suggested study sequence</summary><ol>';
                for (const step of plan) {
                    html += `<li><strong>${escapeHtml(step.step || '')}</strong><ul>`;
                    for (const action of (step.actions || [])) html += `<li>${escapeHtml(action)}</li>`;
                    html += '</ul></li>';
                }
                html += '</ol></details>';
            }
            html += '<div class="exam-prep-modules">';
            for (const module of modules) {
                html += `<details class="exam-prep-module"><summary><span>${escapeHtml(module.skill || '')} · ${escapeHtml(module.title || '')}</span><small>${escapeHtml(module.durationMinutes || '')} min lesson</small></summary>`;
                html += `<p class="exam-prep-objective"><strong>Goal:</strong> ${escapeHtml(module.objective || '')}</p>`;
                if (Array.isArray(module.teach) && module.teach.length) {
                    html += '<h4>Strategy</h4><ul>';
                    for (const point of module.teach) html += `<li>${escapeHtml(point)}</li>`;
                    html += '</ul>';
                }
                if (module.guidedPractice) {
                    const practice = module.guidedPractice;
                    html += '<div class="exam-prep-practice"><strong>Guided practice</strong>';
                    if (practice.prompt) html += `<p>${escapeHtml(practice.prompt)}</p>`;
                    html += '<p class="exam-prep-instruction">Try the prompt before opening the transcript, sample reasoning, or outline.</p>';
                    if (practice.audioText) {
                        html += `<button class="btn-speak exam-prep-audio" data-action="speak" data-text="${escapeHtml(practice.audioText)}">${alloIcon('speaker')} Play generated practice audio</button>`;
                        html += `<details><summary>Reveal audio transcript</summary><p>${escapeHtml(practice.audioText)}</p></details>`;
                    }
                    if (practice.answer || practice.reasoning) {
                        html += '<details><summary>Reveal a sample answer and reasoning</summary>';
                        if (practice.answer) html += `<p><strong>Sample answer:</strong> ${escapeHtml(practice.answer)}</p>`;
                        if (practice.reasoning) html += `<p><strong>Why:</strong> ${escapeHtml(practice.reasoning)}</p>`;
                        html += '</details>';
                    }
                    if (Array.isArray(practice.modelPlan) && practice.modelPlan.length) {
                        html += '<details><summary>Open a planning outline</summary><ol>';
                        for (const point of practice.modelPlan) html += `<li>${escapeHtml(point)}</li>`;
                        html += '</ol></details>';
                    }
                    html += '</div>';
                }
                if (module.transferTask) html += `<p class="exam-prep-transfer"><strong>Transfer:</strong> ${escapeHtml(module.transferTask)}</p>`;
                if (Array.isArray(module.selfCheck) && module.selfCheck.length) {
                    html += '<details class="exam-prep-selfcheck"><summary>Self-check</summary><ul>';
                    for (const item of module.selfCheck) html += `<li>${escapeHtml(item)}</li>`;
                    html += '</ul></details>';
                }
                html += '</details>';
            }
            html += '</div></section>';
        }

        for (const [sid, section] of Object.entries(exam.sections || {})) {
            const sets = Array.isArray(section.sets) ? section.sets : [];
            const tasks = Array.isArray(section.tasks) ? section.tasks : [];
            if (!sets.length && !tasks.length) continue;
            html += `<div class="exam-practice-section">`;
            html += `<div class="exam-practice-section-title">${escapeHtml(section.icon || '')} ${escapeHtml(section.title)}</div>`;
            if (sets.length) {
                html += '<div class="exam-set-buttons">';
                for (const set of sets) {
                    const label = set.fullLengthSimulation ? 'Full-length rehearsal' : (set.isAI ? 'AI' : `Set ${set.setNum}`);
                    const cls = set.fullLengthSimulation ? 'exam-set-btn exam-full-length-btn' : (set.isAI ? 'exam-set-btn ai' : 'exam-set-btn');
                    const durationLabel = set.timeLimitMinutes != null ? ` · ${set.timeLimitMinutes} min` : '';
                    html += `<button class="${cls}" data-action="start-exam-section" data-type="${escapeHtml(testType)}" data-section="${escapeHtml(sid)}" data-set="${escapeHtml(set.setNum)}" style="border-color:${escapeHtml(exam.color)}">${escapeHtml(label)}<br><small>${escapeHtml(set.questionCount)} questions${escapeHtml(durationLabel)}</small></button>`;
                }
                html += '</div>';
                if (Number(section.practiceQuestionCount) > 0) {
                    html += `<p class="exam-set-note">${escapeHtml(section.practiceQuestionCount)} original items across the short skill-drill bank.</p>`;
                }
                if (sets.some(set => set.reusesShortPracticeItems)) {
                    html += '<p class="exam-set-note">The timed rehearsal uses original questions also found in the short drills. It is for pacing practice, not a fresh or official mock.</p>';
                }
            }
            if (sid === 'writing' && tasks.length) {
                html += `<button class="exam-section-practice-btn" data-action="start-exam-writing-section" data-type="${escapeHtml(testType)}">Start full writing-section rehearsal · ${escapeHtml(section.durationMinutes)} min</button>`;
                html += '<p class="exam-set-note">One original prompt from each official task type; a shared section timer, word counts, and optional language feedback are provided. Responses are not scored.</p>';
            }
            if (tasks.length) {
                html += `<p class="exam-task-group-note">Official format: ${escapeHtml(section.taskCount || 0)} task slots · ${escapeHtml(section.practiceTaskCount || tasks.length)} original practice prompts. Use the criteria as a self-check, not an official rubric or score.</p>`;
                const taskGroups = new Map();
                for (const task of tasks) {
                    const family = task.taskFamily || task.id;
                    if (!taskGroups.has(family)) taskGroups.set(family, []);
                    taskGroups.get(family).push(task);
                }
                for (const group of taskGroups.values()) {
                    const orderedTasks = group.slice().sort((a, b) => a.variantNumber - b.variantNumber);
                    const familyHeading = String(orderedTasks[0].title || '').split('·').slice(0, 2).join('·').trim();
                    html += `<div class="exam-task-group"><h4 class="exam-task-family-title">${escapeHtml(familyHeading)}</h4><div class="exam-task-list">`;
                    for (const task of orderedTasks) {
                        const limits = task.wordMin
                            ? `${task.wordMin}${task.wordMax ? `–${task.wordMax}` : '+'} words · `
                            : '';
                        const timeLabel = task.durationMinutes != null
                            ? `${task.durationMinutes} min`
                            : `${section.durationMinutes} min for the full section`;
                        const variantLabel = task.variantNumber === 1 ? 'Original prompt' : `Practice variation ${task.variantNumber}`;
                        const buttonTitle = String(task.title || '').split('·').slice(1).join('·').replace(/\s*Variation\s+\d+$/i, '').trim();
                        html += `<button class="exam-task-button" data-action="start-exam-task" data-type="${escapeHtml(testType)}" data-section="${escapeHtml(sid)}" data-task="${escapeHtml(task.id)}">`;
                        html += `<span>${escapeHtml(buttonTitle || task.title)}</span><small>${escapeHtml(variantLabel)} · ${escapeHtml(limits)}${escapeHtml(timeLabel)}</small></button>`;
                    }
                    html += '</div></div>';
                }
            }
            html += '</div>';
        }

        getToolContent().innerHTML = `<div class="tool-header"><h2>${alloIcon('doc', 'tool-icon')} ${escapeHtml(exam.fullName)}</h2></div>` + html;
    } catch(e) {
        getToolContent().innerHTML = `<div class="tool-header"><h2>${alloIcon('doc', 'tool-icon')} ${escapeHtml(testType)} Exam</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Error loading exam. Try again.</p>`;
    }
};

let examTaskState = { testType: null, sectionId: null, taskId: null, timer: null };

window.startExamTask = async function(testType, sectionId, taskId) {
    stopExamWritingSectionTimer();
    if (examTaskState.timer) clearInterval(examTaskState.timer);
    examTaskState = { testType, sectionId, taskId, timer: null };
    getToolContent().innerHTML = spinnerHTML('Loading practice task...', false);
    try {
        const path = `/api/exam/tasks/${encodeURIComponent(testType)}/${encodeURIComponent(sectionId)}/${encodeURIComponent(taskId)}`;
        const r = await apiFetch(path);
        if (!r.ok) throw new Error('Practice task not found');
        const data = await r.json();
        const task = data.task;
        const isWritten = task.responseMode === 'written';
        const taskTiming = task.durationMinutes != null
            ? `${task.durationMinutes} min for this task`
            : `${data.sectionDurationMinutes} min total across the section; use the full-section rehearsal for shared timing`;
        const durationSeconds = Math.max(60, Math.round(Number(task.durationMinutes || 1) * 60));
        let html = `<div class="tool-header"><h2>${escapeHtml(data.testName)} · ${escapeHtml(task.title)}</h2></div>`;
        html += `<div class="exam-practice-notice">${escapeHtml(data.practiceNotice || 'Original, unofficial practice. This is not an official test or a score prediction.')}`;
        if (data.formatSourceUrl) html += ` <a href="${escapeHtml(data.formatSourceUrl)}" target="_blank" rel="noopener noreferrer">Official provider format</a>`;
        html += '</div>';
        html += `<section class="exam-task-card"><div class="exam-task-meta">${escapeHtml(data.sectionTitle)} · ${escapeHtml(taskTiming)}${task.prepMinutes ? ` · includes up to ${escapeHtml(task.prepMinutes)} minutes of preparation` : ''}</div>`;
        html += `<p class="exam-task-instructions">${escapeHtml(task.instructions)}</p>`;
        html += `<div class="exam-task-prompt">${escapeHtml(task.prompt)}</div>`;
        if (Array.isArray(task.rubric) && task.rubric.length) {
            html += '<details class="exam-task-rubric"><summary>Unofficial practice criteria</summary><p>Use these only for self-review; they are not the provider\'s official rubric and produce no task score.</p><ul>';
            for (const criterion of task.rubric) html += `<li>${escapeHtml(criterion)}</li>`;
            html += '</ul></details>';
        }
        if (isWritten) {
            if (task.durationMinutes != null) {
                html += `<div class="exam-task-timer-row"><strong id="examTaskTimer">${formatTime(durationSeconds)}</strong><button class="exam-task-submit" data-action="start-task-timer" data-seconds="${durationSeconds}">Start writing timer</button></div>`;
            }
            html += '<label class="exam-task-label" for="examTaskResponse">Your practice response (not submitted for an exam score)</label>';
            html += '<textarea id="examTaskResponse" class="exam-task-response" rows="9" maxlength="4000" placeholder="Rédigez votre réponse en français…"></textarea>';
            html += '<div id="examTaskWordCount" class="exam-task-word-count">0 words</div>';
            html += `<button class="exam-task-submit" data-action="submit-writing-task">Get language feedback · not a task score</button>`;
            html += '<div id="examTaskFeedback" class="exam-task-feedback" aria-live="polite"></div>';
        } else {
            html += '<div class="exam-speaking-note">Practise aloud. Allo does not record or automatically assess speaking proficiency.</div>';
            html += `<div class="exam-task-timer-row"><strong id="examTaskTimer">${formatTime(durationSeconds)}</strong><button class="exam-task-submit" data-action="start-task-timer" data-seconds="${durationSeconds}">Start practice timer</button></div>`;
        }
        if (Array.isArray(task.selfCheck) && task.selfCheck.length) {
            html += '<div class="exam-task-selfcheck"><strong>Self-check</strong>';
            for (const item of task.selfCheck) {
                html += `<label><input type="checkbox"> <span>${escapeHtml(item)}</span></label>`;
            }
            html += '</div>';
        }
        html += `<button class="exam-task-back" data-action="start-mock-test" data-type="${escapeHtml(data.testType)}">Back to ${escapeHtml(data.testName)} practice</button>`;
        html += '</section>';
        getToolContent().innerHTML = html;
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>Practice task</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Could not load this task. Please return to the practice menu and try again.</p>';
    }
};

window.startExamWritingSection = async function(testType, triggerButton = null) {
    if (triggerButton?.disabled) return;
    if (triggerButton) triggerButton.disabled = true;
    stopExamWritingSectionTimer();
    if (examTaskState.timer) clearInterval(examTaskState.timer);
    const normalizedType = String(testType || '').toUpperCase();
    getToolContent().innerHTML = spinnerHTML('Preparing the writing section...', false);
    try {
        const response = await apiFetch(`/api/exam/sets/${encodeURIComponent(normalizedType)}/writing`);
        if (!response.ok) throw new Error('Writing section is unavailable');
        const section = await response.json();
        const tasks = Array.isArray(section.tasks) ? section.tasks : [];
        const families = [...new Set(tasks.map(task => task.taskFamily).filter(Boolean))];
        if (!families.length) throw new Error('No writing prompts are available');

        const attempt = examWritingSectionAttempts[normalizedType] || 0;
        const variantNumber = (attempt % 3) + 1;
        examWritingSectionAttempts[normalizedType] = attempt + 1;
        const selectedTasks = families.map(family => {
            const choices = tasks.filter(task => task.taskFamily === family);
            return choices.find(task => task.variantNumber === variantNumber) || choices[0];
        });
        const sectionMinutes = Number(section.durationMinutes || 60);
        examWritingSectionState = { timer: null, timeLeft: Math.round(sectionMinutes * 60), phase: 'taking' };
        const testName = normalizedType === 'TEF' ? 'TEF Canada' : 'TCF Canada';
        let html = `<div class="tool-header"><h2>${escapeHtml(testName)} · Full writing-section rehearsal</h2></div>`;
        html += '<div class="exam-practice-notice">Original, unofficial prompts · one prompt per official task type · shared section timer. Language feedback is optional and does not score your writing or predict an exam result. Leaving this page ends the timed session; responses are not saved.</div>';
        html += `<div class="exam-task-timer-row exam-writing-section-toolbar"><strong id="examWritingSectionTimer">${formatTime(examWritingSectionState.timeLeft)}</strong><button class="exam-task-back" data-action="finish-writing-section">Finish rehearsal</button></div>`;
        html += '<p id="examWritingSectionStatus" class="exam-speaking-note" aria-live="polite">The section timer is running. Responses remain on this page and are not submitted for an exam score.</p>';

        selectedTasks.forEach((task, index) => {
            const responseId = `examSectionResponse-${index}`;
            const countId = `examSectionWordCount-${index}`;
            const feedbackId = `examSectionFeedback-${index}`;
            const wordTarget = task.wordMin
                ? `${task.wordMax ? `Target ${task.wordMin}–${task.wordMax} words` : `At least ${task.wordMin} words`}`
                : 'Use the task instructions';
            html += `<section class="exam-task-card exam-writing-section-card"><h3>${escapeHtml(task.title)}</h3>`;
            if (task.durationMinutes != null) html += `<div class="exam-task-meta">Task pacing reference: ${escapeHtml(task.durationMinutes)} min within the shared section limit</div>`;
            html += `<p class="exam-task-instructions">${escapeHtml(task.instructions)}</p>`;
            html += `<div class="exam-task-prompt">${escapeHtml(task.prompt)}</div>`;
            html += `<label class="exam-task-label" for="${responseId}">Your practice response</label>`;
            html += `<textarea id="${responseId}" class="exam-task-response exam-writing-section-response" data-word-count-target="${countId}" data-word-count-hint="${escapeHtml(wordTarget)}" rows="7" maxlength="4000" placeholder="Rédigez votre réponse en français…"></textarea>`;
            html += `<div id="${countId}" class="exam-task-word-count">0 words · ${escapeHtml(wordTarget)}</div>`;
            html += `<button class="exam-task-submit" data-action="submit-writing-section-feedback" data-idx="${index}">Get language feedback · not a task score</button>`;
            html += `<div id="${feedbackId}" class="exam-task-feedback" aria-live="polite"></div>`;
            if (Array.isArray(task.rubric) && task.rubric.length) {
                html += '<details class="exam-task-rubric"><summary>Unofficial practice criteria</summary><p>For self-review only; not an official rubric or score.</p><ul>';
                for (const criterion of task.rubric) html += `<li>${escapeHtml(criterion)}</li>`;
                html += '</ul></details>';
            }
            if (Array.isArray(task.selfCheck) && task.selfCheck.length) {
                html += '<div class="exam-task-selfcheck"><strong>Self-check</strong>';
                for (const item of task.selfCheck) html += `<label><input type="checkbox"> <span>${escapeHtml(item)}</span></label>`;
                html += '</div>';
            }
            html += '</section>';
        });
        html += `<button class="exam-task-back" data-action="start-mock-test" data-type="${escapeHtml(normalizedType)}">Back to ${escapeHtml(testName)} practice</button>`;
        getToolContent().innerHTML = html;

        examWritingSectionState.timer = setInterval(() => {
            if (examWritingSectionState.phase !== 'taking') return;
            examWritingSectionState.timeLeft = Math.max(0, examWritingSectionState.timeLeft - 1);
            const timer = document.getElementById('examWritingSectionTimer');
            if (timer) timer.textContent = formatTime(examWritingSectionState.timeLeft);
            if (examWritingSectionState.timeLeft === 0) window.finishExamWritingSection(true);
        }, 1000);
    } catch (error) {
        examWritingSectionState = { timer: null, timeLeft: 0, phase: 'idle' };
        getToolContent().innerHTML = '<div class="tool-header"><h2>Writing section</h2></div><p class="exam-speaking-note">Could not load the full writing rehearsal. Return to the practice menu and try again.</p>';
    } finally {
        if (triggerButton) triggerButton.disabled = false;
    }
};

window.finishExamWritingSection = function(timeExpired = false) {
    if (examWritingSectionState.timer) clearInterval(examWritingSectionState.timer);
    examWritingSectionState.timer = null;
    if (examWritingSectionState.phase !== 'taking') return;
    examWritingSectionState.phase = timeExpired ? 'complete' : 'finished';
    if (timeExpired) examWritingSectionState.timeLeft = 0;
    const status = document.getElementById('examWritingSectionStatus');
    if (status) status.textContent = timeExpired
        ? 'Time is up. Review your responses and self-checks; no task score was generated.'
        : 'Rehearsal finished. Review your responses and self-checks; no task score was generated.';
    document.querySelectorAll('.exam-writing-section-response').forEach(textarea => { textarea.readOnly = true; });
    const timer = document.getElementById('examWritingSectionTimer');
    if (timer && timeExpired) timer.textContent = '00:00';
    const button = document.querySelector('[data-action="finish-writing-section"]');
    if (button) {
        button.disabled = true;
        button.textContent = timeExpired ? 'Time complete' : 'Rehearsal finished';
    }
};

window.submitExamWritingSectionFeedback = async function(index) {
    const response = document.getElementById(`examSectionResponse-${index}`);
    const feedback = document.getElementById(`examSectionFeedback-${index}`);
    if (!response || !feedback || !response.value.trim()) {
        showToast('Write a response before requesting language feedback.', { kind: 'error' });
        return;
    }
    const submitButton = document.querySelector(`[data-action="submit-writing-section-feedback"][data-idx="${index}"]`);
    if (submitButton) {
        submitButton.disabled = true;
        submitButton.textContent = 'Getting language feedback…';
    }
    feedback.innerHTML = spinnerHTML('Getting language feedback...', false);
    try {
        const result = await apiFetch('/api/writing/correct', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: response.value })
        });
        const data = await result.json();
        if (!result.ok) throw new Error(data.detail || 'Language feedback is unavailable.');
        const safeText = escapeHtml(data.response || 'No feedback was returned.').replace(/\n/g, '<br>');
        feedback.innerHTML = `<div class="exam-task-feedback-note">Language feedback only — it does not score this task or predict TEF/TCF results.</div><div>${safeText}</div>`;
    } catch (error) {
        feedback.textContent = error.message || 'Language feedback is unavailable. Please try again.';
    } finally {
        if (submitButton) {
            submitButton.disabled = false;
            submitButton.textContent = 'Get language feedback · not a task score';
        }
    }
};

window.startExamTaskTimer = function(button) {
    if (examTaskState.timer) clearInterval(examTaskState.timer);
    const timerEl = document.getElementById('examTaskTimer');
    let seconds = Math.max(1, parseInt(button.dataset.seconds || '60', 10));
    button.disabled = true;
    button.textContent = 'Practice in progress…';
    const update = () => {
        if (!timerEl) {
            clearInterval(examTaskState.timer);
            examTaskState.timer = null;
            return;
        }
        timerEl.textContent = formatTime(seconds);
        if (seconds <= 0) {
            clearInterval(examTaskState.timer);
            examTaskState.timer = null;
            button.textContent = 'Time complete';
            const note = document.createElement('p');
            note.className = 'exam-speaking-note';
            note.textContent = 'Time is up. Review your response and self-check; no task score was generated.';
            button.parentElement?.after(note);
            return;
        }
        seconds -= 1;
    };
    update();
    examTaskState.timer = setInterval(update, 1000);
};

window.submitExamWritingTask = async function() {
    const response = document.getElementById('examTaskResponse');
    const feedback = document.getElementById('examTaskFeedback');
    if (!response || !feedback || !response.value.trim()) {
        showToast('Write a response before requesting language feedback.', { kind: 'error' });
        return;
    }
    const submitButton = document.querySelector('[data-action="submit-writing-task"]');
    if (submitButton) {
        submitButton.disabled = true;
        submitButton.textContent = 'Getting language feedback…';
    }
    feedback.innerHTML = spinnerHTML('Getting language feedback...', false);
    try {
        const r = await apiFetch('/api/writing/correct', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: response.value })
        });
        const data = await r.json();
        if (!r.ok) throw new Error(data.detail || 'Language feedback is unavailable.');
        const safeText = escapeHtml(data.response || 'No feedback was returned.').replace(/\n/g, '<br>');
        feedback.innerHTML = `<div class="exam-task-feedback-note">Language feedback only — it does not score this task or predict TEF/TCF results.</div><div>${safeText}</div>`;
    } catch(e) {
        feedback.textContent = e.message || 'Language feedback is unavailable. Please try again.';
    } finally {
        if (submitButton) {
            submitButton.disabled = false;
            submitButton.textContent = 'Get language feedback · not a task score';
        }
    }
};

window.startExamSection = async function(testType, sectionId, setNum) {
    stopExamWritingSectionTimer();
    getToolContent().innerHTML = spinnerHTML('Loading questions...', false);
    try {
        const r = await apiFetch(`/api/exam/questions/${testType}/${sectionId}/${setNum}`);
        const data = await r.json();
        
        if (!data.questions || data.questions.length === 0) {
            getToolContent().innerHTML = `<div class="tool-header"><h2>${alloIcon('doc', 'tool-icon')} Exam</h2></div><p style="color:var(--muted-foreground);text-align:center;padding:2rem">${data.message || 'No questions available for this set.'}</p>`;
            return;
        }
        
        examState = {
            testType, sectionId, setNum, questions: data.questions, answers: {}, timer: null,
            timeLeft: 0, startTime: Date.now(), phase: 'taking', paused: false,
            currentIdx: 0, fullLengthSimulation: Boolean(data.fullLengthSimulation),
            reusesShortPracticeItems: Boolean(data.reusesShortPracticeItems),
            singlePlayAudio: Boolean(data.singlePlayAudio), playedAudioIds: new Set()
        };
        
        const examR = await apiFetch(`/api/exam/sets/${testType}`);
        const exam = await examR.json();
        const section = exam.sections?.[sectionId];
        const durationMinutes = Number(data.timeLimitMinutes ?? section?.durationMinutes ?? 15);
        examState.timeLeft = Math.max(1, Math.round(durationMinutes * 60));
        examState.startTime = Date.now();
        
        renderExamQuestion(0);
        startExamTimer();
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('doc', 'tool-icon') + ' Exam</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Error loading questions.</p>';
    }
};

function renderExamQuestion(idx) {
    if (idx >= examState.questions.length) {
        submitExam();
        return;
    }
    
    const q = examState.questions[idx];
    const total = examState.questions.length;
    
    let html = `<div class="exam-container" id="examContainer">`;
    
    examState.currentIdx = idx;
    if (examState.fullLengthSimulation) {
        html += '<div class="exam-practice-notice">Timed full-length rehearsal · Allo-authored item order, not an official exam form. There is no in-test pause button; leaving ends the attempt, and answers are not saved.</div>';
        if (examState.reusesShortPracticeItems) html += '<div class="exam-set-note">This rehearsal reuses questions from the short skill drills; accuracy is not a fresh-item result.</div>';
        if (examState.singlePlayAudio) html += '<div class="exam-set-note">The audio button is limited to one play per question, like the provider format. This is generated practice audio, not official test audio.</div>';
    }

    // Header with timer and progress
    html += `<div class="exam-toolbar">`;
    html += `<div style="display:flex;align-items:center;gap:0.75rem">`;
    html += `<div class="test-timer" id="examTimer">${alloIcon('timer')} ${formatTime(examState.timeLeft)}</div>`;
    if (!examState.fullLengthSimulation) html += `<button class="exam-nav-btn" id="examPauseBtn" data-action="toggle-exam-pause" title="Pause/resume test">${examState.paused ? '▶️ Resume' : '⏸️ Pause'}</button>`;
    html += `</div>`;
    html += `<div style="font-size:0.85rem;color:var(--muted-foreground)">Question ${idx+1} of ${total}</div>`;
    html += '</div>';
    
    // Question navigation
    html += '<div class="exam-nav">';
    examState.questions.forEach((eq, i) => {
        const answered = examState.answers[eq.id] !== undefined;
        const current = i === idx;
        html += `<button class="exam-nav-btn ${current ? 'current' : ''} ${answered ? 'answered' : ''}" data-action="go-exam-question" data-idx="${i}">${i+1}</button>`;
    });
    html += '</div>';
    
    // Question content
    html += `<div class="test-question" id="examQuestion">`;
    html += `<div class="test-question-num">${idx + 1}</div>`;
    html += `<div class="test-question-content">`;
    if (q.audioText) {
        const alreadyPlayed = examState.singlePlayAudio && examState.playedAudioIds?.has(q.id);
        const audioLabel = alreadyPlayed
            ? alloIcon('speaker') + ' Generated practice audio already played'
            : (examState.singlePlayAudio ? alloIcon('speaker') + ' Play generated practice audio once' : alloIcon('speaker') + ' Play generated practice audio');
        html += `<button class="btn-speak" data-action="play-exam-audio" data-qid="${escapeHtml(q.id)}" data-single-play="${examState.singlePlayAudio}" data-text="${escapeHtml(q.audioText)}"${alreadyPlayed ? ' disabled' : ''}>${audioLabel}</button>`;
    }
    html += `<p class="test-question-prompt">${escapeHtml(q.prompt || '')}</p>`;
    html += '<div class="quiz-options">';
    q.options.forEach((o, j) => {
        const selected = examState.answers[q.id] === j;
        html += `<button class="quiz-option ${selected ? 'selected' : ''}" data-action="select-exam-answer" data-qid="${escapeHtml(q.id)}" data-idx="${j}">${String.fromCharCode(65+j)}. ${escapeHtml(o)}</button>`;
    });
    html += '</div></div></div>';
    
    // Navigation buttons
    html += '<div class="exam-nav-buttons">';
    if (idx > 0) html += `<button class="exam-nav-btn prev" data-action="go-exam-question" data-idx="${idx-1}">← Previous</button>`;
    if (idx < total - 1) {
        html += `<button class="exam-nav-btn next" data-action="go-exam-question" data-idx="${idx+1}">Next →</button>`;
    } else {
        html += `<button class="exam-nav-btn submit" data-action="submit-exam">Submit Test</button>`;
    }
    html += '</div>';
    
    html += '</div>';
    
    const container = document.getElementById('examContainer');
    if (container) {
        container.outerHTML = html;
    } else {
        getToolContent().innerHTML = `<div class="tool-header"><h2>${alloIcon('doc', 'tool-icon')} Exam</h2></div>` + html;
    }
}

function startExamTimer() {
    if (examState.paused) return;
    if (examState.timer) clearInterval(examState.timer);
    // Count against wall-clock time so backgrounded tabs cannot under-count.
    examState.lastTick = Date.now();
    examState.timer = setInterval(() => {
        const now = Date.now();
        if (examState.paused) {
            examState.lastTick = now;
            return;
        }
        const elapsed = Math.floor((now - examState.lastTick) / 1000);
        examState.lastTick = now;
        if (elapsed <= 0) return;
        examState.timeLeft = Math.max(0, examState.timeLeft - elapsed);
        const timerEl = document.getElementById('examTimer');
        if (timerEl) timerEl.innerHTML = alloIcon('timer', 'inline-ico') + ' ' + formatTime(examState.timeLeft);
        if (examState.timeLeft <= 0) {
            clearInterval(examState.timer);
            submitExam();
        }
    }, 250);
}

function stopExamTimer() {
    if (examState.timer) {
        clearInterval(examState.timer);
        examState.timer = null;
    }
}

window.toggleExamPause = function() {
    if (examState.paused) {
        resumeExam();
    } else {
        pauseExam();
    }
};

function pauseExam() {
    if (examState.phase !== 'taking' || examState.paused) return;
    examState.paused = true;
    stopExamTimer();

    const container = document.getElementById('examContainer');
    if (!container) return;

    let overlay = document.getElementById('examPausedOverlay');
    if (!overlay) {
        overlay = document.createElement('div');
        overlay.id = 'examPausedOverlay';
        overlay.className = 'exam-paused-overlay';
        overlay.innerHTML = `
            <div class="exam-paused-card">
                <div style="font-size:2rem;margin-bottom:0.5rem">⏸️</div>
                <div style="font-size:1.1rem;font-weight:600;margin-bottom:0.25rem">Test Paused</div>
                <div style="font-size:0.85rem;color:var(--muted-foreground);margin-bottom:1rem">Your in-session answers remain here. Submit the set to save a practice result.</div>
                <button class="exam-nav-btn" data-action="resume-exam" style="font-size:1rem;padding:0.6rem 1.25rem">▶️ Resume Test</button>
            </div>
        `;
        container.appendChild(overlay);
    } else {
        overlay.style.display = 'flex';
    }

    const pauseBtn = document.getElementById('examPauseBtn');
    if (pauseBtn) pauseBtn.textContent = '▶️ Resume';
}

window.resumeExam = function() {
    if (examState.phase !== 'taking' || !examState.paused) return;
    examState.paused = false;

    const overlay = document.getElementById('examPausedOverlay');
    if (overlay) overlay.style.display = 'none';

    const pauseBtn = document.getElementById('examPauseBtn');
    if (pauseBtn) pauseBtn.textContent = '⏸️ Pause';

    startExamTimer();
};

window.selectExamAnswer = function(qid, idx, btn) {
    examState.answers[qid] = idx;
    const q = btn.closest('.test-question');
    q.querySelectorAll('.quiz-option').forEach(o => o.classList.remove('selected'));
    btn.classList.add('selected');
};

window.goToExamQuestion = function(idx) {
    renderExamQuestion(idx);
};

async function submitExam() {
    if (examState.timer) clearInterval(examState.timer);
    
    const durationSec = Math.round((Date.now() - examState.startTime) / 1000);
    
    try {
        getToolContent().innerHTML = spinnerHTML('Grading your test...', false);
        const r = await apiFetch(`/api/exam/submit/${examState.testType}/${examState.sectionId}/${examState.setNum}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ answers: examState.answers, duration_sec: durationSec })
        });
        const result = await r.json();
        
        renderExamResults(result);
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('doc', 'tool-icon') + ' Exam Results</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Error submitting test.</p>';
    }
}

function renderExamResults(result) {
    let html = `<div class="tool-header"><h2>${alloIcon('doc', 'tool-icon')} Exam Results</h2></div>`;
    
    html += `<div class="test-results-header">`;
    html += `<div class="test-score-ring">`;
    html += `<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="45" fill="none" stroke="#e5e7eb" stroke-width="8"/><circle cx="50" cy="50" r="45" fill="none" stroke="${result.score >= 60 ? 'var(--correct)' : 'var(--incorrect)'}" stroke-width="8" stroke-dasharray="${result.score * 2.83} 283" transform="rotate(-90 50 50)"/></svg>`;
    html += `<div class="test-score-value">${result.score}%</div>`;
    html += '</div>';
    html += `<div class="test-score-details">`;
    if (result.fullLengthSimulation) html += '<div class="exam-practice-notice">Full-length timing rehearsal using items also available in short drills; this is not a fresh mock.</div>';
    html += `<div class="session-feedback ${result.score >= 60 ? 'good' : 'bad'}">${alloIcon(result.score >= 60 ? 'star' : 'repeat', 'feedback-icon')} <strong>${result.correct}/${result.total} correct</strong></div>`;
    html += `<div>${alloIcon('timer')} Time: ${formatTime(result.durationSec)}</div>`;
    html += `<div class="exam-practice-notice">${escapeHtml(result.scoreNote || 'Practice-item accuracy only; not an official exam score or level estimate.')}</div>`;
    html += '</div></div>';
    
    html += '<div style="margin-top:1rem"><div style="font-weight:600;margin-bottom:0.5rem">' + alloIcon('doc') + ' Question Review</div>';
    result.details.forEach((d, i) => {
        html += `<div class="test-review-item ${d.correct ? 'correct' : 'incorrect'}">`;
        html += `<div class="test-review-num">${i+1} ${d.correct ? alloIcon('star', 'feedback-icon') : alloIcon('repeat', 'feedback-icon')}</div>`;
        html += `<div style="flex:1"><div style="font-size:0.85rem">${escapeHtml(d.prompt || 'Question ' + (i+1))}</div>`;
        if (!d.correct && d.explanation) {
            html += `<div style="font-size:0.8rem;color:var(--correct);margin-top:0.25rem">${escapeHtml(d.explanation)}</div>`;
        }
        html += '</div></div>';
    });
    html += '</div>';
    
    html += '<div style="display:flex;gap:0.5rem;margin-top:1rem">';
    html += `<button class="exercise-submit" data-action="start-mock-test" data-type="${escapeHtml(result.testType)}" style="flex:1">Try Another Set</button>`;
    html += `<button class="exam-nav-btn" data-action="show-test-stats" style="flex:1">View History</button>`;
    html += '</div>';
    
    getToolContent().innerHTML = html;
}

const SPEAKING_PROMPTS = [
    "Bonjour ! Comment t'appelles-tu ?",
    "D'où viens-tu ?",
    "Qu'est-ce que tu aimes faire le week-end ?",
    "Commande un café au lait dans un café.",
    "Explique pourquoi tu apprends le français."
];

window.showRewards = async function() {
    showSectionLoader('Pip is counting your stars…');
    try {
        showToolView('Rewards & streaks', spinnerHTML('Loading your rewards...', false), { icon: 'medal' });
        const [r, referralResponse] = await Promise.all([
            apiFetch('/api/rewards/summary'),
            apiFetch('/api/referrals/me').catch(() => null),
        ]);
        const data = await r.json();
        const referral = referralResponse ? await referralResponse.json().catch(() => ({})) : {};
        const earned = new Set(data.badges || []);
        let html = '<div class="rewards-view">';
        html += '<div class="reward-stats">';
        html += `<div class="reward-stat"><strong>${escapeHtml(data.total_xp)}</strong><span>Total XP</span></div>`;
        html += `<div class="reward-stat"><strong>${escapeHtml(data.streak)}</strong><span>Day streak</span></div>`;
        html += `<div class="reward-stat"><strong>${escapeHtml(data.best_streak)}</strong><span>Best streak</span></div>`;
        html += `<div class="reward-stat"><strong>${escapeHtml(data.freezes)}</strong><span>Streak freezes</span></div>`;
        html += '</div>';
        html += `<p class="reward-note">Daily XP: ${escapeHtml(data.today_xp)} / ${escapeHtml(data.dailyCap)}. XP reflects learning actions; it is not a score or a CEFR/NCLC level.</p>`;
        html += '<h3>Badges</h3><div class="badge-grid">';
        for (const badge of data.badgeDefinitions || []) {
            const has = earned.has(badge.id);
            html += `<div class="reward-badge ${has ? 'earned' : 'locked'}"><span class="badge-icon">${alloIcon(has ? 'medal' : 'lock')}</span><div><strong>${escapeHtml(badge.id.replaceAll('_', ' '))}</strong><small>${escapeHtml(badge.description)}</small></div></div>`;
        }
        html += '</div>';
        html += '<h3>Recent activity</h3><ul class="reward-ledger">';
        for (const item of (data.ledger || []).slice(0, 10)) {
            html += `<li><span>${escapeHtml(item.reason.replaceAll('_', ' '))}</span><strong>+${escapeHtml(item.delta)} XP</strong></li>`;
        }
        if (!(data.ledger || []).length) html += '<li class="reward-empty"><img class="reward-empty-mascot" src="/static/mascot.svg" alt="" aria-hidden="true"><p>Every lesson moves your path forward. Begin with one short mission.</p><p>No activity yet — send your first message!</p><button class="btn btn-primary" data-action="learn-go-path">Start your first lesson</button></li>';
        html += '</ul></div>';
        if (referral.code) {
            html += `<section class="reward-ref"><h3>Refer a friend</h3><p class="session-text">${escapeHtml(referral.referredCount || 0)} learners joined with your link. A friend completing their first lesson earns you a bonus.</p>
                <div class="reward-ref-row"><code>${escapeHtml(referral.code)}</code><button class="button button-quiet" data-action="copy-referral" data-link="${escapeHtml(referral.link || '')}">Copy invite link</button></div></section>`;
        }
        getToolContent().innerHTML = html;
    } catch (e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('medal', 'tool-icon') + ' Rewards</h2></div><p>Could not load rewards. Please try again.</p>';
    } finally {
        setTimeout(hideSectionLoader, 180);
    }
};

window.startSpeakingPractice = function() {
    const supported = Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
    showToolView('Speaking practice', `
        <div class="speaking-card">
            <div class="exam-practice-notice">Browser speech recognition may send your audio to your browser vendor. You can always type instead. Nothing is recorded or stored by Allo.</div>
            <p>Choose a prompt, tap <strong>Speak</strong>, and say your answer in French. Read or edit the transcript before sending it to your tutor.</p>
            <div class="speaking-prompts">${SPEAKING_PROMPTS.map((p, i) => `<button class="speaking-prompt" data-action="speaking-prompt" data-text="${escapeHtml(p)}">${String(i + 1).padStart(2, '0')} · ${escapeHtml(p)}</button>`).join('')}</div>
            <button class="btn-primary" data-action="speaking-listen" ${supported ? '' : 'disabled title="Speech recognition is not supported in this browser"'}>' + alloIcon('mic') + ' Speak your answer</button>
            <label class="speaking-label" for="speakingText">Your answer (edit before sending)</label>
            <textarea id="speakingText" class="speaking-textarea" rows="4" aria-label="Your spoken answer as text" placeholder="Your words appear here…"></textarea>
            <button class="btn-primary" data-action="speaking-send">Send to tutor →</button>
            <div id="speakingReply" class="speaking-reply" aria-live="polite"></div>
        </div>`);
};

window.startSpeakingListen = function(button) {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SR) { showToast('Speech recognition is not supported in this browser. Type your answer instead.'); return; }
    if (speakingRecognition) { speakingRecognition.stop(); return; }
    const field = document.getElementById('speakingText');
    try {
        speakingRecognition = new SR();
        speakingRecognition.lang = 'fr-FR';
        speakingRecognition.continuous = false;
        speakingRecognition.interimResults = true;
        speakingRecognition.onstart = () => { button.innerHTML = alloIcon('mic', 'inline-ico') + ' Listening… tap to stop'; };
        speakingRecognition.onresult = (event) => {
            if (field) field.value = Array.from(event.results).map(r => r[0].transcript).join('');
        };
        const finish = () => {
            button.innerHTML = alloIcon('mic', 'inline-ico') + ' Speak your answer';
            speakingRecognition = null;
        };
        speakingRecognition.onend = finish;
        speakingRecognition.onerror = (event) => {
            finish();
            if (event.error !== 'aborted') showToast(voiceErrorMessage(event.error), { timeout: 7000 });
        };
        speakingRecognition.start();
    } catch (e) {
        speakingRecognition = null;
        showToast('Could not start the microphone. Type your answer instead.');
    }
};

window.sendSpeakingAnswer = async function() {
    const field = document.getElementById('speakingText');
    const reply = document.getElementById('speakingReply');
    const text = (field && field.value || '').trim();
    if (!text) { showToast('Say or type an answer first.'); return; }
    if (reply) reply.textContent = 'Your tutor is listening…';
    try {
        if (!currentConvId) await createConversation();
        const r = await apiFetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: text, conv_id: currentConvId, level: currentLevel, mode: 'conversation' })
        });
        const data = await r.json();
        if (!r.ok) throw new Error(data.detail || 'Chat failed');
        if (reply) reply.innerHTML = parseMarkdown(data.response);
        speakText(data.response);
    } catch (e) {
        if (reply) reply.textContent = 'Could not reach your tutor. Please try again.';
    }
};

window.showExamFormats = async function() {
    showSectionLoader('Pip is checking the exam formats…');
    try {
        showToolView('Exam formats & levels', spinnerHTML('Loading exam formats...', false), { icon: 'book' });
        const r = await apiFetch('/api/exam/formats');
        const data = await r.json();
        let html = '<div class="exam-formats">';
        html += `<div class="exam-practice-notice">${escapeHtml(data.notice)}</div>`;
        for (const format of Object.values(data.formats)) {
            html += '<section class="format-card">';
            html += `<h3>${escapeHtml(format.name)}</h3>`;
            html += `<p class="format-meta">${escapeHtml(format.administeredBy)} · ${format.totalMinutes} min · verified ${escapeHtml(format.verifiedOn)}</p>`;
            html += '<div class="format-sections">';
            for (const s of format.sections) {
                html += `<div class="format-section"><strong>${escapeHtml(s.name)}</strong> · ${escapeHtml(s.nameFr)} · ${escapeHtml(s.minutes)} min`;
                if (s.questionCount) html += ` · ${escapeHtml(s.questionCount)} questions`;
                if (s.note) html += `<div class="format-note">${escapeHtml(s.note)}</div>`;
                for (const task of s.tasks || []) html += `<div class="format-task">${escapeHtml(task)}</div>`;
                html += '</div>';
            }
            html += '</div>';
            html += `<p class="format-scale">${escapeHtml(format.scoreScaleNote)}</p>`;
            html += '<table class="format-bands"><thead><tr><th>NCLC</th><th>Listening</th><th>Reading</th><th>Speaking</th><th>Writing</th></tr></thead><tbody>';
            for (const b of format.scoreBands) {
                html += `<tr><td>${escapeHtml(b.nclc)}</td><td>${escapeHtml(b.listening)}</td><td>${escapeHtml(b.reading)}</td><td>${escapeHtml(b.speaking)}</td><td>${escapeHtml(b.writing)}</td></tr>`;
            }
            html += '</tbody></table>';
            html += `<p class="format-notice">${escapeHtml(format.practiceNotice)}</p>`;
            html += '</section>';
        }
        html += '</div>';
        getToolContent().innerHTML = html;
    } catch (e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('book', 'tool-icon') + ' Exam formats</h2></div><p>Could not load exam formats. Please try again.</p>';
    } finally {
        setTimeout(hideSectionLoader, 180);
    }
};

window.showTestStats = async function() {
    showToolView('Test History', spinnerHTML('Loading test history...', false), { icon: 'chart' });
    try {
        const [tefStats, tcfStats] = await Promise.all([
            apiFetch('/api/exam/stats/TEF').then(r => r.json()),
            apiFetch('/api/exam/stats/TCF').then(r => r.json()),
        ]);
        
        let html = '<div class="tool-header"><h2>' + alloIcon('chart', 'tool-icon') + ' Test History</h2></div><div class="test-stats">';
        html += '<div class="quiz-title">' + alloIcon('chart') + ' Practice Accuracy</div>';
        html += '<div class="exam-practice-notice">Percentages summarize only the Allo practice items completed. They are not official TEF/TCF scores or CEFR/NCLC level estimates.</div>';
        
        for (const [type, stats] of [['TEF', tefStats], ['TCF', tcfStats]]) {
            if (stats.total === 0) continue;
            html += `<div style="margin:1rem 0;padding:1rem;background:rgba(0,0,0,0.02);border-radius:8px">`;
            const testName = type === 'TEF' ? 'TEF Canada' : 'TCF Canada';
            html += `<div style="font-weight:600;font-size:1rem;margin-bottom:0.5rem">${testName} — ${stats.total} practice sets</div>`;
            html += `<div class="flashcard-stats">`;
            html += `<div class="flashcard-stat"><div class="flashcard-stat-value">${stats.avg_score}%</div><div class="flashcard-stat-label">Average practice accuracy</div></div>`;
            html += `<div class="flashcard-stat"><div class="flashcard-stat-value">${stats.best_score}%</div><div class="flashcard-stat-label">Best practice accuracy</div></div>`;
            html += '</div></div>';
        }
        
        if (tefStats.total === 0 && tcfStats.total === 0) {
            html += '<p style="color:var(--muted-foreground);text-align:center;padding:1rem">No test results yet. Take a practice test to see your stats!</p>';
        }
        
        html += '</div>';
        getToolContent().innerHTML = html;
    } catch(e) {
        getToolContent().innerHTML = '<div class="tool-header"><h2>' + alloIcon('chart', 'tool-icon') + ' Test History</h2></div><p style="color:var(--incorrect);text-align:center;padding:2rem">Error loading test stats.</p>';
    }
};

function formatTime(seconds) {
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${m}:${s.toString().padStart(2, '0')}`;
}

// ============================================================
// Phase 4: Collaboration — Comments, Share, Export
// ============================================================

// --- Comments ---
const commentsModal = document.getElementById('commentsModal');
const closeComments = document.getElementById('closeComments');
const commentInput = document.getElementById('commentInput');
const addCommentBtn = document.getElementById('addComment');
const commentsList = document.getElementById('commentsList');
const btnComments = document.getElementById('btnComments');

btnComments?.addEventListener('click', async () => {
    if (!currentConvId) {
        showToast('Start a conversation first.');
        return;
    }
    await loadComments();
    commentsModal.style.display = 'flex';
});

closeComments?.addEventListener('click', () => { commentsModal.style.display = 'none'; });
commentsModal?.addEventListener('click', (e) => { if (e.target === commentsModal) commentsModal.style.display = 'none'; });

addCommentBtn?.addEventListener('click', async () => {
    const msg = commentInput.value.trim();
    if (!msg || !currentConvId) return;
    
    try {
        await apiFetch('/api/comments', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ conv_id: currentConvId, message: msg })
        });
        commentInput.value = '';
        await loadComments();
    } catch (e) {
        console.error('Error adding comment:', e);
    }
});

commentInput?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') addCommentBtn?.click();
});

async function loadComments() {
    if (!currentConvId) return;
    try {
        const r = await apiFetch(`/api/comments/${currentConvId}`);
        const comments = await r.json();
        
        if (comments.length === 0) {
            commentsList.innerHTML = '<p class="no-comments">No notes yet. Add one below!</p>';
            return;
        }
        
        commentsList.innerHTML = comments.map(c => `
            <div class="comment-item">
                <div class="comment-header">
                    <span class="comment-author">${escapeHtml(c.author || 'You')}</span>
                    <span class="comment-time">${new Date(c.created_at * 1000).toLocaleString()}</span>
                    <button class="comment-delete" data-action="delete-comment" data-id="${escapeHtml(c.id)}">×</button>
                </div>
                <div class="comment-message">${escapeHtml(c.message)}</div>
            </div>
        `).join('');
    } catch (e) {
        console.error('Error loading comments:', e);
        commentsList.innerHTML = '<p class="no-comments">Error loading comments.</p>';
    }
}

window.deleteComment = async function(commentId) {
    if (!currentConvId || !await confirmDialog('Delete this comment?')) return;
    try {
        await apiFetch(`/api/comments/${currentConvId}/${commentId}`, { method: 'DELETE' });
        await loadComments();
    } catch (e) {
        console.error('Error deleting comment:', e);
    }
};

// --- Share ---
const shareModal = document.getElementById('shareModal');
const closeShare = document.getElementById('closeShare');
const btnShare = document.getElementById('btnShare');
const generateShareLink = document.getElementById('generateShareLink');
const shareLinkContainer = document.getElementById('shareLinkContainer');
const shareLinkInput = document.getElementById('shareLink');
const copyShareLink = document.getElementById('copyShareLink');
const sharedList = document.getElementById('sharedList');

btnShare?.addEventListener('click', async () => {
    if (!currentConvId) {
        showToast('Start a conversation first.');
        return;
    }
    shareLinkContainer.style.display = 'none';
    await loadSharedList();
    shareModal.style.display = 'flex';
});

closeShare?.addEventListener('click', () => { shareModal.style.display = 'none'; });
shareModal?.addEventListener('click', (e) => { if (e.target === shareModal) shareModal.style.display = 'none'; });

generateShareLink?.addEventListener('click', async () => {
    try {
        const r = await apiFetch('/api/share', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ conv_id: currentConvId })
        });
        const data = await r.json();
        shareLinkInput.value = `${window.location.origin}${data.url}`;
        shareLinkContainer.style.display = 'flex';
        addMessage(`Share link created! Anyone with this link can view this conversation.`, 'assistant');
        await loadSharedList();
    } catch (e) {
        console.error('Error creating share link:', e);
        addMessage('Error creating share link.', 'assistant');
    }
});

copyShareLink?.addEventListener('click', () => {
    shareLinkInput.select();
    navigator.clipboard.writeText(shareLinkInput.value).then(() => {
        copyShareLink.textContent = '✓ Copied!';
        setTimeout(() => { copyShareLink.textContent = 'Copy'; }, 2000);
    });
});

async function loadSharedList() {
    try {
        const r = await apiFetch('/api/shared');
        const shared = await r.json();
        
        if (shared.length === 0) {
            sharedList.innerHTML = '';
            return;
        }
        
        sharedList.innerHTML = `
            <h4 class="shared-list-title">Previously Shared</h4>
            ${shared.map(s => `
                <div class="shared-item">
                    <span class="shared-title">${escapeHtml(s.title)}</span>
                    <button class="shared-copy" data-action="copy-share-link" data-share-id="${escapeHtml(s.id)}">Copy Link</button>
                    <button class="shared-delete" data-action="delete-share" data-id="${escapeHtml(s.id)}">×</button>
                </div>
            `).join('')}
        `;
    } catch (e) {
        console.error('Error loading shared list:', e);
    }
}

window.deleteShare = async function(shareId) {
    if (!await confirmDialog('Delete this shared link?')) return;
    try {
        await apiFetch(`/api/share/${shareId}`, { method: 'DELETE' });
        await loadSharedList();
    } catch (e) {
        console.error('Error deleting share:', e);
    }
};

// --- Export ---
const exportModal = document.getElementById('exportModal');
const closeExport = document.getElementById('closeExport');
const btnExport = document.getElementById('btnExport');
const exportMarkdown = document.getElementById('exportMarkdown');
const exportJson = document.getElementById('exportJson');
const exportPreview = document.getElementById('exportPreview');
const exportPreviewText = document.getElementById('exportPreviewText');
const downloadExport = document.getElementById('downloadExport');

let currentExportData = null;
let currentExportFormat = 'markdown';

btnExport?.addEventListener('click', async () => {
    if (!currentConvId) {
        showToast('Start a conversation first.');
        return;
    }
    exportPreview.style.display = 'none';
    exportModal.style.display = 'flex';
});

closeExport?.addEventListener('click', () => { exportModal.style.display = 'none'; });
exportModal?.addEventListener('click', (e) => { if (e.target === exportModal) exportModal.style.display = 'none'; });

exportMarkdown?.addEventListener('click', async () => {
    await fetchExport('markdown');
});

exportJson?.addEventListener('click', async () => {
    await fetchExport('json');
});

async function fetchExport(format) {
    try {
        const r = await apiFetch('/api/export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ conv_id: currentConvId, format })
        });
        const data = await r.json();
        currentExportData = data;
        currentExportFormat = format;
        
        if (format === 'markdown') {
            exportPreviewText.value = data.content;
        } else {
            exportPreviewText.value = JSON.stringify(data, null, 2);
        }
        exportPreview.style.display = 'block';
        addMessage(`Export ready as ${format}. You can preview and download below.`, 'assistant');
    } catch (e) {
        console.error('Error exporting:', e);
        addMessage('Error exporting conversation.', 'assistant');
    }
}

downloadExport?.addEventListener('click', () => {
    if (!currentExportData) return;
    
    const blob = new Blob(
        [currentExportFormat === 'markdown' ? currentExportData.content : JSON.stringify(currentExportData, null, 2)],
        { type: currentExportFormat === 'markdown' ? 'text/markdown' : 'application/json' }
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${currentExportData.title || 'chat'}.${currentExportFormat === 'markdown' ? 'md' : 'json'}`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    
    addMessage('Download started!', 'assistant');
});
