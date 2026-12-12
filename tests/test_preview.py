import io

from floop.preview import create_preview_request_handler, render_preview_index
from floop.project import create_project, create_version, ensure_workspace


def test_render_preview_index_lists_versions(tmp_path):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo", title="Demo Project")
    version = create_version(tmp_path, "demo", "v1", artifact_type="fppt", entrypoint="deck/index.html")
    (version.path / "deck").mkdir()
    (version.path / "deck" / "index.html").write_text("<h1>deck</h1>", encoding="utf-8")
    create_version(tmp_path, "demo", "v2")

    html = render_preview_index(tmp_path)
    assert "Demo Project" in html
    assert "/demo/v1/deck/index.html" in html
    assert "/demo/v2/index.html" in html
    assert "floop-client" in html


def test_render_preview_index_empty_workspace(tmp_path):
    html = render_preview_index(tmp_path)
    assert "No versions yet" in html


def test_preview_handler_serves_index(tmp_path):
    ensure_workspace(tmp_path)
    handler_class = create_preview_request_handler(tmp_path / ".floop")

    class Handler(handler_class):
        def __init__(self):
            self.path = "/"
            self.wfile = io.BytesIO()
            self.headers_sent = []

        def send_response(self, code):
            self.headers_sent.append(("code", code))

        def send_header(self, key, value):
            self.headers_sent.append((key, value))

        def end_headers(self):
            self.headers_sent.append(("end", None))

    handler = Handler()
    handler.do_GET()
    assert ("code", 200) in handler.headers_sent
    assert b"floop-client preview" in handler.wfile.getvalue()
