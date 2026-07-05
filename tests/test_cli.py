import json

from click.testing import CliRunner

from floop.cli import main
from floop.project import create_project, create_version, ensure_workspace, set_project_server
from floop.review import save_review_env


def test_init_and_help(tmp_path):
    runner = CliRunner()
    result = runner.invoke(main, ["--help"], catch_exceptions=False)
    assert result.exit_code == 0
    assert "project/version review loop" in result.output

    result = runner.invoke(main, ["init", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert (tmp_path / ".floop" / "projects").is_dir()

    result = runner.invoke(main, ["init", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert "already exists" in result.output


def test_projects_and_versions_commands(tmp_path):
    runner = CliRunner()
    result = runner.invoke(main, ["projects", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "floop init" in result.output

    runner.invoke(main, ["init", "--project-dir", str(tmp_path)], catch_exceptions=False)
    result = runner.invoke(
        main,
        ["projects", "create", "Agent Talk", "--title", "Agent Talk", "--server-project", "srv", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert "agent-talk" in result.output

    result = runner.invoke(main, ["projects", "--project-dir", str(tmp_path), "--json-output"], catch_exceptions=False)
    assert json.loads(result.output)["projects"][0]["serverProject"] == "srv"

    result = runner.invoke(main, ["project", "list", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert "Agent Talk" in result.output

    other_root = tmp_path / "other"
    other_root.mkdir()
    runner.invoke(main, ["init", "--project-dir", str(other_root)], catch_exceptions=False)
    result = runner.invoke(main, ["projects", "--project-dir", str(other_root)], catch_exceptions=False)
    assert "No projects found" in result.output

    result = runner.invoke(main, ["versions", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 2
    assert "Missing option '--project'" in result.output

    result = runner.invoke(
        main,
        [
            "versions",
            "create",
            "v1",
            "--project",
            "agent-talk",
            "--message",
            "first",
            "--artifact-type",
            "fppt",
            "--entrypoint",
            "deck/index.html",
            "--project-dir",
            str(tmp_path),
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert "fppt/fdesign copy" in result.output

    result = runner.invoke(main, ["versions", "--project", "agent-talk", "--project-dir", str(tmp_path), "--json-output"], catch_exceptions=False)
    assert json.loads(result.output)["versions"][0]["entrypoint"] == "deck/index.html"

    result = runner.invoke(main, ["version", "list", "--project", "agent-talk", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert "v1" in result.output

    empty_project = create_project(tmp_path, "empty")
    result = runner.invoke(main, ["versions", "--project", empty_project.name, "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert "No versions found" in result.output

    result = runner.invoke(main, ["projects", "create", "agent-talk", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "already exists" in result.output

    result = runner.invoke(main, ["versions", "create", "v1", "--project", "missing", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "not found" in result.output

    result = runner.invoke(main, ["versions", "list", "--project", "missing", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "not found" in result.output


def test_enable_opencode(tmp_path):
    runner = CliRunner()
    result = runner.invoke(main, ["enable", "opencode", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert (tmp_path / ".opencode" / "skills" / "floop-review" / "SKILL.md").is_file()
    content = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert ".floop/projects/<project>/versions/<version>/" in content
    assert "deck YAML" in content


def test_review_upload_setup_required_and_success(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    version = create_version(tmp_path, "demo", "v1")
    (version.path / "index.html").write_text("<h1>ok</h1>", encoding="utf-8")
    runner = CliRunner()

    result = runner.invoke(
        main,
        ["review", "upload", "--project", "demo", "--version", "v1", "--project-dir", str(tmp_path), "--json-output"],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert json.loads(result.output)["status"] == "setup_required"

    result = runner.invoke(
        main,
        ["review", "upload", "--project", "demo", "--version", "v1", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert "setup required" in result.output

    save_review_env(tmp_path, "https://server", "key")
    set_project_server(tmp_path, "demo", "srv")

    def fake_upload(**kwargs):
        assert kwargs["project_key"] == "srv"
        assert kwargs["version_label"] == "v1"
        return {"versionId": "server_v1", "shareUrl": "https://server/share", "previewUrl": "https://server/preview"}

    monkeypatch.setattr("floop.cli.upload_review", fake_upload)
    result = runner.invoke(
        main,
        ["review", "upload", "--project", "demo", "--version", "v1", "--project-dir", str(tmp_path), "--json-output"],
        catch_exceptions=False,
    )
    payload = json.loads(result.output)
    assert result.exit_code == 0
    assert payload["uploaded"] is True
    assert payload["shareUrl"] == "https://server/share"

    result = runner.invoke(
        main,
        ["review", "upload", "--project", "demo", "--version", "v1", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert "Review version uploaded" in result.output

    result = runner.invoke(
        main,
        ["review", "upload", "--project", "demo", "--version", "missing", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert result.exit_code == 1
    assert "not found" in result.output


def test_review_set_comments_and_resolve(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    runner = CliRunner()

    monkeypatch.setattr("floop.cli.list_review_projects", lambda **kwargs: [{"id": "srv", "name": "Server Project", "status": "active"}])
    result = runner.invoke(
        main,
        ["review", "set", "--project", "demo", "--project-dir", str(tmp_path), "--api-key", "key", "--server-url", "https://server", "--json-output"],
        catch_exceptions=False,
    )
    payload = json.loads(result.output)
    assert payload["serverProject"] == "srv"
    assert payload["localProject"] == "demo"

    result = runner.invoke(
        main,
        ["review", "set", "--project-dir", str(tmp_path), "--api-key", "key", "--server-url", "https://server"],
        catch_exceptions=False,
    )
    assert "review settings saved" in result.output

    monkeypatch.setattr("floop.cli.list_review_projects", lambda **kwargs: [{"id": "other", "name": "Other", "status": "active"}])
    result = runner.invoke(
        main,
        ["review", "set", "--project-dir", str(tmp_path), "--api-key", "key", "--server-url", "https://server", "--server-project", "chosen"],
        catch_exceptions=False,
    )
    assert "chosen" in result.output

    monkeypatch.setattr("floop.cli.list_review_projects", lambda **kwargs: [])
    monkeypatch.setattr("floop.cli.create_review_project", lambda **kwargs: {"id": "created", "name": kwargs["name"]})
    result = runner.invoke(
        main,
        ["review", "set", "--project-dir", str(tmp_path), "--api-key", "key", "--server-url", "https://server", "--project-name", "Created"],
        catch_exceptions=False,
    )
    assert "Created" in result.output

    monkeypatch.setattr(
        "floop.cli.list_review_projects",
        lambda **kwargs: [
            {"id": "one", "name": "One", "status": "active"},
            {"id": "two", "name": "Two", "status": "active"},
        ],
    )
    result = runner.invoke(
        main,
        ["review", "set", "--project-dir", str(tmp_path), "--api-key", "key", "--server-url", "https://server"],
        input="2\n",
        catch_exceptions=False,
    )
    assert "Two" in result.output

    result = runner.invoke(
        main,
        ["review", "set", "--project-dir", str(tmp_path), "--api-key", "key", "--server-url", "bad"],
        catch_exceptions=False,
    )
    assert result.exit_code == 1
    assert "must start" in result.output

    monkeypatch.setattr("floop.cli.get_review_comments", lambda **kwargs: [{"id": "c1", "status": "open", "body": "Fix title"}])
    result = runner.invoke(
        main,
        ["comments", "--project", "demo", "--version-id", "v_server", "--project-dir", str(tmp_path), "--json-output"],
        catch_exceptions=False,
    )
    assert json.loads(result.output)["comments"][0]["id"] == "c1"

    result = runner.invoke(
        main,
        ["comments", "--project", "demo", "--version-id", "v_server", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert "Fix title" in result.output

    monkeypatch.setattr("floop.cli.get_review_comments", lambda **kwargs: [])
    result = runner.invoke(
        main,
        ["comments", "--project", "demo", "--version-id", "v_server", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert "No comments found" in result.output

    monkeypatch.setattr("floop.cli.get_review_comments", lambda **kwargs: (_ for _ in ()).throw(Exception("boom")))
    result = runner.invoke(
        main,
        ["comments", "--project", "demo", "--version-id", "v_server", "--project-dir", str(tmp_path)],
        catch_exceptions=True,
    )
    assert result.exception is not None

    monkeypatch.setattr("floop.cli.update_comment_status", lambda **kwargs: {"id": kwargs["comment_id"], "status": kwargs["status"]})
    result = runner.invoke(
        main,
        ["resolve", "c1", "--project", "demo", "--version-id", "v_server", "--project-dir", str(tmp_path), "--json-output"],
        catch_exceptions=False,
    )
    assert json.loads(result.output)["comment"]["status"] == "resolved"

    result = runner.invoke(
        main,
        ["resolve", "c1", "--project", "demo", "--version-id", "v_server", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert "updated to resolved" in result.output

    from floop.review import ReviewError

    monkeypatch.setattr("floop.cli.update_comment_status", lambda **kwargs: (_ for _ in ()).throw(ReviewError("boom")))
    result = runner.invoke(
        main,
        ["resolve", "c1", "--project", "demo", "--version-id", "v_server", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert result.exit_code == 1
    assert "boom" in result.output


def test_comments_require_review_setup(tmp_path):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    runner = CliRunner()
    result = runner.invoke(main, ["comments", "--version-id", "v", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "Review setup required" in result.output

    result = runner.invoke(main, ["comments", "--project", "demo", "--version-id", "v", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "review set --project demo" in result.output


def test_review_help_and_prompt(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    runner = CliRunner()
    result = runner.invoke(main, ["review"], catch_exceptions=False)
    assert "Configure review server" in result.output

    monkeypatch.setattr("floop.cli.list_review_projects", lambda **kwargs: [{"id": "srv", "name": "Server", "status": "active"}])
    result = runner.invoke(
        main,
        ["review", "set", "--project", "demo", "--project-dir", str(tmp_path), "--server-url", "https://server"],
        input="secret\n",
        catch_exceptions=False,
    )
    assert "review settings saved" in result.output


def test_upload_uses_per_project_server_binding(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "deck", server_project="srv_deck")
    create_project(tmp_path, "prototype", server_project="srv_proto")
    deck_version = create_version(tmp_path, "deck", "v1")
    proto_version = create_version(tmp_path, "prototype", "v1")
    (deck_version.path / "index.html").write_text("<h1>deck</h1>", encoding="utf-8")
    (proto_version.path / "index.html").write_text("<h1>prototype</h1>", encoding="utf-8")
    save_review_env(tmp_path, "https://server", "key")
    seen = []

    def fake_upload(**kwargs):
        seen.append(kwargs["project_key"])
        return {"versionId": "server_v1", "shareUrl": "https://server/share", "previewUrl": "https://server/preview"}

    monkeypatch.setattr("floop.cli.upload_review", fake_upload)
    runner = CliRunner()
    for project in ["deck", "prototype"]:
        result = runner.invoke(
            main,
            ["review", "upload", "--project", project, "--version", "v1", "--project-dir", str(tmp_path), "--json-output"],
            catch_exceptions=False,
        )
        assert result.exit_code == 0
    assert seen == ["srv_deck", "srv_proto"]


def test_preview_command_starts_and_stops(tmp_path, monkeypatch):
    runner = CliRunner()

    class FakeSocket:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def bind(self, address):
            self.address = address

        def getsockname(self):
            return ("127.0.0.1", 43210)

    class FakeServer:
        def __init__(self, address, handler):
            self.address = address
            self.handler = handler
            self.closed = False

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            self.closed = True

    import socket
    import http.server

    monkeypatch.setattr(socket, "socket", lambda *args, **kwargs: FakeSocket())
    monkeypatch.setattr(http.server, "HTTPServer", FakeServer)
    result = runner.invoke(main, ["preview", "--project-dir", str(tmp_path), "--port", "0"], catch_exceptions=False)
    assert result.exit_code == 0
    assert "http://127.0.0.1:43210/" in result.output


def test_preview_reports_workspace_error(tmp_path):
    (tmp_path / ".floop").write_text("not dir", encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(main, ["preview", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "not a directory" in result.output
