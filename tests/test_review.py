import io
import json
import urllib.error
import zipfile

import pytest

from floop.project import create_project, create_version, ensure_workspace
from floop.review import (
    ReviewError,
    _extract_error_message,
    _request_json,
    absolute_server_url,
    create_review_archive,
    create_review_project,
    ensure_review_env_gitignored,
    get_review_comments,
    get_review_config,
    get_review_env,
    list_review_projects,
    list_review_versions,
    load_floop_config,
    load_floop_env,
    normalize_server_url,
    resolve_review_source,
    save_review_env,
    update_comment_status,
    upload_review,
    write_review_env_template,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
        self.closed = False

    def read(self):
        if isinstance(self.payload, bytes):
            return self.payload
        return json.dumps(self.payload).encode("utf-8")

    def close(self):
        self.closed = True


def test_review_does_not_redirect_or_retry_a_revoked_cli_token(monkeypatch):
    def rejected(request, timeout):
        assert request.get_header("Authorization") == "Bearer flc_token"
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, io.BytesIO())

    monkeypatch.setattr("floop.auth.open_without_redirect", rejected)
    with pytest.raises(ReviewError, match="floop login --server-url https://server"):
        list_review_projects(server_url="https://server", api_key="flc_token")
    with pytest.raises(ReviewError, match="floop login --server-url https://server"):
        upload_review(server_url="https://server", project_key="p", version_label="v1", archive_bytes=b"zip", api_key="flc_token")


def test_legacy_upload_response_without_close_and_non_object_version(monkeypatch):
    class Response:
        def read(self):
            return b'{"previewUrl":"/p/demo"}'

    result = upload_review(server_url="https://server", project_key="p", version_label="v1", archive_bytes=b"zip", api_key="key", opener=lambda *args, **kwargs: Response())
    assert result["previewUrl"] == "https://server/p/demo"
    monkeypatch.setattr("urllib.request.urlopen", lambda *args, **kwargs: FakeResponse({"items": [None]}))
    assert list_review_versions(server_url="https://server", project_key="p", api_key="key") == [None]


def test_review_env(tmp_path):
    ensure_workspace(tmp_path)
    assert load_floop_config(tmp_path) == {}
    assert get_review_config(tmp_path) is None
    (tmp_path / ".floop" / "config.json").write_text(
        json.dumps({"review": {"server_url": "https://legacy.example.com"}}),
        encoding="utf-8",
    )
    assert get_review_config(tmp_path) == "https://legacy.example.com"
    (tmp_path / ".floop" / "config.json").write_text("{", encoding="utf-8")
    with pytest.raises(ReviewError, match="Invalid .floop/config.json"):
        load_floop_config(tmp_path)
    (tmp_path / ".floop" / "config.json").unlink()

    write_review_env_template(tmp_path, server_url="https://example.com/")
    assert get_review_env(tmp_path) == ("https://example.com", None)
    assert "FLOOP_PROJECT_KEY" not in (tmp_path / ".floop" / "floop.env").read_text(encoding="utf-8")

    save_review_env(tmp_path, "https://example.com/", "secret")
    assert get_review_env(tmp_path) == ("https://example.com", "secret")
    ensure_review_env_gitignored(tmp_path)
    assert not (tmp_path / ".floop" / ".gitignore").exists()


def test_env_parsing_errors_and_quotes(tmp_path):
    assert load_floop_env(tmp_path) == {}
    ensure_workspace(tmp_path)
    env = tmp_path / ".floop" / "floop.env"
    env.write_text("FLOOP_SERVER_URL='https://example.com'\nFLOOP_API_KEY=\"k\"\n", encoding="utf-8")
    assert load_floop_env(tmp_path)["FLOOP_API_KEY"] == "k"

    env.write_text("BROKEN\n", encoding="utf-8")
    with pytest.raises(ReviewError, match="expected KEY=VALUE"):
        load_floop_env(tmp_path)

    env.write_text("=bad\n", encoding="utf-8")
    with pytest.raises(ReviewError, match="empty key"):
        load_floop_env(tmp_path)


def test_legacy_server_env(tmp_path):
    ensure_workspace(tmp_path)
    (tmp_path / ".floop" / "floop.env").write_text(
        "FLOOP_REVIEW_SERVER_URL=https://legacy.example.com\nFLOOP_API_KEY=k\n",
        encoding="utf-8",
    )
    assert get_review_env(tmp_path)[0] == "https://legacy.example.com"


def test_normalize_and_save_errors(tmp_path):
    assert normalize_server_url(" https://example.com/// ") == "https://example.com"
    for value in ["", "example.com", "ftp://example.com"]:
        with pytest.raises(ReviewError):
            normalize_server_url(value)

    with pytest.raises(ReviewError, match="floop init"):
        save_review_env(tmp_path, "https://example.com", "k")
    with pytest.raises(ReviewError, match="floop.env"):
        from floop.review import save_review_config

        save_review_config(tmp_path, "https://example.com")
    with pytest.raises(ReviewError, match="floop init"):
        write_review_env_template(tmp_path)

    ensure_workspace(tmp_path)
    with pytest.raises(ReviewError, match="API key"):
        save_review_env(tmp_path, "https://example.com", "")


def test_resolve_source_and_archive(tmp_path):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    version = create_version(tmp_path, "demo", "v1")
    (version.path / "index.html").write_text("<h1>Hello</h1>", encoding="utf-8")
    (version.path / ".DS_Store").write_text("skip", encoding="utf-8")

    assert resolve_review_source(tmp_path, "demo", "v1") == (version.path, "v1")
    archive_bytes = create_review_archive(version.path)
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        assert "index.html" in archive.namelist()
        assert ".DS_Store" not in archive.namelist()
        assert "floop.version.json" not in archive.namelist()

    with pytest.raises(ReviewError, match="not found"):
        resolve_review_source(tmp_path, "demo", "missing")
    with pytest.raises(ReviewError, match="not found"):
        create_review_archive(tmp_path / "missing")

    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ReviewError, match="empty"):
        create_review_archive(empty)
    (empty / "readme.txt").write_text("no html", encoding="utf-8")
    with pytest.raises(ReviewError, match="no HTML"):
        create_review_archive(empty)


def test_server_request_helpers():
    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        return FakeResponse({"projects": [{"id": "p1"}, "bad"]})

    assert list_review_projects(server_url="https://server", api_key="key", opener=opener) == [{"id": "p1"}]
    assert calls[0][0].headers["Authorization"] == "Bearer key"

    def invalid_projects(_request, timeout):
        return FakeResponse({"projects": "bad"})

    with pytest.raises(ReviewError, match="invalid projects"):
        list_review_projects(server_url="https://server", api_key="key", opener=invalid_projects)

    def created_project(request, timeout):
        assert json.loads(request.data.decode("utf-8"))["slug"] == "slug"
        return FakeResponse({"project": {"id": "new", "name": "New"}})

    assert create_review_project(server_url="https://server", api_key="key", name="New", slug="slug", opener=created_project)["id"] == "new"
    with pytest.raises(ReviewError, match="empty"):
        create_review_project(server_url="https://server", api_key="key", name=" ")

    def bad_created(_request, timeout):
        return FakeResponse({"project": {}})

    with pytest.raises(ReviewError, match="invalid created"):
        create_review_project(server_url="https://server", api_key="key", name="New", opener=bad_created)


def test_upload_versions_comments_and_status(monkeypatch):
    def upload_opener(request, timeout):
        body = request.data.decode("latin1")
        assert "versionLabel" in body
        assert "demo.zip" in body
        return FakeResponse({"shareUrl": "/share/1", "previewUrl": "/preview/1", "versionId": "v_server"})

    result = upload_review(
        server_url="https://server/",
        project_key="project 1",
        api_key="key",
        archive_bytes=b"zip",
        version_label="demo",
        opener=upload_opener,
    )
    assert "shareUrl" not in result
    assert result["previewUrl"] == "https://server/preview/1"

    with pytest.raises(ReviewError, match="Project key"):
        upload_review(server_url="https://server", project_key="", api_key="key", archive_bytes=b"x", version_label="v")
    with pytest.raises(ReviewError, match="API key"):
        upload_review(server_url="https://server", project_key="p", api_key="", archive_bytes=b"x", version_label="v")

    def no_share(_request, timeout):
        return FakeResponse({"versionId": "v", "previewUrl": "/preview/v"})

    assert upload_review(server_url="https://server", project_key="p", api_key="k", archive_bytes=b"x", version_label="v", opener=no_share)["previewUrl"] == "https://server/preview/v"

    def no_preview(_request, timeout):
        return FakeResponse({"versionId": "v"})

    with pytest.raises(ReviewError, match="previewUrl"):
        upload_review(server_url="https://server", project_key="p", api_key="k", archive_bytes=b"x", version_label="v", opener=no_preview)

    def request_stub(**kwargs):
        path = kwargs["path"]
        if path.endswith("/versions"):
            return {"items": [{"previewUrl": "/p", "shareUrl": "https://server/s"}]}
        if path.endswith("/comments"):
            return {"items": [{"id": "c1"}]}
        if path.endswith("/status"):
            return {"id": "c1", "status": kwargs["payload"]["status"]}
        return {}

    monkeypatch.setattr("floop.review._request_json", request_stub)
    listed = list_review_versions(server_url="https://server", project_key="p", api_key="k")[0]
    assert listed["previewUrl"] == "https://server/p"
    assert "shareUrl" not in listed
    assert get_review_comments(server_url="https://server", project_key="p", version_id="v", api_key="k") == [{"id": "c1"}]
    assert update_comment_status(server_url="https://server", project_key="p", version_id="v", comment_id="c", status="resolved", api_key="k")["status"] == "resolved"


def test_request_error_paths_and_payload_validation(monkeypatch):
    assert absolute_server_url("https://server/", None) is None
    assert absolute_server_url("https://server/", "https://other/x") == "https://other/x"
    assert _extract_error_message(b'{"error":{"message":"bad"}}') == "bad"
    assert "note" in _extract_error_message(b'{"note":"plain-json"}')
    assert _extract_error_message(b'{"error":"nope"}') == "nope"
    assert _extract_error_message(b"plain") == "plain"

    with pytest.raises(ReviewError, match="API key"):
        _request_json(server_url="https://server", path="/x", api_key="")

    def http_error(_request, timeout):
        raise urllib.error.HTTPError("https://server/x", 400, "bad", None, io.BytesIO(b'{"error":"denied"}'))

    with pytest.raises(ReviewError, match="denied"):
        _request_json(server_url="https://server", path="/x", api_key="k", opener=http_error)

    def url_error(_request, timeout):
        raise urllib.error.URLError("offline")

    with pytest.raises(ReviewError, match="offline"):
        _request_json(server_url="https://server", path="/x", api_key="k", opener=url_error)

    def invalid_json(_request, timeout):
        return FakeResponse(b"not json")

    with pytest.raises(ReviewError, match="invalid JSON"):
        _request_json(server_url="https://server", path="/x", api_key="k", opener=invalid_json)

    monkeypatch.setattr("floop.review._request_json", lambda **kwargs: {})
    with pytest.raises(ReviewError, match="missing 'items'"):
        list_review_versions(server_url="https://server", project_key="p", api_key="k")
    with pytest.raises(ReviewError, match="missing 'items'"):
        get_review_comments(server_url="https://server", project_key="p", version_id="v", api_key="k")

    monkeypatch.setattr("floop.review._request_json", lambda **kwargs: {"items": "bad"})
    with pytest.raises(ReviewError, match="not a list"):
        list_review_versions(server_url="https://server", project_key="p", api_key="k")
    with pytest.raises(ReviewError, match="not a list"):
        get_review_comments(server_url="https://server", project_key="p", version_id="v", api_key="k")

    monkeypatch.setattr("floop.review._request_json", lambda **kwargs: {})
    with pytest.raises(ReviewError, match="invalid updated"):
        update_comment_status(server_url="https://server", project_key="p", version_id="v", comment_id="c", status="resolved", api_key="k")

    for kwargs in [
        {"project_key": "", "version_id": "v", "comment_id": "c", "status": "resolved", "api_key": "k"},
        {"project_key": "p", "version_id": "", "comment_id": "c", "status": "resolved", "api_key": "k"},
        {"project_key": "p", "version_id": "v", "comment_id": "", "status": "resolved", "api_key": "k"},
        {"project_key": "p", "version_id": "v", "comment_id": "c", "status": "bad", "api_key": "k"},
        {"project_key": "p", "version_id": "v", "comment_id": "c", "status": "resolved", "api_key": ""},
    ]:
        with pytest.raises(ReviewError):
            update_comment_status(server_url="https://server", timeout=1, **kwargs)


def test_upload_transport_errors_and_argument_guards():
    def http_error(_request, timeout):
        raise urllib.error.HTTPError("https://server/x", 500, "bad", None, io.BytesIO(b"server down"))

    with pytest.raises(ReviewError, match="Upload failed"):
        upload_review(server_url="https://server", project_key="p", api_key="k", archive_bytes=b"x", version_label="v", opener=http_error)

    def url_error(_request, timeout):
        raise urllib.error.URLError("offline")

    with pytest.raises(ReviewError, match="offline"):
        upload_review(server_url="https://server", project_key="p", api_key="k", archive_bytes=b"x", version_label="v", opener=url_error)

    for func, kwargs in [
        (list_review_versions, {"project_key": "", "api_key": "k"}),
        (list_review_versions, {"project_key": "p", "api_key": ""}),
        (get_review_comments, {"project_key": "", "version_id": "v", "api_key": "k"}),
        (get_review_comments, {"project_key": "p", "version_id": "", "api_key": "k"}),
        (get_review_comments, {"project_key": "p", "version_id": "v", "api_key": ""}),
    ]:
        with pytest.raises(ReviewError):
            func(server_url="https://server", **kwargs)
