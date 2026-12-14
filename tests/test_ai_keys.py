"""AI keys: sent to the provider in a header, never in a URL or a response; missing keys answer 503, never crash."""
import pytest

from conftest import MEMBER, SECRET_GEMINI, login


class FakeResponse:
    def __init__(self, status=500, text='upstream failure'):
        self.status_code = status
        self.text = text
        self.headers = {'Content-Type': 'text/plain'}

    def json(self):
        return {}


@pytest.fixture
def calls(monkeypatch):
    """Capture every outgoing provider request instead of sending it."""
    sent = []

    def fake_post(url, *args, **kwargs):
        sent.append({'url': url, 'headers': kwargs.get('headers') or {}})
        return FakeResponse()

    import api.ainpc_api
    import api.gemini_api
    monkeypatch.setattr(api.gemini_api.requests, 'post', fake_post)
    monkeypatch.setattr(api.ainpc_api.requests, 'post', fake_post)
    return sent


GEMINI_CALLS = (
    ('post', '/api/gemini', {'text': 'Some text'}),
    ('post', '/api/gemini/debug', {}),
    ('get', '/api/gemini/health', None),
    ('post', '/api/ainpc/prompt', {'prompt': 'Hello', 'session_id': 'key-test'}),
)


@pytest.mark.parametrize('method,url,body', GEMINI_CALLS)
def test_gemini_key_only_travels_in_a_header(app, calls, method, url, body):
    client = login(app, MEMBER)
    response = getattr(client, method)(url, json=body) if body is not None else getattr(client, method)(url)
    assert calls, f'{url} made no provider request'
    for call in calls:
        assert SECRET_GEMINI not in call['url']
        assert call['headers'].get('x-goog-api-key') == SECRET_GEMINI
    assert SECRET_GEMINI not in response.get_data(as_text=True)


@pytest.mark.parametrize('method,url,body', GEMINI_CALLS + (
    ('post', '/api/groq', {'prompt': 'Hello'}),
    ('post', '/api/groq/chat', {'messages': [{'role': 'user', 'content': 'Hello'}]}),
))
def test_missing_keys_answer_cleanly(app, calls, monkeypatch, method, url, body):
    monkeypatch.setitem(app.config, 'GEMINI_API_KEY', None)
    monkeypatch.setitem(app.config, 'GROQ_API_KEY', None)
    monkeypatch.delenv('GROQ_API_KEY', raising=False)
    client = login(app, MEMBER)
    response = getattr(client, method)(url, json=body) if body is not None else getattr(client, method)(url)
    assert response.status_code < 500 or response.status_code == 503, (url, response.status_code)
    assert response.is_json
    assert not [c for c in calls if 'googleapis' in c['url']], f'{url} called Gemini without a key'
