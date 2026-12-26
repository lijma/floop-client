import json

import pytest
from click.testing import CliRunner

from floop.cli import main
from floop.auth import CredentialStoreError
from floop.project import create_project, create_version, ensure_workspace, set_project_server
from floop.review import DEFAULT_SERVER_URL, ReviewError, get_review_env, save_review_env


@pytest.fixture(autouse=True)
def isolated_login(monkeypatch):
    monkeypatch.setattr("floop.cli.get_access_token", lambda server: None)
    monkeypatch.delenv("FLOOP_API_KEY", raising=False)


def test_login_is_account_wide_and_workspace_independent(tmp_path, monkeypatch):
    seen = []

    def authorize(server, show_request):
        seen.append(server)
        show_request(server + "/cli/authorize/request", "ABCD-1234")

    monkeypatch.setattr("floop.cli.authorize", authorize)
    runner = CliRunner()
    args = ["login", "--project-dir", str(tmp_path)]
    result = runner.invoke(main, args)
    assert result.exit_code == 0
    assert seen == [DEFAULT_SERVER_URL]
    assert "ABCD-1234" in result.output
    assert "Authorized Floop CLI" in result.output
    assert not (tmp_path / ".floop").exists()

    def denied(*_):
        raise ReviewError("Authorization denied")

    monkeypatch.setattr("floop.cli.authorize", denied)
    result = runner.invoke(main, [*args, "--server-url", "https://server.example"])
    assert result.exit_code == 1
    assert "Authorization denied" in result.output


def test_review_binding_uses_account_login_for_new_projects(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    session_token = "flc_" + "t" * 43
    monkeypatch.setattr("floop.cli.get_access_token", lambda server: session_token)
    monkeypatch.setattr("floop.cli.list_review_projects", lambda **kwargs: [])
    monkeypatch.setattr("floop.cli.create_review_project", lambda **kwargs: {"id": "new-remote", "name": kwargs["name"]})
    runner = CliRunner()
    args = ["review", "set", "--project", "demo", "--project-dir", str(tmp_path), "--json-output"]
    result = runner.invoke(main, [*args, "--project-name", "  "])
    assert result.exit_code == 1
    assert "Project name cannot be empty" in result.output
    result = runner.invoke(main, args)
    assert result.exit_code == 0
    assert json.loads(result.output)["serverProject"] == "new-remote"
    assert get_review_env(tmp_path) == (DEFAULT_SERVER_URL, None)
    assert session_token not in (tmp_path / ".floop/floop.env").read_text()


def test_review_reports_missing_publish_target_separately_from_login(tmp_path, monkeypatch):
    monkeypatch.setattr("floop.cli.sdk_feedback_request", lambda **kwargs: {"items": []})
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    create_version(tmp_path, "demo", "v1")
    monkeypatch.setattr("floop.cli.get_access_token", lambda server: "flc_" + "t" * 43)
    runner = CliRunner()
    root = ["--project-dir", str(tmp_path)]
    result = runner.invoke(main, ["review", "upload", "--project", "demo", "--version", "v1", "--json-output", *root])
    assert json.loads(result.output)["nextCommand"] == "floop review set --project demo"
    result = runner.invoke(main, ["comments", "--project", "demo", "--version-id", "v", *root])
    assert "floop review set --project demo" in result.output
    monkeypatch.setattr("floop.cli.get_review_comments", lambda **kwargs: [])
    result = runner.invoke(main, ["comments", "--server-project", "remote", "--version-id", "v", *root])
    assert result.exit_code == 0

    empty = tmp_path / "empty"
    empty.mkdir()
    ensure_workspace(empty)
    result = runner.invoke(main, ["comments", "--version-id", "v", "--project-dir", str(empty)])
    assert "Pass --project" in result.output


def test_existing_key_still_works_without_a_system_credential_store(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    save_review_env(tmp_path, DEFAULT_SERVER_URL, "legacy")

    def no_store(_):
        raise CredentialStoreError("No credential store")

    def projects(**kwargs):
        assert kwargs["api_key"] == "legacy"
        return [{"id": "remote"}]

    monkeypatch.setattr("floop.cli.get_access_token", no_store)
    monkeypatch.setattr("floop.cli.list_review_projects", projects)
    result = CliRunner().invoke(main, ["review", "set", "--project", "demo", "--project-dir", str(tmp_path), "--json-output"])
    assert result.exit_code == 0


def test_init_and_help(tmp_path):
    runner = CliRunner()
    result = runner.invoke(main, ["--help"], catch_exceptions=False)
    assert result.exit_code == 0
    assert "project/version upload and comment loop" in result.output

    result = runner.invoke(main, ["--version"], catch_exceptions=False)
    assert result.exit_code == 0
    assert "0.0.0" not in result.output

    result = runner.invoke(main, ["init", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert (tmp_path / ".floop" / "projects.csv").is_file()

    result = runner.invoke(main, ["init", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert "already exists" in result.output


def test_init_accepts_server_url_and_api_key(tmp_path):
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "init",
            "--project-dir",
            str(tmp_path),
            "--server-url",
            "http://localhost:3000/",
            "--api-key",
            "key",
        ],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert "server settings saved" in result.output
    assert get_review_env(tmp_path) == ("http://localhost:3000", "key")

    result = runner.invoke(
        main,
        ["init", "--project-dir", str(tmp_path), "--server-url", "https://server"],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert "updated initialization settings" in result.output
    assert get_review_env(tmp_path) == ("https://server", "key")

    other = tmp_path / "other"
    other.mkdir()
    result = runner.invoke(
        main,
        ["init", "--project-dir", str(other), "--server-url", "bad"],
        catch_exceptions=False,
    )
    assert result.exit_code == 1
    assert "must start" in result.output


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
    project_payload = json.loads(result.output)["projects"][0]
    assert project_payload["serverProject"] == "srv"
    assert project_payload["selected"] is True

    result = runner.invoke(main, ["project", "list", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert "Agent Talk" in result.output

    other_root = tmp_path / "other"
    other_root.mkdir()
    runner.invoke(main, ["init", "--project-dir", str(other_root)], catch_exceptions=False)
    result = runner.invoke(main, ["projects", "--project-dir", str(other_root)], catch_exceptions=False)
    assert "No projects found" in result.output

    result = runner.invoke(main, ["versions", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert "No versions found" in result.output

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
    assert "uploadable files" in result.output

    result = runner.invoke(main, ["versions", "--project", "agent-talk", "--project-dir", str(tmp_path), "--json-output"], catch_exceptions=False)
    assert json.loads(result.output)["versions"][0]["entrypoint"] == "deck/index.html"

    result = runner.invoke(main, ["versions", "use", "v1", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert "selected" in result.output

    result = runner.invoke(main, ["version", "list", "--project", "agent-talk", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert "v1" in result.output

    empty_project = create_project(tmp_path, "empty")
    result = runner.invoke(main, ["versions", "--project", empty_project.name, "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert "No versions found" in result.output

    result = runner.invoke(main, ["projects", "create", "agent-talk", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "already exists" in result.output

    result = runner.invoke(main, ["projects", "use", "missing", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "not found" in result.output

    result = runner.invoke(main, ["projects", "use", "agent-talk", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert "selected" in result.output

    result = runner.invoke(main, ["versions", "create", "v1", "--project", "missing", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "not found" in result.output

    result = runner.invoke(main, ["versions", "list", "--project", "missing", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "not found" in result.output

    result = runner.invoke(main, ["versions", "use", "missing", "--project", "agent-talk", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "not found" in result.output


def test_enable_opencode(tmp_path):
    runner = CliRunner()
    result = runner.invoke(main, ["enable", "opencode", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 0
    assert (tmp_path / ".opencode" / "skills" / "floop" / "SKILL.md").is_file()
    content = (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
    assert ".floop/<projectid>/<version>/" in content
    assert "server comments" in content


def test_enable_codex_pi_and_generic_agent(tmp_path):
    runner = CliRunner()
    expected_paths = {
        "codex": ".codex/skills/floop/SKILL.md",
        "pi": ".pi/skills/floop/SKILL.md",
        "agent": ".agents/skills/floop/SKILL.md",
    }
    for agent, relative_path in expected_paths.items():
        project_dir = tmp_path / agent
        project_dir.mkdir()
        result = runner.invoke(
            main,
            ["enable", agent, "--project-dir", str(project_dir)],
            catch_exceptions=False,
        )
        assert result.exit_code == 0
        assert f"installed for {agent}" in result.output
        assert (project_dir / relative_path).is_file()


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
        return {"versionId": "server_v1", "previewUrl": "https://server/preview"}

    monkeypatch.setattr("floop.cli.upload_review", fake_upload)
    result = runner.invoke(
        main,
        ["review", "upload", "--project", "demo", "--version", "v1", "--project-dir", str(tmp_path), "--json-output"],
        catch_exceptions=False,
    )
    payload = json.loads(result.output)
    assert result.exit_code == 0
    assert payload["uploaded"] is True
    assert payload["previewUrl"] == "https://server/preview"
    assert "shareUrl" not in payload
    assert (version.path / "floop.upload.json").is_file()

    result = runner.invoke(
        main,
        ["review", "upload", "--project", "demo", "--version", "v1", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert "Review version uploaded" in result.output
    assert "preview: https://server/preview" in result.output
    assert "click Share" in result.output

    result = runner.invoke(
        main,
        ["review", "upload", "--project", "demo", "--version", "missing", "--project-dir", str(tmp_path)],
        catch_exceptions=False,
    )
    assert result.exit_code == 1
    assert "not found" in result.output


def test_review_set_comments_and_resolve(tmp_path, monkeypatch):
    monkeypatch.setattr("floop.cli.sdk_feedback_request", lambda **kwargs: {"items": []})
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    version = create_version(tmp_path, "demo", "v1")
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
        ["comments", "--project", "demo", "--version", "v1", "--version-id", "v_server", "--project-dir", str(tmp_path), "--json-output"],
        catch_exceptions=False,
    )
    assert json.loads(result.output)["comments"][0]["id"] == "c1"
    assert (version.path / "floop.comments.json").is_file()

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

    result = runner.invoke(
        main,
        ["comments", "--project", "demo", "--version", "missing", "--version-id", "v_server", "--project-dir", str(tmp_path), "--json-output"],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert json.loads(result.output)["comments"] == []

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


def test_review_set_project_name_overrides_automatic_project_selection(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    runner = CliRunner()
    created_names = []

    monkeypatch.setattr(
        "floop.cli.list_review_projects",
        lambda **kwargs: [{"id": "existing", "name": "Existing", "status": "active"}],
    )

    def fake_create(**kwargs):
        created_names.append(kwargs["name"])
        return {"id": "created", "name": kwargs["name"], "status": "active"}

    monkeypatch.setattr("floop.cli.create_review_project", fake_create)
    result = runner.invoke(
        main,
        [
            "review",
            "set",
            "--project",
            "demo",
            "--project-dir",
            str(tmp_path),
            "--api-key",
            "key",
            "--server-url",
            "https://server",
            "--project-name",
            "New Project",
            "--json-output",
        ],
        catch_exceptions=False,
    )

    payload = json.loads(result.output)
    assert payload["serverProject"] == "created"
    assert payload["projectName"] == "New Project"
    assert created_names == ["New Project"]


def test_review_set_project_name_reuses_matching_active_project(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    runner = CliRunner()
    monkeypatch.setattr(
        "floop.cli.list_review_projects",
        lambda **kwargs: [
            {"id": "one", "name": "One", "status": "active"},
            {"id": "target", "name": "Target", "status": "active"},
        ],
    )

    def fail_create(**kwargs):
        raise AssertionError("a matching server project should be reused")

    monkeypatch.setattr("floop.cli.create_review_project", fail_create)
    result = runner.invoke(
        main,
        [
            "review",
            "set",
            "--project-dir",
            str(tmp_path),
            "--api-key",
            "key",
            "--server-url",
            "https://server",
            "--project-name",
            "Target",
            "--json-output",
        ],
        catch_exceptions=False,
    )

    payload = json.loads(result.output)
    assert payload["serverProject"] == "target"
    assert payload["projectName"] == "Target"


def test_comments_require_review_setup(tmp_path):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    runner = CliRunner()
    result = runner.invoke(main, ["comments", "--version-id", "v", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "Review setup required" in result.output

    result = runner.invoke(main, ["comments", "--project", "demo", "--version-id", "v", "--project-dir", str(tmp_path)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "floop login" in result.output

    empty_root = tmp_path / "empty"
    empty_root.mkdir()
    ensure_workspace(empty_root)
    result = runner.invoke(main, ["comments", "--version-id", "v", "--project-dir", str(empty_root)], catch_exceptions=False)
    assert result.exit_code == 1
    assert "floop login" in result.output


def test_review_help_and_missing_api_key_error(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "myblog2")
    runner = CliRunner()
    result = runner.invoke(main, ["review"], catch_exceptions=False)
    assert "Configure server access" in result.output

    called = False

    def fake_projects(**kwargs):
        nonlocal called
        called = True
        return []

    monkeypatch.setattr("floop.cli.list_review_projects", fake_projects)
    result = runner.invoke(
        main,
        ["review", "set", "--project", "myblog2", "--project-dir", str(tmp_path), "--server-url", "http://localhost:3000"],
        catch_exceptions=False,
    )
    assert result.exit_code == 1
    assert called is False
    assert "floop login --server-url http://localhost:3000" in result.output
    assert "--api-key or FLOOP_API_KEY" in result.output


def test_review_set_uses_env_api_key_and_confirms_server(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    save_review_env(tmp_path, "https://server", "saved-key")
    runner = CliRunner()
    seen = {}

    def fake_projects(**kwargs):
        seen.update(kwargs)
        return [{"id": "srv", "name": "Server", "status": "active"}]

    monkeypatch.setattr("floop.cli.list_review_projects", fake_projects)
    result = runner.invoke(
        main,
        ["review", "set", "--project", "demo", "--project-dir", str(tmp_path), "--json-output"],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert seen["api_key"] == "saved-key"
    assert seen["server_url"] == "https://server"

    other_root = tmp_path / "other"
    other_root.mkdir()
    ensure_workspace(other_root)
    create_project(other_root, "demo")
    result = runner.invoke(
        main,
        ["review", "set", "--project", "demo", "--project-dir", str(other_root), "--api-key", "key"],
        input="n\nhttps://custom.example.com\n",
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert "https://custom.example.com" in result.output


def test_review_set_default_saas_env_key_does_not_prompt_api_key(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "personal-blog")
    save_review_env(tmp_path, "https://floop-server.vercel.app", "saved-key")
    monkeypatch.setattr("floop.cli.list_review_projects", lambda **kwargs: [{"id": "srv", "name": "Server", "status": "active"}])
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["review", "set", "--project", "personal-blog", "--project-dir", str(tmp_path)],
        input="\n",
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert "Use floop SaaS server" in result.output
    assert "floop API key" not in result.output


def test_review_set_json_uses_default_saas_without_prompt(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    monkeypatch.setattr("floop.cli.list_review_projects", lambda **kwargs: [{"id": "srv", "name": "Server", "status": "active"}])
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["review", "set", "--project", "demo", "--project-dir", str(tmp_path), "--api-key", "key", "--json-output"],
        catch_exceptions=False,
    )
    assert result.exit_code == 0
    assert json.loads(result.output)["serverUrl"] == "https://floop-server.vercel.app"


def test_upload_uses_per_project_server_binding(tmp_path, monkeypatch):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "deck", server_project="srv_deck")
    create_project(tmp_path, "site", server_project="srv_site")
    deck_version = create_version(tmp_path, "deck", "v1")
    site_version = create_version(tmp_path, "site", "v1")
    (deck_version.path / "index.html").write_text("<h1>deck</h1>", encoding="utf-8")
    (site_version.path / "index.html").write_text("<h1>site</h1>", encoding="utf-8")
    save_review_env(tmp_path, "https://server", "key")
    seen = []

    def fake_upload(**kwargs):
        seen.append(kwargs["project_key"])
        return {"versionId": "server_v1", "previewUrl": "https://server/preview"}

    monkeypatch.setattr("floop.cli.upload_review", fake_upload)
    runner = CliRunner()
    for project in ["deck", "site"]:
        result = runner.invoke(
            main,
            ["review", "upload", "--project", project, "--version", "v1", "--project-dir", str(tmp_path), "--json-output"],
            catch_exceptions=False,
        )
        assert result.exit_code == 0
    assert seen == ["srv_deck", "srv_site"]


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
