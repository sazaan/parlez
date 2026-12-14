"""TTS removal tests (Phase 4 / ALL-10 Task 4).

The uncontracted Google Translate ``translate_tts`` endpoint was removed:
voice output is browser speech synthesis (Web Speech API), so the server
must no longer expose /api/tts or allow connections to the Translate host.
"""
import pytest


def test_tts_endpoint_removed(client, auth_client):
    for c in (client, auth_client):
        response = c.post('/api/tts', json={'text': 'Bonjour', 'lang': 'fr'})
        assert response.status_code == 404


def test_csp_does_not_allow_translate_google_com(client):
    response = client.get('/login')
    policy = response.headers['content-security-policy']
    assert 'translate.google.com' not in policy


def test_audio_object_urls_allowed_without_relaxing_scripts(client):
    response = client.get('/login')
    policy = response.headers['content-security-policy']
    directives = dict(part.strip().split(' ', 1) for part in policy.split(';') if part.strip())
    assert directives['media-src'] == "'self' blob:"
    assert directives['script-src'] == "'self'"
