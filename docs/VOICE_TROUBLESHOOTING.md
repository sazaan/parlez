# Voice troubleshooting

Allo has two separate voice features:

- **Listen / speaker buttons:** use the browser's built-in speech synthesis
  (Web Speech API). No speech audio is requested from a server: the former
  `/api/tts` endpoint (an uncontracted Google Translate endpoint) was removed
  in Phase 4. Nothing is sent to a speech provider by Allo's backend.
- **Microphone button:** uses the browser's speech-recognition service to insert
  French dictation into the chat input. It is not a server-hosted recognition
  service, and availability depends on the browser/device.

Browser speech synthesis and recognition may pass the text or audio to the
browser vendor's online speech service (for example Chrome's network speech
engine). That is the browser platform's own behavior, outside Allo's control —
disclose it in the privacy notice.

## After deploying

Rebuild/recreate the app and reload the page:

```bash
docker compose up --build -d
docker compose logs --tail=100 chatbot
```

## Listen does not play

1. Check the device volume, output device, tab mute setting and the browser's
   sound/autoplay permissions. Click a Listen button explicitly.
2. Browser speech synthesis requires support and a usable voice for the
   language (French for most lesson audio). Install/enable French voices
   through your device settings if needed.
3. Clicking the same text again stops it, including while a voice is loading.
   Clicking a different text cancels the old playback.
4. If speech fails, the app shows a "Browser speech failed" toast with the
   likely cause (permissions, missing voice). No server log is involved.

## Microphone does nothing

1. **Use HTTPS.** `http://localhost:8000` on your own computer is a browser
   exception, but `http://SERVER_IP:8000` or an HTTP LAN address normally is not.
   Running Docker locally on a remote server does not make that server's IP
   “localhost” to your browser.
2. Allow microphone access for the site and in your operating system. Connect
   a microphone and verify it works elsewhere.
3. Try a browser with Web Speech recognition support (commonly Chrome/Edge).
   Availability still varies by platform and policy. Type instead if unsupported.
4. Browser recognition may require access to an online speech service. A network
   error can occur even when Allo itself is reachable.
5. If embedded in a preview/iframe, microphone access may also depend on the
   embedding platform's permissions. Try opening the app directly in a tab.

The UI now distinguishes insecure connections, permission denial, missing
microphones, no speech, and speech-service network errors instead of silently
resetting the button. Recognized French speech populates the message box; press
Send to submit it.

## Regression checks

```bash
node --check static/app.js
node --test tests/test_voice_frontend.cjs
JWT_SECRET=this-is-a-test-secret-that-is-32-chars-long \
NVIDIA_API_KEY=dummy python -m pytest tests/test_tts.py -q
```

`tests/test_tts.py` now asserts the removal: `/api/tts` must return 404 and the
Content Security Policy must not allow `translate.google.com`.
