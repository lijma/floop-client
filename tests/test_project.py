import json

import pytest

from floop.project import (
    FloopProjectError,
    clean_id,
    create_project,
    create_version,
    ensure_workspace,
    get_project,
    list_projects,
    list_versions,
    resolve_project_id,
    resolve_project_dir,
    resolve_version_id,
    resolve_version_dir,
    select_project,
    select_version,
    set_project_server,
)


def test_workspace_project_and_version_lifecycle(tmp_path):
    assert ensure_workspace(tmp_path) is True
    assert (tmp_path / ".floop" / "projects.csv").is_file()
    assert not (tmp_path / ".floop" / "projects").exists()
    assert not (tmp_path / ".floop" / "cache").exists()
    assert not (tmp_path / ".floop" / "config.json").exists()
    assert not (tmp_path / ".floop" / ".gitignore").exists()
    assert (tmp_path / ".floop" / "floop.env").is_file()
    assert ensure_workspace(tmp_path) is False

    project = create_project(tmp_path, " Agent Skill Talk ", title="Agent Skill Talk", server_project="srv_1")
    assert project.name == "agent-skill-talk"
    assert project.title == "Agent Skill Talk"
    assert project.server_project == "srv_1"
    assert project.selected is True
    assert resolve_project_dir(tmp_path, "agent skill talk") == project.path
    assert resolve_project_id(tmp_path) == "agent-skill-talk"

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
    assert resolve_version_id(tmp_path, "agent-skill-talk") == "v1"

    assert [item.to_dict()["name"] for item in list_projects(tmp_path)] == ["agent-skill-talk"]
    assert [item.to_dict()["version"] for item in list_versions(tmp_path, "agent-skill-talk")] == ["v1"]

    create_project(tmp_path, "other")
    selected = select_project(tmp_path, "other")
    assert selected.selected is True
    with pytest.raises(FloopProjectError, match="No selected version"):
        resolve_version_id(tmp_path, "other")
    create_version(tmp_path, "other", "draft")
    selected = select_version(tmp_path, "other", "draft")
    assert selected.selected_version == "draft"


def test_workspace_errors(tmp_path):
    (tmp_path / ".floop").write_text("not a directory", encoding="utf-8")
    with pytest.raises(FloopProjectError, match="not a directory"):
        ensure_workspace(tmp_path)
    with pytest.raises(FloopProjectError, match="not a directory"):
        list_projects(tmp_path)


def test_clean_id_and_duplicate_errors(tmp_path):
    assert clean_id("Hello, Deck!") == "hello-deck"
    with pytest.raises(FloopProjectError, match="empty"):
        clean_id("   !!!   ")

    create_project(tmp_path, "demo")
    with pytest.raises(FloopProjectError, match="Server project"):
        set_project_server(tmp_path, "demo", "")
    with pytest.raises(FloopProjectError, match="not found"):
        set_project_server(tmp_path, "missing", "srv")
    with pytest.raises(FloopProjectError, match="already exists"):
        create_project(tmp_path, "demo")
    with pytest.raises(FloopProjectError, match="not found"):
        resolve_project_dir(tmp_path, "missing")
    with pytest.raises(FloopProjectError, match="not found"):
        get_project(tmp_path, "missing")
    with pytest.raises(FloopProjectError, match="not found"):
        select_project(tmp_path, "missing")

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
    bad_project.mkdir(parents=True)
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
    assert projects[0].legacy is True
    assert versions[0].legacy is True


def test_invalid_projects_csv_errors(tmp_path):
    ensure_workspace(tmp_path)
    csv_path = tmp_path / ".floop" / "projects.csv"
    csv_path.write_text("bad\nx\n", encoding="utf-8")
    with pytest.raises(FloopProjectError, match="expected headers"):
        list_projects(tmp_path)

    ensure_workspace(tmp_path)
    csv_path.write_text(
        "projectId,title,serverProject,selected,selectedVersion,createdAt,updatedAt\n"
        "demo,Demo,,true,,,\n"
        "demo,Demo 2,,,,,\n",
        encoding="utf-8",
    )
    with pytest.raises(FloopProjectError, match="duplicate"):
        list_projects(tmp_path)

    csv_path.write_text(
        "projectId,title,serverProject,selected,selectedVersion,createdAt,updatedAt\n"
        "one,One,,true,,,\n"
        "two,Two,,true,,,\n",
        encoding="utf-8",
    )
    with pytest.raises(FloopProjectError, match="multiple selected"):
        list_projects(tmp_path)

    csv_path.write_text(
        "projectId,title,serverProject,selected,selectedVersion,createdAt,updatedAt\n"
        ",Missing,,,,,\n",
        encoding="utf-8",
    )
    with pytest.raises(FloopProjectError, match="projectId"):
        list_projects(tmp_path)


def test_legacy_project_binding_and_version_creation(tmp_path):
    ensure_workspace(tmp_path)
    legacy = tmp_path / ".floop" / "projects" / "legacy"
    (legacy / "versions" / "v1").mkdir(parents=True)
    (legacy / "project.json").write_text(json.dumps({"title": "Legacy"}), encoding="utf-8")

    bound = set_project_server(tmp_path, "legacy", "srv_legacy")
    assert bound.legacy is True
    assert json.loads((legacy / "project.json").read_text(encoding="utf-8"))["serverProject"] == "srv_legacy"
    assert resolve_version_dir(tmp_path, "legacy", "v1") == legacy / "versions" / "v1"
    with pytest.raises(FloopProjectError, match="not found"):
        select_version(tmp_path, "legacy", "v1")
    created = create_version(tmp_path, "legacy", "v2")
    assert created.legacy is True
    assert created.path == legacy / "versions" / "v2"


def test_project_rows_edge_cases(tmp_path):
    ensure_workspace(tmp_path)
    create_project(tmp_path, "demo")
    shadow_legacy = tmp_path / ".floop" / "projects" / "demo"
    shadow_legacy.mkdir(parents=True)
    assert len(list_projects(tmp_path)) == 1
    project_dir = tmp_path / ".floop" / "demo"
    (project_dir / "projects").mkdir()
    assert [item.version for item in list_versions(tmp_path, "demo")] == []
    with pytest.raises(FloopProjectError, match="not found"):
        resolve_version_id(tmp_path, "missing")
