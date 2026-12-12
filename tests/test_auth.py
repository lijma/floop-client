import io
import json
from urllib.error import HTTPError, URLError

import pytest
from filelock import Timeout
from keyring.errors import NoKeyringError

from floop import auth


ORIGIN = "https://floop.test"
DEVICE = {
    "device_code": "d" * 43,
    "verification_path": "/cli/authorize/" + "a" * 32,
    "user_code": "ABCD-1234",
    "expires_in": 90,
    "interval": 5,
}
TOKENS = {"access_token": "flc_" + "a" * 43, "refresh_token": "r" * 43, "expires_in": 100}


@pytest.fixture
def credentials(monkeypatch, tmp_path):
    entries = {}
    monkeypatch.setattr(auth.click, "get_app_dir", lambda _: str(tmp_path / "floop"))
    monkeypatch.setattr(auth.keyring, "get_password", lambda service, origin: entries.get(origin))
    monkeypatch.setattr(auth.keyring, "set_password", lambda service, origin, value: entries.update({origin: value}))
    monkeypatch.setattr(auth.keyring, "delete_password", lambda service, origin: entries.pop(origin))
    monkeypatch.setattr(auth.time, "time", lambda: 100)
    clock = [0]
    monkeypatch.setattr(auth.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(auth.time, "sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    return entries, clock


def test_authorizes_and_refreshes_in_system_store(credentials, monkeypatch):
    entries, clock = credentials
    replies = iter([DEVICE, {"error": "authorization_pending"}, {"error": "slow_down"}, TOKENS])
    requests = []

    def server(origin, endpoint, data):
        requests.append((origin, endpoint, data))
        return next(replies)

    monkeypatch.setattr(auth, "_post", server)
    shown = []
    auth.authorize(ORIGIN, lambda *args: shown.append(args))
    assert shown == [(ORIGIN + DEVICE["verification_path"], DEVICE["user_code"])]
    assert clock[0] == 20
    assert requests[0] == (ORIGIN, "device", {})
    assert requests[1][2]["device_code"] == DEVICE["device_code"]
    assert auth.get_access_token(ORIGIN) == TOKENS["access_token"]
    assert auth.get_access_token("https://other.test") is None
    monkeypatch.setattr(auth.time, "time", lambda: 210)
    renewed = {**TOKENS, "access_token": "flc_" + "b" * 43, "refresh_token": "s" * 43}
    monkeypatch.setattr(auth, "_post", lambda origin, endpoint, data: renewed)
    assert auth.get_access_token(ORIGIN) == renewed["access_token"]
    assert json.loads(entries[ORIGIN])["refresh"] == renewed["refresh_token"]
    monkeypatch.setattr(auth.time, "time", lambda: 311)
    monkeypatch.setattr(auth, "_post", lambda *_: {"error": "invalid_grant"})
    with pytest.raises(auth.AuthorizationError, match="expired or was revoked"):
        auth.get_access_token(ORIGIN)
    assert entries == {}


@pytest.mark.parametrize("reply, lifetime, message", [
    ({"error": "access_denied"}, 90, "denied"),
    ({"error": "expired_token"}, 90, "expired"),
    ({"error": "other"}, 90, "failed"),
    ({"error": "authorization_pending"}, 9, "expired"),
])
def test_authorization_stops_without_saving_tokens(credentials, monkeypatch, reply, lifetime, message):
    monkeypatch.setattr(auth, "_post", lambda origin, endpoint, data: {**DEVICE, "expires_in": lifetime} if endpoint == "device" else reply)
    with pytest.raises(auth.AuthorizationError, match=message):
        auth.authorize(ORIGIN, lambda *_: None)


@pytest.mark.parametrize("bad", [
    {}, {"verification_path": "//example.org"}, {"verification_path": []},
    {"user_code": "abcd"}, {"user_code": 1}, {"interval": "5"}, {"expires_in": "90"}, {"expires_in": 2},
    {"device_code": "no"}, {"device_code": 0},
])
def test_rejects_bad_device_payload(credentials, monkeypatch, bad):
    monkeypatch.setattr(auth, "_post", lambda *_: {**DEVICE, **bad} if bad else {})
    with pytest.raises(auth.AuthorizationError, match="Invalid Floop device"):
        auth.authorize(ORIGIN, lambda *_: pytest.fail("must not show an invalid link"))


@pytest.mark.parametrize("bad", [
    {}, {"access_token": 9}, {"access_token": "bad"},
    {"refresh_token": 9}, {"refresh_token": "bad"}, {"expires_in": False}, {"expires_in": -1},
])
def test_rejects_bad_token_payload(credentials, bad):
    with pytest.raises(auth.AuthorizationError, match="Invalid Floop token"):
        auth._save_tokens(ORIGIN, {**TOKENS, **bad} if bad else {})


@pytest.mark.parametrize("url", ["https://", "https://u@floop.test", "https://floop.test/path", "https://floop.test?a=1", "https://floop.test#x"])
def test_rejects_urls_other_than_server_origins(url):
    with pytest.raises(auth.AuthorizationError, match="server origin"):
        auth.authorization_origin(url)


def test_requires_https_except_local_development():
    assert auth.authorization_origin("https://Floop.Test") == ORIGIN
    assert auth.authorization_origin("http://localhost:3000") == "http://localhost:3000"
    with pytest.raises(auth.AuthorizationError, match="requires HTTPS"):
        auth.authorization_origin("http://floop.test")
    with pytest.raises(auth.AuthorizationError, match="requires HTTPS"):
        auth.authorization_origin("ftp://floop.test")


def test_http_client_never_follows_redirects(monkeypatch):
    def open_request(request, timeout):
        assert request.full_url == f"{ORIGIN}/api/v1/auth/cli/device"
        assert request.get_method() == "POST"
        assert timeout == 15
        return io.BytesIO(b'{"ok": true}')

    class Opener:
        open = staticmethod(open_request)

    def build(handler):
        assert handler.redirect_request(None, None, 302, "", {}, "https://other.test") is None
        return Opener()

    monkeypatch.setattr(auth, "build_opener", build)
    assert auth._post(ORIGIN, "device", {}) == {"ok": True}


@pytest.mark.parametrize("response, message", [
    (io.BytesIO(b"[]"), "Invalid Floop authorization"),
    (io.BytesIO(b"{"), "Could not read"),
    (URLError("offline"), "Could not read"),
    (HTTPError(ORIGIN, 302, "redirect", {}, io.BytesIO()), "HTTP 302"),
])
def test_http_client_reports_invalid_or_failed_responses(monkeypatch, response, message):
    def open_request(*args, **kwargs):
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(auth, "open_without_redirect", open_request)
    with pytest.raises(auth.AuthorizationError, match=message):
        auth._post(ORIGIN, "device", {})


def test_http_client_reads_device_poll_errors(monkeypatch):
    def open_request(*args, **kwargs):
        raise HTTPError(ORIGIN, 400, "pending", {}, io.BytesIO(b'{"error":"authorization_pending"}'))

    monkeypatch.setattr(auth, "open_without_redirect", open_request)
    assert auth._post(ORIGIN, "token", {}) == {"error": "authorization_pending"}


def test_credential_store_errors(credentials, monkeypatch):
    def unavailable(*_):
        raise NoKeyringError

    monkeypatch.setattr(auth.keyring, "get_password", unavailable)
    with pytest.raises(auth.CredentialStoreError, match="system credential store"):
        auth.authorize(ORIGIN, lambda *_: None)
    with pytest.raises(auth.CredentialStoreError, match="system credential store"):
        auth.get_access_token(ORIGIN)


def test_cannot_read_or_lock_credentials(credentials, monkeypatch):
    entries, _ = credentials
    entries[ORIGIN] = "{}"
    with pytest.raises(auth.AuthorizationError, match="Invalid stored credentials"):
        auth.get_access_token(ORIGIN)

    def lock():
        raise Timeout("credentials.lock")

    replies = iter([DEVICE, TOKENS])
    monkeypatch.setattr(auth, "_post", lambda *_: next(replies))
    monkeypatch.setattr(auth, "_credential_lock", lock)
    with pytest.raises(auth.AuthorizationError, match="Could not lock"):
        auth.authorize(ORIGIN, lambda *_: None)
    with pytest.raises(auth.AuthorizationError, match="Could not lock"):
        auth.get_access_token(ORIGIN)
