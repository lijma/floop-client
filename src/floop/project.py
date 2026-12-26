"""Local floop project/version workspace management."""

from __future__ import annotations

import csv
import json
import re
from urllib.parse import urlsplit
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


class FloopProjectError(RuntimeError):
    """Raised for local project/version workspace problems."""


PROJECTS_CSV = "projects.csv"
ENV_FILE = "floop.env"
VERSION_META = "floop.version.json"
UPLOAD_META = "floop.upload.json"
COMMENTS_META = "floop.comments.json"
RESERVED_VERSION_FILES = {VERSION_META, UPLOAD_META, COMMENTS_META, "version.json"}
PROJECT_FIELDS = ("projectId", "title", "serverProject", "selected", "selectedVersion", "createdAt", "updatedAt")


@dataclass(frozen=True)
class LocalProject:
    name: str
    title: str
    path: Path
    server_project: str | None = None
    selected: bool = False
    selected_version: str | None = None
    legacy: bool = False

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "title": self.title,
            "path": str(self.path),
            "serverProject": self.server_project,
            "selected": self.selected,
            "selectedVersion": self.selected_version,
            "legacy": self.legacy,
        }


@dataclass(frozen=True)
class LocalVersion:
    version: str
    path: Path
    artifact_type: str
    entrypoint: str
    message: str = ""
    created_at: str = ""
    legacy: bool = False
    source_url: str | None = None

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "path": str(self.path),
            "artifactType": self.artifact_type,
            "entrypoint": self.entrypoint,
            "message": self.message,
            "createdAt": self.created_at,
            "legacy": self.legacy,
            **({"sourceType": "url", "sourceUrl": self.source_url} if self.source_url else {}),
        }


def ensure_workspace(root: Path) -> bool:
    """Ensure .floop exists. Return True when created."""
    floop_dir = root / ".floop"
    created = not floop_dir.exists()
    if floop_dir.exists() and not floop_dir.is_dir():
        raise FloopProjectError(".floop exists but is not a directory.")
    floop_dir.mkdir(parents=True, exist_ok=True)
    env_path = floop_dir / ENV_FILE
    if not env_path.exists():
        env_path.write_text(
            "# floop settings. Keep this file private.\n"
            "# Run floop login to authorize the CLI.\n"
            "FLOOP_SERVER_URL=https://floop-server.vercel.app\n",
            encoding="utf-8",
        )
    _ensure_projects_csv(root)
    return created


def floop_dir(root: Path) -> Path:
    path = root / ".floop"
    if not path.exists():
        raise FloopProjectError(".floop/ not found. Run 'floop init' first.")
    if not path.is_dir():
        raise FloopProjectError(".floop exists but is not a directory.")
    return path


def projects_dir(root: Path) -> Path:
    """Return legacy projects directory without creating it."""
    return floop_dir(root) / "projects"


def clean_id(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip()).strip("-").lower()
    if not cleaned:
        raise FloopProjectError("Name cannot be empty.")
    return cleaned


def create_project(root: Path, name: str, *, title: str | None = None, server_project: str | None = None) -> LocalProject:
    ensure_workspace(root)
    project_id = clean_id(name)
    rows = _read_project_rows(root)
    if any(row["projectId"] == project_id for row in rows) or _legacy_project_path(root, project_id).exists():
        raise FloopProjectError(f"Project '{project_id}' already exists.")
    selected = "true" if not rows else ""
    row = {
        "projectId": project_id,
        "title": title or name.strip() or project_id,
        "serverProject": server_project or "",
        "selected": selected,
        "selectedVersion": "",
        "createdAt": _now(),
        "updatedAt": _now(),
    }
    rows.append(row)
    _write_project_rows(root, rows)
    path = _canonical_project_path(root, project_id)
    path.mkdir(parents=True, exist_ok=False)
    return _project_from_row(root, row)


def list_projects(root: Path) -> list[LocalProject]:
    rows = _read_project_rows(root)
    projects = [_project_from_row(root, row) for row in rows]
    indexed = {project.name for project in projects}
    legacy_base = projects_dir(root)
    if legacy_base.exists():
        for path in sorted(item for item in legacy_base.iterdir() if item.is_dir()):
            if path.name in indexed:
                continue
            metadata = _read_json(path / "project.json")
            projects.append(
                LocalProject(
                    name=str(metadata.get("name") or path.name),
                    title=str(metadata.get("title") or metadata.get("name") or path.name),
                    path=path,
                    server_project=_optional_str(metadata.get("serverProject")),
                    legacy=True,
                )
            )
    return projects


def get_project(root: Path, name: str | None = None) -> LocalProject:
    project_id = resolve_project_id(root, name)
    for project in list_projects(root):
        if project.name == project_id:
            return project
    raise FloopProjectError(f"Project '{project_id}' not found. Run 'floop projects create {project_id}'.")


def set_project_server(root: Path, name: str | None, server_project: str) -> LocalProject:
    clean_server_project = server_project.strip()
    if not clean_server_project:
        raise FloopProjectError("Server project cannot be empty.")
    project_id = resolve_project_id(root, name)
    rows = _read_project_rows(root)
    for row in rows:
        if row["projectId"] == project_id:
            row["serverProject"] = clean_server_project
            row["updatedAt"] = _now()
            _write_project_rows(root, rows)
            return _project_from_row(root, row)
    legacy_path = _legacy_project_path(root, project_id)
    if legacy_path.exists():
        metadata = _read_json(legacy_path / "project.json")
        metadata["name"] = str(metadata.get("name") or legacy_path.name)
        metadata["title"] = str(metadata.get("title") or metadata["name"])
        metadata["serverProject"] = clean_server_project
        metadata.setdefault("createdAt", _now())
        metadata["updatedAt"] = _now()
        (legacy_path / "project.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return LocalProject(metadata["name"], metadata["title"], legacy_path, clean_server_project, legacy=True)
    raise FloopProjectError(f"Project '{project_id}' not found. Run 'floop projects create {project_id}'.")


def select_project(root: Path, name: str) -> LocalProject:
    project_id = resolve_project_id(root, name)
    rows = _read_project_rows(root)
    matched: dict[str, str] | None = None
    for row in rows:
        row["selected"] = "true" if row["projectId"] == project_id else ""
        if row["projectId"] == project_id:
            row["updatedAt"] = _now()
            matched = row
    if not matched:
        raise FloopProjectError(f"Project '{project_id}' not found. Run 'floop projects create {project_id}'.")
    _write_project_rows(root, rows)
    return _project_from_row(root, matched)


def select_version(root: Path, project: str | None, version: str) -> LocalProject:
    project_id = resolve_project_id(root, project)
    version_id = resolve_version_id(root, project_id, version)
    rows = _read_project_rows(root)
    for row in rows:
        if row["projectId"] == project_id:
            row["selectedVersion"] = version_id
            row["updatedAt"] = _now()
            _write_project_rows(root, rows)
            return _project_from_row(root, row)
    raise FloopProjectError(f"Project '{project_id}' not found. Run 'floop projects create {project_id}'.")


def resolve_project_id(root: Path, name: str | None = None) -> str:
    if name:
        return clean_id(name)
    selected = [row["projectId"] for row in _read_project_rows(root) if _is_true(row.get("selected", ""))]
    if len(selected) == 1:
        return selected[0]
    if len(selected) > 1:  # pragma: no cover - _read_project_rows rejects this first.
        raise FloopProjectError("Multiple selected projects in .floop/projects.csv. Run 'floop projects use <project>'.")
    raise FloopProjectError("No selected project. Pass --project <project> or run 'floop projects use <project>'.")


def resolve_version_id(root: Path, project: str | None, version: str | None = None) -> str:
    project_id = resolve_project_id(root, project)
    if version:
        clean_version = clean_id(version)
        _ensure_version_exists(root, project_id, clean_version)
        return clean_version
    row = _project_row(root, project_id)
    selected_version = row.get("selectedVersion", "").strip()
    if selected_version:
        _ensure_version_exists(root, project_id, selected_version)
        return selected_version
    raise FloopProjectError("No selected version. Pass --version <version> or run 'floop versions use <version> --project <project>'.")


def resolve_project_dir(root: Path, name: str | None = None) -> Path:
    project_id = resolve_project_id(root, name)
    canonical = _canonical_project_path(root, project_id)
    if canonical.exists():
        return canonical
    legacy = _legacy_project_path(root, project_id)
    if legacy.exists():
        return legacy
    raise FloopProjectError(f"Project '{project_id}' not found. Run 'floop projects create {project_id}'.")


def create_version(
    root: Path,
    project: str | None,
    version: str,
    *,
    message: str = "",
    artifact_type: str = "custom",
    entrypoint: str = "index.html",
    source_url: str | None = None,
) -> LocalVersion:
    if source_url is not None:
        source_url = source_url.strip()
        try:
            parsed = urlsplit(source_url)
            _ = parsed.port  # Validate the optional port before saving metadata.
            if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.password is not None:
                raise ValueError("Invalid live URL")
            if len(source_url) > 2048 or any(character.isspace() for character in source_url):
                raise ValueError("Invalid live URL")
        except ValueError as exc:
            raise FloopProjectError("Provide a valid HTTPS URL without embedded credentials.") from exc
    project_id = resolve_project_id(root, project)
    project_path = resolve_project_dir(root, project_id)
    if project_path == _legacy_project_path(root, project_id):
        path = project_path / "versions" / clean_id(version)
    else:
        path = project_path / clean_id(version)
    clean_version = clean_id(version)
    if path.exists():
        raise FloopProjectError(f"Version '{clean_version}' already exists.")
    path.mkdir(parents=True)
    metadata = {
        "version": clean_version,
        "message": message,
        "artifactType": artifact_type.strip() or "custom",
        "entrypoint": entrypoint.strip() or "index.html",
        "createdAt": _now(),
    }
    if source_url:
        metadata.update(sourceType="url", sourceUrl=source_url, entrypoint="")
    legacy = project_path == _legacy_project_path(root, project_id)
    _write_version_metadata(path, metadata)
    if not legacy:
        select_version(root, project_id, clean_version)
    return _version_from_metadata(path, metadata, legacy=legacy)


def list_versions(root: Path, project: str | None = None) -> list[LocalVersion]:
    project_id = resolve_project_id(root, project)
    project_path = resolve_project_dir(root, project_id)
    if project_path == _legacy_project_path(root, project_id):
        versions_base = project_path / "versions"
    else:
        versions_base = project_path
    versions_base.mkdir(exist_ok=True)
    versions: list[LocalVersion] = []
    for path in sorted(item for item in versions_base.iterdir() if item.is_dir()):
        if path.name == "projects":
            continue
        versions.append(_version_from_path(path, legacy=project_path == _legacy_project_path(root, project_id)))
    return versions


def resolve_version_dir(root: Path, project: str | None = None, version: str | None = None) -> Path:
    project_id = resolve_project_id(root, project)
    version_id = resolve_version_id(root, project_id, version)
    canonical = _canonical_project_path(root, project_id) / version_id
    if canonical.exists():
        return canonical
    legacy = _legacy_project_path(root, project_id) / "versions" / version_id
    if legacy.exists():  # pragma: no cover - resolve_version_id already validated this.
        return legacy
    raise FloopProjectError(f"Version '{version_id}' not found for project '{project_id}'.")  # pragma: no cover


def version_source_url(version_dir: Path) -> str | None:
    """Return the URL of a locally registered live version, if any."""
    return _version_from_path(version_dir).source_url


def write_upload_cache(version_dir: Path, payload: dict) -> Path:
    return _write_version_cache(version_dir, UPLOAD_META, payload)


def write_comments_cache(version_dir: Path, payload: dict) -> Path:
    return _write_version_cache(version_dir, COMMENTS_META, payload)


def _write_version_cache(version_dir: Path, filename: str, payload: dict) -> Path:
    path = version_dir / filename
    data = dict(payload)
    data.setdefault("cachedAt", _now())
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _ensure_projects_csv(root: Path) -> Path:
    path = floop_dir(root) / PROJECTS_CSV
    if not path.exists():
        _write_project_rows(root, [])
    return path


def _read_project_rows(root: Path) -> list[dict[str, str]]:
    path = _ensure_projects_csv(root)
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != list(PROJECT_FIELDS):
            raise FloopProjectError(f"Invalid .floop/{PROJECTS_CSV}: expected headers {', '.join(PROJECT_FIELDS)}.")
        rows = [{field: (row.get(field) or "").strip() for field in PROJECT_FIELDS} for row in reader]
    seen: set[str] = set()
    selected = 0
    for row in rows:
        project_id = row["projectId"]
        if not project_id:
            raise FloopProjectError(f"Invalid .floop/{PROJECTS_CSV}: projectId cannot be empty.")
        if project_id in seen:
            raise FloopProjectError(f"Invalid .floop/{PROJECTS_CSV}: duplicate project id '{project_id}'.")
        seen.add(project_id)
        if _is_true(row["selected"]):
            selected += 1
    if selected > 1:
        raise FloopProjectError(f"Invalid .floop/{PROJECTS_CSV}: multiple selected projects.")
    return rows


def _write_project_rows(root: Path, rows: list[dict[str, str]]) -> None:
    path = floop_dir(root) / PROJECTS_CSV
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=PROJECT_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in PROJECT_FIELDS})


def _project_row(root: Path, project_id: str) -> dict[str, str]:
    for row in _read_project_rows(root):
        if row["projectId"] == project_id:
            return row
    raise FloopProjectError(f"Project '{project_id}' not found. Run 'floop projects create {project_id}'.")


def _project_from_row(root: Path, row: dict[str, str]) -> LocalProject:
    return LocalProject(
        name=row["projectId"],
        title=row["title"] or row["projectId"],
        path=_canonical_project_path(root, row["projectId"]),
        server_project=row["serverProject"] or None,
        selected=_is_true(row["selected"]),
        selected_version=row["selectedVersion"] or None,
    )


def _canonical_project_path(root: Path, project_id: str) -> Path:
    return floop_dir(root) / project_id


def _legacy_project_path(root: Path, project_id: str) -> Path:
    return floop_dir(root) / "projects" / project_id


def _ensure_version_exists(root: Path, project_id: str, version: str) -> None:
    canonical = _canonical_project_path(root, project_id) / version
    legacy = _legacy_project_path(root, project_id) / "versions" / version
    if canonical.exists() or legacy.exists():
        return
    raise FloopProjectError(f"Version '{version}' not found for project '{project_id}'.")


def _version_from_path(path: Path, *, legacy: bool = False) -> LocalVersion:
    metadata = _read_json(path / VERSION_META)
    if not metadata:
        metadata = _read_json(path / "version.json")
    return _version_from_metadata(path, metadata, legacy=legacy)


def _write_version_metadata(path: Path, metadata: dict) -> None:
    (path / VERSION_META).write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _version_from_metadata(path: Path, metadata: dict, *, legacy: bool = False) -> LocalVersion:
    return LocalVersion(
        version=str(metadata.get("version") or path.name),
        path=path,
        artifact_type=str(metadata.get("artifactType") or "custom"),
        entrypoint="" if metadata.get("sourceUrl") else str(metadata.get("entrypoint") or "index.html"),
        message=str(metadata.get("message") or ""),
        created_at=str(metadata.get("createdAt") or ""),
        legacy=legacy,
        source_url=metadata.get("sourceUrl"),
    )


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FloopProjectError(f"Invalid {path.name}: {exc}") from exc
    return data if isinstance(data, dict) else {}


def _optional_str(value: object) -> str | None:
    return str(value) if value else None


def _is_true(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
