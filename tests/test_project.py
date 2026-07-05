import json

import pytest

from floop.project import (
    FloopProjectError,
    clean_id,
    create_project,
    create_version,
    ensure_workspace,
    list_projects,
    list_versions,
    resolve_project_dir,
    resolve_version_dir,
    set_project_server,
)


def test_workspace_project_and_version_lifecycle(tmp_path):
    assert ensure_workspace(tmp_path) is True
    assert (tmp_path / ".floop" / "projects").is_dir()
    assert (tmp_path / ".floop" / "cache").is_dir()
    assert (tmp_path / ".floop" / "floop.env").is_file()
    assert ensure_workspace(tmp_path) is False

    project = create_project(tmp_path, " Agent Skill Talk ", title="Agent Skill Talk", server_project="srv_1")
    assert project.name == "agent-skill-talk"
    assert project.title == "Agent Skill Talk"
    assert project.server_project == "srv_1"
    assert resolve_project_dir(tmp_path, "agent skill talk") == project.path

    version = create_version(
        tmp_path,
        "agent-skill-talk",
        " V1 ",
        message="first upload",
        artifact_type="fppt",
        entrypoint="deck/index.html",
    )
    assert version.version == "v1"
    assert version.artifact_type == "fppt"
    assert version.entrypoint == "deck/index.html"
    assert resolve_version_dir(tmp_path, "agent-skill-talk", "v1") == version.path

    assert [item.to_dict()["name"] for item in list_projects(tmp_path)] == ["agent-skill-talk"]
    assert [item.to_dict()["version"] for item in list_versions(tmp_path, "agent-skill-talk")] == ["v1"]


def test_workspace_errors(tmp_path):
    (tmp_path / ".floop").write_text("not a directory", encoding="utf-8")
    with pytest.raises(FloopProjectError, match="not a directory"):
        ensure_workspace(tmp_path)


def test_clean_id_and_duplicate_errors(tmp_path):
    assert clean_id("Hello, Deck!") == "hello-deck"
    with pytest.raises(FloopProjectError, match="empty"):
        clean_id("   !!!   ")

    create_project(tmp_path, "demo")
    with pytest.raises(FloopProjectError, match="Server project"):
        set_project_server(tmp_path, "demo", "")
    with pytest.raises(FloopProjectError, match="already exists"):
        create_project(tmp_path, "demo")
    with pytest.raises(FloopProjectError, match="not found"):
        resolve_project_dir(tmp_path, "missing")

    create_version(tmp_path, "demo", "v1")
    with pytest.raises(FloopProjectError, match="already exists"):
        create_version(tmp_path, "demo", "v1")
    with pytest.raises(FloopProjectError, match="not found"):
        resolve_version_dir(tmp_path, "demo", "missing")


def test_list_requires_workspace_and_reports_invalid_metadata(tmp_path):
    with pytest.raises(FloopProjectError, match="floop init"):
        list_projects(tmp_path)

    ensure_workspace(tmp_path)
    bad_project = tmp_path / ".floop" / "projects" / "bad"
    bad_project.mkdir()
    (bad_project / "project.json").write_text("{", encoding="utf-8")
    with pytest.raises(FloopProjectError, match="Invalid project.json"):
        list_projects(tmp_path)

    (bad_project / "project.json").write_text(json.dumps({"name": "bad"}), encoding="utf-8")
    bad_version = bad_project / "versions" / "v1"
    bad_version.mkdir(parents=True)
    (bad_version / "version.json").write_text("{", encoding="utf-8")
    with pytest.raises(FloopProjectError, match="Invalid version.json"):
        list_versions(tmp_path, "bad")


def test_missing_metadata_uses_directory_defaults(tmp_path):
    ensure_workspace(tmp_path)
    project = tmp_path / ".floop" / "projects" / "manual"
    (project / "versions" / "draft").mkdir(parents=True)
    projects = list_projects(tmp_path)
    versions = list_versions(tmp_path, "manual")
    assert projects[0].name == "manual"
    assert versions[0].version == "draft"
