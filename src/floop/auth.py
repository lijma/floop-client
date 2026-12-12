"""Browser authorization and credential storage for Floop Server."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import click
import keyring
from filelock import FileLock, Timeout
from keyring.errors import KeyringError

from floop.review import ReviewError


class AuthorizationError(ReviewError):
    """The Floop CLI authorization could not be established or used."""


class CredentialStoreError(AuthorizationError):
    """The system credential store is unavailable."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def open_without_redirect(request, *, timeout):
    return build_opener(NoRedirect()).open(request, timeout=timeout)


def authorization_origin(server_url: str) -> str:
    url = urlsplit(server_url)
    if not url.hostname or url.username is not None or url.path or url.query or url.fragment:
        raise AuthorizationError("Use a Floop server origin without a path, query, or credentials.")
    if url.scheme != "https" and (url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"}):
        raise AuthorizationError("Floop browser authorization requires HTTPS.")
    return f"{url.scheme}://{url.netloc.lower()}"


def _post(origin: str, endpoint: str, data: dict) -> dict:
    request = Request(
        f"{origin}/api/v1/auth/cli/{endpoint}", data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    try:
        try:
            with open_without_redirect(request, timeout=15) as response:
                result = json.load(response)
        except HTTPError as exc:
            if exc.code != 400:
                raise AuthorizationError(f"Floop authorization request failed (HTTP {exc.code}).") from exc
            result = json.load(exc)
    except (OSError, URLError, ValueError) as exc:
        raise AuthorizationError("Could not read the Floop authorization response.") from exc
    if not isinstance(result, dict):
        raise AuthorizationError("Invalid Floop authorization response.")
    return result


def _save_tokens(origin: str, tokens: dict) -> str:
    try:
        access = tokens["access_token"]
        refresh = tokens["refresh_token"]
        expires_in = tokens["expires_in"]
        if not isinstance(access, str) or not re.fullmatch(r"flc_[\w-]{43}", access, re.ASCII):
            raise ValueError
        if not isinstance(refresh, str) or not re.fullmatch(r"[\w-]{43}", refresh, re.ASCII):
            raise ValueError
        if type(expires_in) is not int or expires_in <= 0:
            raise ValueError
    except (KeyError, ValueError) as exc:
        raise AuthorizationError("Invalid Floop token response.") from exc
    keyring.set_password("floop-cli", origin, json.dumps({
        "access": access, "refresh": refresh, "expires_at": time.time() + expires_in,
    }))
    return access


def _credential_lock():
    directory = Path(click.get_app_dir("floop"))
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return FileLock(directory / "credentials.lock", timeout=20)


def authorize(server_url: str, show_request) -> None:
    origin = authorization_origin(server_url)
    try:
        keyring.get_password("floop-cli", origin)
        device = _post(origin, "device", {})
        try:
            path, user_code = device["verification_path"], device["user_code"]
            if not isinstance(path, str) or not re.fullmatch(r"/cli/authorize/[a-f0-9]{32}", path):
                raise ValueError
            if not isinstance(user_code, str) or not re.fullmatch(r"[A-F0-9]{4}-[A-F0-9]{4}", user_code):
                raise ValueError
            interval, lifetime = device["interval"], device["expires_in"]
            if type(interval) is not int or type(lifetime) is not int or not 1 <= interval < lifetime <= 900:
                raise ValueError
            device_code = device["device_code"]
            if not isinstance(device_code, str) or not re.fullmatch(r"[\w-]{43}", device_code, re.ASCII):
                raise ValueError
        except (KeyError, ValueError) as exc:
            raise AuthorizationError("Invalid Floop device authorization response.") from exc
        show_request(f"{origin}{path}", user_code)
        deadline = time.monotonic() + lifetime
        while time.monotonic() + interval < deadline:
            time.sleep(interval)
            tokens = _post(origin, "token", {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code", "device_code": device_code,
            })
            error = tokens.get("error")
            if error == "authorization_pending":
                continue
            if error == "slow_down":
                interval += 5
                continue
            if error == "access_denied":
                raise AuthorizationError("Floop authorization was denied.")
            if error == "expired_token":
                break
            if error:
                raise AuthorizationError("Floop authorization failed. Run 'floop login' to try again.")
            with _credential_lock():
                _save_tokens(origin, tokens)
            return
        raise AuthorizationError("Floop authorization expired. Run 'floop login' to try again.")
    except KeyringError as exc:
        raise CredentialStoreError("Floop login requires an available system credential store.") from exc
    except (OSError, Timeout) as exc:
        raise AuthorizationError("Could not lock the Floop credential store. Try again.") from exc


def get_access_token(server_url: str) -> str | None:
    origin = authorization_origin(server_url)
    try:
        with _credential_lock():
            stored = keyring.get_password("floop-cli", origin)
            if stored is None:
                return None
            try:
                tokens = json.loads(stored)
                if tokens["expires_at"] > time.time() + 30:
                    return tokens["access"]
                refresh = tokens["refresh"]
            except (TypeError, ValueError, KeyError) as exc:
                raise AuthorizationError("Invalid stored credentials. Run 'floop login' again.") from exc
            fresh = _post(origin, "token", {"grant_type": "refresh_token", "refresh_token": refresh})
            if fresh.get("error") == "invalid_grant":
                keyring.delete_password("floop-cli", origin)
                raise AuthorizationError("Floop authorization expired or was revoked. Run 'floop login' again.")
            return _save_tokens(origin, fresh)
    except KeyringError as exc:
        raise CredentialStoreError("Floop login requires an available system credential store.") from exc
    except (OSError, Timeout) as exc:
        raise AuthorizationError("Could not lock the Floop credential store. Try again.") from exc
