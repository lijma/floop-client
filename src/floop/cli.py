"""floop-client CLI entry point."""

from __future__ import annotations

import json
import os
from pathlib import Path

import click

from floop import __version__
from floop.adapters import ADAPTERS, SUPPORTED_AGENTS
from floop.project import (
    FloopProjectError,
    create_project,
    create_version,
    ensure_workspace,
    get_project,
    list_projects,
    list_versions,
    resolve_version_dir,
    set_project_server,
)
from floop.review import (
    DEFAULT_SERVER_URL,
    ReviewError,
    create_review_archive,
    create_review_project,
    get_review_comments,
    get_review_env,
    list_review_projects,
    list_review_versions,
    normalize_server_url,
    save_review_env,
    update_comment_status,
    upload_review,
    write_review_env_template,
)


PROJECT_DIR_HELP = "Workspace root directory. Defaults to the current directory; floop only uses <root>/.floop."


@click.group()
@click.version_option(__version__, prog_name="floop")
def main():
    """floop-client — project/version review loop for AI artifacts."""


@main.command()
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def init(project_dir: Path):
    """Initialize a floop-client workspace."""
    root = project_dir.resolve()
    created = ensure_workspace(root)
    if not created:
        click.secho("⚠ .floop/ already exists, skipping initialization.", fg="yellow")
        return
    click.secho("✓ floop-client workspace initialized", fg="green", bold=True)
    click.echo("  .floop/config.json")
    click.echo("  .floop/projects/")
    click.echo("  .floop/floop.env")


@main.command()
@click.argument("agent", type=click.Choice(SUPPORTED_AGENTS, case_sensitive=False))
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def enable(agent: str, project_dir: Path):
    """Install floop-client review skills into an AI agent platform."""
    root = project_dir.resolve()
    adapter = ADAPTERS[agent]()
    created = adapter.install(root)
    click.secho(f"✓ floop skills installed for {agent}", fg="green", bold=True)
    for path in created:
        click.echo(f"  {path.relative_to(root)}")


@main.group(invoke_without_command=True)
@click.pass_context
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
def projects(ctx: click.Context, project_dir: Path, json_output: bool):
    """List or create local floop artifact projects."""
    if ctx.invoked_subcommand is not None:
        return
    _projects_list(project_dir, json_output)


@projects.command("list")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
def projects_list_cmd(project_dir: Path, json_output: bool):
    """List local floop projects."""
    _projects_list(project_dir, json_output)


@projects.command("create")
@click.argument("name")
@click.option("--title", default=None, help="Human-readable project title.")
@click.option("--server-project", default=None, help="Optional floop-server project id/key.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def projects_create_cmd(name: str, title: str | None, server_project: str | None, project_dir: Path):
    """Create .floop/projects/<project>/."""
    try:
        project = create_project(project_dir.resolve(), name, title=title, server_project=server_project)
    except FloopProjectError as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Project '{project.name}' created", fg="green", bold=True)
    click.echo(f"  {project.path.relative_to(project_dir.resolve())}")


@main.group(name="project")
def project_group():
    """Alias for project commands."""


project_group.add_command(projects_list_cmd, "list")
project_group.add_command(projects_create_cmd, "create")


def _projects_list(project_dir: Path, json_output: bool) -> None:
    try:
        projects_data = [project.to_dict() for project in list_projects(project_dir.resolve())]
    except FloopProjectError as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    if json_output:
        click.echo(json.dumps({"projects": projects_data}, indent=2, ensure_ascii=False))
        return
    if not projects_data:
        click.echo("No projects found. Run 'floop projects create <name>'.")
        return
    for item in projects_data:
        title = item.get("title") or item["name"]
        suffix = f"  server={item['serverProject']}" if item.get("serverProject") else ""
        click.echo(f"  {item['name']}  {title}{suffix}")


@main.group(invoke_without_command=True)
@click.pass_context
@click.option("--project", default=None, help="Local floop project name.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
def versions(ctx: click.Context, project: str | None, project_dir: Path, json_output: bool):
    """List or create local project versions."""
    if ctx.invoked_subcommand is not None:
        return
    if not project:
        click.secho("✗ Missing option '--project'.", fg="red", err=True)
        raise SystemExit(2)
    _versions_list(project_dir, project, json_output)


@versions.command("list")
@click.option("--project", required=True, help="Local floop project name.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
def versions_list_cmd(project: str, project_dir: Path, json_output: bool):
    """List local versions for a project."""
    _versions_list(project_dir, project, json_output)


@versions.command("create")
@click.argument("version")
@click.option("--project", required=True, help="Local floop project name.")
@click.option("--message", "-m", default="", help="Version note.")
@click.option("--artifact-type", default="custom", help="Artifact owner/type, e.g. fppt or fdesign.")
@click.option("--entrypoint", default="index.html", help="Entrypoint inside the version directory.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def versions_create_cmd(
    version: str,
    project: str,
    message: str,
    artifact_type: str,
    entrypoint: str,
    project_dir: Path,
):
    """Create .floop/projects/<project>/versions/<version>/ for an artifact service to fill."""
    try:
        created = create_version(
            project_dir.resolve(),
            project,
            version,
            message=message,
            artifact_type=artifact_type,
            entrypoint=entrypoint,
        )
    except FloopProjectError as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Version '{created.version}' created", fg="green", bold=True)
    click.echo(f"  {created.path.relative_to(project_dir.resolve())}")
    click.echo("  next: let fppt/fdesign copy artifact files into this directory")


@main.group(name="version")
def version_group():
    """Alias for version commands."""


version_group.add_command(versions_list_cmd, "list")
version_group.add_command(versions_create_cmd, "create")


def _versions_list(project_dir: Path, project: str, json_output: bool) -> None:
    try:
        data = [version.to_dict() for version in list_versions(project_dir.resolve(), project)]
    except FloopProjectError as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    if json_output:
        click.echo(json.dumps({"versions": data}, indent=2, ensure_ascii=False))
        return
    if not data:
        click.echo("No versions found. Run 'floop versions create <version> --project <project>'.")
        return
    for item in data:
        suffix = f"  {item['message']}" if item.get("message") else ""
        click.echo(f"  {item['version']}  {item.get('artifactType', 'custom')}  {item.get('entrypoint', 'index.html')}{suffix}")


@main.group(invoke_without_command=True)
@click.pass_context
def review(ctx: click.Context):
    """Configure review server and upload local versions."""
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@review.command("set")
@click.option("--project", default=None, help="Local floop project to bind to the selected floop-server project.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--server-url", default=DEFAULT_SERVER_URL, help="floop-server base URL.")
@click.option("--api-key", default=None, help="floop API key. Defaults to FLOOP_API_KEY.")
@click.option("--server-project", default=None, help="Use an existing floop-server project id/key.")
@click.option("--project-name", default=None, help="Create/select server project by name when needed.")
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
@click.option("--timeout", type=int, default=60, help="HTTP timeout in seconds.")
def review_set_cmd(
    project: str | None,
    project_dir: Path,
    server_url: str,
    api_key: str | None,
    server_project: str | None,
    project_name: str | None,
    json_output: bool,
    timeout: int,
):
    """Configure floop-server URL, API key, and default server project."""
    root = project_dir.resolve()
    try:
        ensure_workspace(root)
        resolved_server = normalize_server_url(server_url)
        resolved_api_key = api_key or os.environ.get("FLOOP_API_KEY")
        if not resolved_api_key:
            write_review_env_template(root, server_url=resolved_server)
            resolved_api_key = click.prompt("floop API key", hide_input=True)
        projects_data = list_review_projects(server_url=resolved_server, api_key=resolved_api_key, timeout=timeout)
        active_projects = [item for item in projects_data if item.get("status") != "suspended"]
        selected = None
        if server_project:
            selected = next((item for item in projects_data if item.get("id") == server_project), {"id": server_project, "name": server_project})
        elif len(active_projects) == 1:
            selected = active_projects[0]
        elif not active_projects:
            selected = create_review_project(
                server_url=resolved_server,
                api_key=resolved_api_key,
                name=project_name or root.name or "Floop Project",
                timeout=timeout,
            )
        else:
            for index, item in enumerate(active_projects, start=1):
                click.echo(f"  {index}. {item.get('name') or 'Untitled'} ({item.get('id')})")
            choice = click.prompt("Choose project", type=click.IntRange(1, len(active_projects)))
            selected = active_projects[choice - 1]
        bound_project = set_project_server(root, project, str(selected["id"])) if project else None
        env_path = save_review_env(root, resolved_server, resolved_api_key)
    except (ReviewError, FloopProjectError) as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc

    payload = {
        "serverUrl": resolved_server,
        "serverProject": str(selected["id"]),
        "projectName": selected.get("name"),
        "localProject": bound_project.name if bound_project else None,
        "envPath": str(env_path.relative_to(root)),
    }
    if json_output:
        click.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    click.secho("✓ floop review settings saved", fg="green", bold=True)
    click.echo(f"  server: {resolved_server}")
    click.echo(f"  project: {payload['projectName'] or payload['serverProject']}")
    if bound_project:
        click.echo(f"  local binding: {bound_project.name} -> {bound_project.server_project}")


@review.command("upload")
@click.option("--project", required=True, help="Local floop project name.")
@click.option("--version", required=True, help="Local floop version name.")
@click.option("--server-url", default=None, help="Override floop-server base URL.")
@click.option("--server-project", default=None, help="Override floop-server project id/key.")
@click.option("--api-key", default=None, help="Override floop API key.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
@click.option("--timeout", type=int, default=60, help="HTTP upload timeout in seconds.")
def review_upload_cmd(
    project: str,
    version: str,
    server_url: str | None,
    server_project: str | None,
    api_key: str | None,
    project_dir: Path,
    json_output: bool,
    timeout: int,
):
    """Upload a local .floop project version to floop-server."""
    root = project_dir.resolve()
    try:
        env_server, env_api_key = get_review_env(root)
        resolved_server = normalize_server_url(server_url or env_server or DEFAULT_SERVER_URL)
        local_project = get_project(root, project)
        resolved_project = server_project or local_project.server_project
        resolved_api_key = api_key or env_api_key or os.environ.get("FLOOP_API_KEY")
        if not resolved_project or not resolved_api_key:
            env_path = write_review_env_template(root, server_url=resolved_server, api_key=resolved_api_key)
            payload = {
                "status": "setup_required",
                "uploaded": False,
                "envPath": str(env_path.relative_to(root)),
                "missing": [name for name, value in {"localProject.serverProject": resolved_project, "FLOOP_API_KEY": resolved_api_key}.items() if not value],
                "nextCommand": f"floop review set --project {project}",
            }
            if json_output:
                click.echo(json.dumps(payload, indent=2, ensure_ascii=False))
                return
            click.secho("⚠ floop review setup required", fg="yellow")
            click.echo(f"NEXT: run 'floop review set --project {project}'.")
            return
        version_dir = resolve_version_dir(root, project, version)
        archive = create_review_archive(version_dir)
        result = upload_review(
            server_url=resolved_server,
            project_key=resolved_project,
            api_key=resolved_api_key,
            archive_bytes=archive,
            version_label=version,
            timeout=timeout,
        )
    except (ReviewError, FloopProjectError) as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    payload = {
        "uploaded": True,
        "serverUrl": resolved_server,
        "serverProject": resolved_project,
        "localProject": project,
        "version": version,
        "versionId": result.get("versionId"),
        "previewUrl": result.get("previewUrl"),
        "shareUrl": result.get("shareUrl"),
    }
    if json_output:
        click.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    click.secho("✓ Review version uploaded", fg="green", bold=True)
    click.echo(f"  version: {version}")
    click.echo(f"  share: {payload['shareUrl']}")


@main.command("comments")
@click.option("--project", default=None, help="Local floop project whose server binding should be used.")
@click.option("--version-id", required=True, help="floop-server version id.")
@click.option("--server-url", default=None, help="Override floop-server base URL.")
@click.option("--server-project", default=None, help="Override floop-server project id/key.")
@click.option("--api-key", default=None, help="Override floop API key.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
@click.option("--timeout", type=int, default=30, help="HTTP timeout in seconds.")
def comments_cmd(
    project: str | None,
    version_id: str,
    server_url: str | None,
    server_project: str | None,
    api_key: str | None,
    project_dir: Path,
    json_output: bool,
    timeout: int,
):
    """Fetch comments for a floop-server version."""
    root = project_dir.resolve()
    try:
        resolved_server, resolved_project, resolved_api_key = _resolve_review_settings(root, server_url, server_project, api_key, project)
        comments = get_review_comments(
            server_url=resolved_server,
            project_key=resolved_project,
            version_id=version_id,
            api_key=resolved_api_key,
            timeout=timeout,
        )
    except (ReviewError, FloopProjectError) as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    if json_output:
        click.echo(json.dumps({"comments": comments}, indent=2, ensure_ascii=False))
        return
    if not comments:
        click.echo("No comments found.")
        return
    for item in comments:
        click.echo(f"  {item.get('id')} [{item.get('status', 'open')}] {item.get('body') or item.get('text') or ''}")


@main.command("resolve")
@click.argument("comment_id")
@click.option("--project", default=None, help="Local floop project whose server binding should be used.")
@click.option("--version-id", required=True, help="floop-server version id.")
@click.option("--status", type=click.Choice(["open", "in_review", "resolved"]), default="resolved", help="New comment status.")
@click.option("--server-url", default=None, help="Override floop-server base URL.")
@click.option("--server-project", default=None, help="Override floop-server project id/key.")
@click.option("--api-key", default=None, help="Override floop API key.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
@click.option("--timeout", type=int, default=30, help="HTTP timeout in seconds.")
def resolve_cmd(
    comment_id: str,
    project: str | None,
    version_id: str,
    status: str,
    server_url: str | None,
    server_project: str | None,
    api_key: str | None,
    project_dir: Path,
    json_output: bool,
    timeout: int,
):
    """Update a comment status after the artifact owner fixes feedback."""
    root = project_dir.resolve()
    try:
        resolved_server, resolved_project, resolved_api_key = _resolve_review_settings(root, server_url, server_project, api_key, project)
        comment = update_comment_status(
            server_url=resolved_server,
            project_key=resolved_project,
            version_id=version_id,
            comment_id=comment_id,
            status=status,
            api_key=resolved_api_key,
            timeout=timeout,
        )
    except (ReviewError, FloopProjectError) as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    if json_output:
        click.echo(json.dumps({"comment": comment}, indent=2, ensure_ascii=False))
        return
    click.secho(f"✓ Comment '{comment_id}' updated to {status}", fg="green", bold=True)


@main.command()
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--port", type=int, default=0, help="Port number; default auto-assigns a free port.")
def preview(project_dir: Path, port: int):
    """Preview local floop projects and versions."""
    import http.server
    import socket

    from floop.preview import create_preview_request_handler

    root = project_dir.resolve()
    try:
        ensure_workspace(root)
    except FloopProjectError as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    handler = create_preview_request_handler(root / ".floop")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", port))
        chosen_port = sock.getsockname()[1]
    server = http.server.HTTPServer(("127.0.0.1", chosen_port), handler)
    click.secho("floop-client preview server", fg="green", bold=True)
    click.echo(f"  http://127.0.0.1:{chosen_port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        click.echo("\nServer stopped.")


def _resolve_review_settings(
    project_dir: Path,
    server_url: str | None,
    server_project: str | None,
    api_key: str | None,
    local_project: str | None = None,
) -> tuple[str, str, str]:
    env_server, env_api_key = get_review_env(project_dir)
    resolved_server = normalize_server_url(server_url or env_server or DEFAULT_SERVER_URL)
    local_binding = get_project(project_dir, local_project).server_project if local_project else None
    resolved_project = server_project or local_binding
    resolved_api_key = api_key or env_api_key or os.environ.get("FLOOP_API_KEY")
    missing = []
    if not resolved_project:
        missing.append("localProject.serverProject or --server-project")
    if not resolved_api_key:
        missing.append("FLOOP_API_KEY")
    if missing:
        if local_project:
            next_step = f"Run 'floop review set --project {local_project}'."
        else:
            next_step = "Pass --project <local-project> or --server-project <server-project>."
        raise ReviewError(f"Review setup required. Missing: {', '.join(missing)}. {next_step}")
    return resolved_server, resolved_project, resolved_api_key


if __name__ == "__main__":
    main()  # pragma: no cover
