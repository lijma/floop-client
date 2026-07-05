"""Local floop-client project/version workspace management."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from floop import __version__


class FloopProjectError(RuntimeError):
    """Raised for local project/version workspace problems."""


@dataclass(frozen=True)
class LocalProject:
    name: str
    title: str
    path: Path
    server_project: str | None = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "title": self.title,
            "path": str(self.path),
            "serverProject": self.server_project,
        }


@dataclass(frozen=True)
class LocalVersion:
    version: str
    path: Path
    artifact_type: str
    entrypoint: str
    message: str = ""
    created_at: str = ""

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "path": str(self.path),
            "artifactType": self.artifact_type,
            "entrypoint": self.entrypoint,
            "message": self.message,
            "createdAt": self.created_at,
        }


def ensure_workspace(root: Path) -> bool:
    """Ensure .floop exists. Return True when created."""
    floop_dir = root / ".floop"
    if floop_dir.exists():
        if not floop_dir.is_dir():
            raise FloopProjectError(".floop exists but is not a directory.")
        (floop_dir / "projects").mkdir(parents=True, exist_ok=True)
        return False
    (floop_dir / "projects").mkdir(parents=True)
    (floop_dir / "cache").mkdir()
    (floop_dir / "config.json").write_text(
        json.dumps({"version": __version__, "client": "floop-client"}, indent=2) + "\n",
        encoding="utf-8",
    )
    (floop_dir / "floop.env").write_text(
        "# floop review settings. Use `floop review set`; do not edit by hand.\n"
        "FLOOP_SERVER_URL=https://floop-server.vercel.app\n"
        "FLOOP_API_KEY=flp_...\n",
        encoding="utf-8",
    )
    (floop_dir / ".gitignore").write_text("/floop.env\n/cache/\n", encoding="utf-8")
    return True


def projects_dir(root: Path) -> Path:
    floop_dir = root / ".floop"
    if not floop_dir.exists():
        raise FloopProjectError(".floop/ not found. Run 'floop init' first.")
    path = floop_dir / "projects"
    path.mkdir(parents=True, exist_ok=True)
    return path


def clean_id(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "-", value.strip()).strip("-").lower()
    if not cleaned:
        raise FloopProjectError("Name cannot be empty.")
    return cleaned


def create_project(root: Path, name: str, *, title: str | None = None, server_project: str | None = None) -> LocalProject:
    ensure_workspace(root)
    clean_name = clean_id(name)
    path = projects_dir(root) / clean_name
    if path.exists():
        raise FloopProjectError(f"Project '{clean_name}' already exists.")
    (path / "versions").mkdir(parents=True)
    metadata = {
        "name": clean_name,
        "title": title or name.strip() or clean_name,
        "serverProject": server_project,
        "createdAt": _now(),
    }
    (path / "project.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return LocalProject(clean_name, metadata["title"], path, server_project)


def list_projects(root: Path) -> list[LocalProject]:
    base = projects_dir(root)
    projects: list[LocalProject] = []
    for path in sorted(item for item in base.iterdir() if item.is_dir()):
        metadata = _read_json(path / "project.json")
        projects.append(
            LocalProject(
                name=str(metadata.get("name") or path.name),
                title=str(metadata.get("title") or metadata.get("name") or path.name),
                path=path,
                server_project=metadata.get("serverProject"),
            )
        )
    return projects


def get_project(root: Path, name: str) -> LocalProject:
    path = resolve_project_dir(root, name)
    metadata = _read_json(path / "project.json")
    return LocalProject(
        name=str(metadata.get("name") or path.name),
        title=str(metadata.get("title") or metadata.get("name") or path.name),
        path=path,
        server_project=metadata.get("serverProject"),
    )


def set_project_server(root: Path, name: str, server_project: str) -> LocalProject:
    clean_server_project = server_project.strip()
    if not clean_server_project:
        raise FloopProjectError("Server project cannot be empty.")
    path = resolve_project_dir(root, name)
    metadata = _read_json(path / "project.json")
    metadata["name"] = str(metadata.get("name") or path.name)
    metadata["title"] = str(metadata.get("title") or metadata["name"])
    metadata["serverProject"] = clean_server_project
    metadata.setdefault("createdAt", _now())
    metadata["updatedAt"] = _now()
    (path / "project.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return LocalProject(metadata["name"], metadata["title"], path, clean_server_project)


def resolve_project_dir(root: Path, name: str) -> Path:
    clean_name = clean_id(name)
    path = projects_dir(root) / clean_name
    if not path.exists():
        raise FloopProjectError(f"Project '{clean_name}' not found. Run 'floop projects create {clean_name}'.")
    return path


def create_version(
    root: Path,
    project: str,
    version: str,
    *,
    message: str = "",
    artifact_type: str = "custom",
    entrypoint: str = "index.html",
) -> LocalVersion:
    project_path = resolve_project_dir(root, project)
    clean_version = clean_id(version)
    path = project_path / "versions" / clean_version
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
    (path / "version.json").write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return _version_from_metadata(path, metadata)


def list_versions(root: Path, project: str) -> list[LocalVersion]:
    project_path = resolve_project_dir(root, project)
    versions_base = project_path / "versions"
    versions_base.mkdir(exist_ok=True)
    return [_version_from_path(path) for path in sorted(item for item in versions_base.iterdir() if item.is_dir())]


def resolve_version_dir(root: Path, project: str, version: str) -> Path:
    clean_version = clean_id(version)
    project_path = resolve_project_dir(root, project)
    path = project_path / "versions" / clean_version
    if not path.exists():
        raise FloopProjectError(f"Version '{clean_version}' not found for project '{project}'.")
    return path


def _version_from_path(path: Path) -> LocalVersion:
    metadata = _read_json(path / "version.json")
    return _version_from_metadata(path, metadata)


def _version_from_metadata(path: Path, metadata: dict) -> LocalVersion:
    return LocalVersion(
        version=str(metadata.get("version") or path.name),
        path=path,
        artifact_type=str(metadata.get("artifactType") or "custom"),
        entrypoint=str(metadata.get("entrypoint") or "index.html"),
        message=str(metadata.get("message") or ""),
        created_at=str(metadata.get("createdAt") or ""),
    )


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FloopProjectError(f"Invalid {path.name}: {exc}") from exc
    return data if isinstance(data, dict) else {}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
