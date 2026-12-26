"""floop-client CLI entry point."""

from __future__ import annotations

import json
import os
import urllib.error
from pathlib import Path

import click

from floop import __version__
from floop.auth import CredentialStoreError, authorize, get_access_token
from floop.adapters import ADAPTERS, SUPPORTED_AGENTS
from floop.project import (
    FloopProjectError,
    create_project,
    create_version,
    ensure_workspace,
    get_project,
    list_projects,
    list_versions,
    resolve_project_id,
    resolve_version_id,
    resolve_version_dir,
    select_project,
    select_version,
    set_project_server,
    write_comments_cache,
    write_upload_cache,
    version_source_url,
)
from floop.review import (
    DEFAULT_SERVER_URL,
    ReviewError,
    create_review_archive,
    create_review_project,
    sdk_feedback_request,
    download_sdk_feedback_attachment,
    update_sdk_feedback_status,
    get_review_comments,
    get_review_env,
    list_review_projects,
    list_review_versions,
    normalize_server_url,
    save_review_env,
    save_review_server,
    update_comment_status,
    upload_review,
    publish_url_review,
    write_review_env_template,
)


PROJECT_DIR_HELP = "Workspace root directory. Defaults to the current directory; floop only uses <root>/.floop."


@click.group()
@click.version_option(__version__, prog_name="floop")
def main():
    """floop-client — project/version upload and comment loop."""


@main.command()
@click.option("--server-url", default=None, help="Floop Server URL. Defaults to the workspace server or Floop SaaS.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def login(server_url: str | None, project_dir: Path):
    """Authorize this CLI in your browser."""
    def show_request(url: str, user_code: str):
        click.echo(f"Open {url} and sign in to Floop.")
        click.echo(f"Confirm the code in your browser: {user_code}")

    try:
        resolved_server = normalize_server_url(server_url or get_review_env(project_dir)[0] or DEFAULT_SERVER_URL)
        authorize(resolved_server, show_request)
    except ReviewError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Authorized Floop CLI for {resolved_server}.")


@main.command()
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--server-url", default=None, help="Initial floop-server URL to write to .floop/floop.env.")
@click.option("--api-key", default=None, help="Initial floop API key to write to .floop/floop.env. Defaults to FLOOP_API_KEY.")
def init(project_dir: Path, server_url: str | None, api_key: str | None):
    """Initialize a floop-client workspace."""
    root = project_dir.resolve()
    try:
        created = ensure_workspace(root)
        env_api_key = api_key or os.environ.get("FLOOP_API_KEY")
        if server_url or env_api_key:
            resolved_server = normalize_server_url(server_url or get_review_env(root)[0] or DEFAULT_SERVER_URL)
            if env_api_key:
                save_review_env(root, resolved_server, env_api_key)
            else:
                write_review_env_template(root, server_url=resolved_server)
    except (ReviewError, FloopProjectError) as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    if created:
        click.secho("✓ floop-client workspace initialized", fg="green", bold=True)
    else:
        click.secho("⚠ .floop/ already exists, updated initialization settings.", fg="yellow")
    click.echo("  .floop/floop.env")
    click.echo("  .floop/projects.csv")
    if server_url or env_api_key:
        click.echo("  server settings saved")


@main.command()
@click.argument("agent", type=click.Choice(SUPPORTED_AGENTS, case_sensitive=False))
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def enable(agent: str, project_dir: Path):
    """Install the floop skill into an AI agent platform."""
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
    """List, create, or select local floop projects."""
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
    """Create .floop/<project>/."""
    try:
        project = create_project(project_dir.resolve(), name, title=title, server_project=server_project)
    except FloopProjectError as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Project '{project.name}' created", fg="green", bold=True)
    click.echo(f"  {project.path.relative_to(project_dir.resolve())}")


@projects.command("use")
@click.argument("name")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def projects_use_cmd(name: str, project_dir: Path):
    """Select the default local floop project."""
    try:
        project = select_project(project_dir.resolve(), name)
    except FloopProjectError as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Project '{project.name}' selected", fg="green", bold=True)


@main.group(name="project")
def project_group():
    """Alias for project commands."""


project_group.add_command(projects_list_cmd, "list")
project_group.add_command(projects_create_cmd, "create")
project_group.add_command(projects_use_cmd, "use")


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
        selected = "*" if item.get("selected") else " "
        suffix = f"  server={item['serverProject']}" if item.get("serverProject") else ""
        version = f"  version={item['selectedVersion']}" if item.get("selectedVersion") else ""
        legacy = "  legacy" if item.get("legacy") else ""
        click.echo(f"{selected} {item['name']}  {title}{suffix}{version}{legacy}")


@main.group(invoke_without_command=True)
@click.pass_context
@click.option("--project", default=None, help="Local floop project name.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
def versions(ctx: click.Context, project: str | None, project_dir: Path, json_output: bool):
    """List or create local project versions."""
    if ctx.invoked_subcommand is not None:
        return
    _versions_list(project_dir, project, json_output)


@versions.command("list")
@click.option("--project", default=None, help="Local floop project name.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
def versions_list_cmd(project: str, project_dir: Path, json_output: bool):
    """List local versions for a project."""
    _versions_list(project_dir, project, json_output)


@versions.command("create")
@click.argument("version")
@click.option("--project", required=True, help="Local floop project name.")
@click.option("--message", "-m", default="", help="Version note.")
@click.option("--artifact-type", default="custom", help="Artifact owner/type.")
@click.option("--entrypoint", default=None, help="Entrypoint inside the version directory.")
@click.option("--url", default=None, help="Register a live HTTPS URL instead of static files.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def versions_create_cmd(
    version: str,
    project: str,
    message: str,
    artifact_type: str,
    entrypoint: str | None,
    url: str | None,
    project_dir: Path,
):
    """Create a static or live URL version."""
    try:
        if url is not None and entrypoint is not None:
            raise FloopProjectError("--url and --entrypoint are mutually exclusive.")
        created = create_version(
            project_dir.resolve(),
            project,
            version,
            message=message,
            artifact_type=artifact_type,
            entrypoint=entrypoint or "index.html",
            source_url=url,
        )
    except FloopProjectError as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Version '{created.version}' created", fg="green", bold=True)
    click.echo(f"  {created.path.relative_to(project_dir.resolve())}")
    click.echo("  next: run floop review upload" if created.source_url else "  next: put uploadable files in this directory")


@versions.command("use")
@click.argument("version")
@click.option("--project", default=None, help="Local floop project name.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
def versions_use_cmd(version: str, project: str | None, project_dir: Path):
    """Select the default version for a local project."""
    try:
        selected = select_version(project_dir.resolve(), project, version)
    except FloopProjectError as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    click.secho(f"✓ Version '{selected.selected_version}' selected for project '{selected.name}'", fg="green", bold=True)


@main.group(name="version")
def version_group():
    """Alias for version commands."""


version_group.add_command(versions_list_cmd, "list")
version_group.add_command(versions_create_cmd, "create")
version_group.add_command(versions_use_cmd, "use")


def _versions_list(project_dir: Path, project: str | None, json_output: bool) -> None:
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
    """Configure server access and upload local versions."""
    if ctx.invoked_subcommand is None:
        click.echo(ctx.get_help())


@review.command("set")
@click.option("--project", default=None, help="Local floop project to bind to the selected floop-server project.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--server-url", default=None, help="floop-server base URL. Defaults to existing env or confirmed floop SaaS.")
@click.option("--api-key", default=None, help="floop API key. Defaults to FLOOP_API_KEY.")
@click.option("--server-project", default=None, help="Use an existing floop-server project id/key.")
@click.option("--project-name", default=None, help="Select an active server project by exact name, or create it if absent.")
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
@click.option("--timeout", type=int, default=60, help="HTTP timeout in seconds.")
def review_set_cmd(
    project: str | None,
    project_dir: Path,
    server_url: str | None,
    api_key: str | None,
    server_project: str | None,
    project_name: str | None,
    json_output: bool,
    timeout: int,
):
    """Bind a local project to a Floop Server project."""
    root = project_dir.resolve()
    try:
        ensure_workspace(root)
        env_server, env_api_key = get_review_env(root)
        resolved_server = _resolve_review_set_server(server_url, env_server, json_output=json_output)
        resolved_api_key = _review_credential(resolved_server, env_server, env_api_key, api_key)
        if not resolved_api_key:
            raise ReviewError(
                f"Run 'floop login --server-url {resolved_server}', then retry project setup. "
                "For CI or legacy servers, supply --api-key or FLOOP_API_KEY."
            )
        projects_data = list_review_projects(server_url=resolved_server, api_key=resolved_api_key, timeout=timeout)
        active_projects = [item for item in projects_data if item.get("status") != "suspended"]
        selected = None
        if server_project:
            selected = next((item for item in projects_data if item.get("id") == server_project), {"id": server_project, "name": server_project})
        elif project_name is not None:
            clean_project_name = project_name.strip()
            if not clean_project_name:
                raise ReviewError("Project name cannot be empty.")
            selected = next((item for item in active_projects if item.get("name") == clean_project_name), None)
            if selected is None:
                selected = create_review_project(
                    server_url=resolved_server,
                    api_key=resolved_api_key,
                    name=clean_project_name,
                    timeout=timeout,
                )
        elif len(active_projects) == 1:
            selected = active_projects[0]
        elif not active_projects:
            selected = create_review_project(
                server_url=resolved_server,
                api_key=resolved_api_key,
                name=root.name or "Floop Project",
                timeout=timeout,
            )
        else:
            for index, item in enumerate(active_projects, start=1):
                click.echo(f"  {index}. {item.get('name') or 'Untitled'} ({item.get('id')})")
            choice = click.prompt("Choose project", type=click.IntRange(1, len(active_projects)))
            selected = active_projects[choice - 1]
        bound_project = set_project_server(root, project, str(selected["id"])) if project else None
        if resolved_api_key.startswith("flc_"):
            env_path = save_review_server(root, resolved_server, env_api_key if env_server == resolved_server else None)
        else:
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
@click.option("--project", default=None, help="Local floop project name.")
@click.option("--version", default=None, help="Local floop version name.")
@click.option("--server-url", default=None, help="Override floop-server base URL.")
@click.option("--server-project", default=None, help="Override floop-server project id/key.")
@click.option("--api-key", default=None, help="Override floop API key.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
@click.option("--timeout", type=int, default=60, help="HTTP upload timeout in seconds.")
def review_upload_cmd(
    project: str | None,
    version: str | None,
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
        local_project_id = resolve_project_id(root, project)
        local_version_id = resolve_version_id(root, local_project_id, version)
        local_project = get_project(root, local_project_id)
        resolved_project = server_project or local_project.server_project
        resolved_api_key = _review_credential(resolved_server, env_server, env_api_key, api_key)
        if not resolved_project or not resolved_api_key:
            env_path = root / ".floop" / "floop.env"
            next_command = f"floop review set --project {local_project_id}"
            if not resolved_api_key:
                next_command = f"floop login --server-url {resolved_server}"
            payload = {
                "status": "setup_required",
                "uploaded": False,
                "envPath": str(env_path.relative_to(root)),
                "missing": [name for name, value in {"localProject.serverProject": resolved_project, "authorization": resolved_api_key}.items() if not value],
                "nextCommand": next_command,
            }
            if json_output:
                click.echo(json.dumps(payload, indent=2, ensure_ascii=False))
                return
            click.secho("⚠ floop review setup required", fg="yellow")
            click.echo(f"NEXT: run '{next_command}'.")
            return
        version_dir = resolve_version_dir(root, local_project_id, local_version_id)
        source_url = version_source_url(version_dir)
        if source_url:
            result = publish_url_review(
                server_url=resolved_server,
                project_key=resolved_project,
                api_key=resolved_api_key,
                source_url=source_url,
                version_label=local_version_id,
                timeout=timeout,
            )
        else:
            archive = create_review_archive(version_dir)
            result = upload_review(
                server_url=resolved_server,
                project_key=resolved_project,
                api_key=resolved_api_key,
                archive_bytes=archive,
                version_label=local_version_id,
                timeout=timeout,
            )
        result.pop("shareUrl", None)
        write_upload_cache(
            version_dir,
            {
                "serverUrl": resolved_server,
                "serverProject": resolved_project,
                "localProject": local_project_id,
                "version": local_version_id,
                "result": result,
            },
        )
    except (ReviewError, FloopProjectError) as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    payload = {
        "uploaded": True,
        "serverUrl": resolved_server,
        "serverProject": resolved_project,
        "localProject": local_project_id,
        "version": local_version_id,
        "versionId": result.get("versionId"),
        "previewUrl": result.get("previewUrl"),
    }
    if json_output:
        click.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    click.secho("✓ Review version uploaded", fg="green", bold=True)
    click.echo(f"  version: {local_version_id}")
    click.echo(f"  preview: {payload['previewUrl']}")
    click.echo("  share: open the preview UI and click Share")


def _legacy_comment(item: dict, source: str) -> dict:
    """Map the original server responses to the owner comment model."""
    sdk = source == "sdk"
    context = item.get("context") or {}
    exception = (item.get("exception") or context.get("floopError")) if sdk else None
    return {
        **item,
        "id": "sdk:" + item["feedbackId"] if sdk else item.get("id"),
        "type": ("error" if exception else "feedback") if sdk else "comment",
        "source": source, "context": context, "exception": exception,
        "body": item.get("body") or item.get("text", ""),
        "status": item.get("status", "open"), "createdAt": item.get("createdAt"),
        "parentId": item.get("parentId"), "anchor": item.get("anchor") or item.get("selection"),
        "attachments": [{k: v for k, v in attachment.items() if k in ("id", "contentType", "bytes")}
                        for attachment in item.get("attachments", [])],
    }


class CommentsGroup(click.Group):
    """Keep the original option-only list syntax alongside named subcommands."""

    def parse_args(self, ctx, args):
        if args and args[0].startswith("-") and args[0] != "--help":
            args = ["list", *args]
        return super().parse_args(ctx, args)


@main.group("comments", cls=CommentsGroup)
def comments_group():
    """List UI and SDK feedback with --version-id ID, or resolve an item."""


@comments_group.command("list")
@click.option("--source", type=click.Choice(["all", "ui", "sdk"]), default="all", show_default=True)
@click.option("--project", default=None, help="Local floop project whose server binding should be used.")
@click.option("--version-id", required=True, help="floop-server version id.")
@click.option("--version", default=None, help="Local floop version for comment cache.")
@click.option("--server-url", default=None, help="Override floop-server base URL.")
@click.option("--server-project", default=None, help="Override floop-server project id/key.")
@click.option("--api-key", default=None, help="Override floop API key.")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".", help=PROJECT_DIR_HELP)
@click.option("--json-output", is_flag=True, default=False, help="Output structured JSON.")
@click.option("--timeout", type=int, default=30, help="HTTP timeout in seconds.")
def comments_cmd(
    source: str,
    project: str | None,
    version_id: str,
    version: str | None,
    server_url: str | None,
    server_project: str | None,
    api_key: str | None,
    project_dir: Path,
    json_output: bool,
    timeout: int,
):
    """List version feedback. Pass the displayed ID to floop comments resolve."""
    root = project_dir.resolve()
    try:
        server, target, key = _resolve_review_settings(root, server_url, server_project, api_key, project)
        settings = dict(server_url=server, project_key=target, version_id=version_id,
                        api_key=key, timeout=timeout)
        comments = []
        warnings = {}
        unified = False
        if source != "sdk":
            try:
                result = get_review_comments(**settings, unified=source == "all")
                if isinstance(result, dict):
                    unified = True
                    comments = result["items"]
                    warnings.update(result.get("warnings", {}))
                else:
                    comments = [_legacy_comment(item, "ui") for item in result]
            except ReviewError as exc:
                warnings["ui"] = str(exc)
        if not unified and source != "ui":
            try:
                items = sdk_feedback_request(**settings).get("items")
                if not isinstance(items, list) or not all(
                    isinstance(item, dict) and isinstance(item.get("feedbackId"), str) and item["feedbackId"]
                    for item in items
                ):
                    raise ReviewError("Invalid SDK feedback list.")
                comments.extend(_legacy_comment(item, "sdk") for item in items)
            except ReviewError as exc:
                warnings["sdk"] = str(exc)
        if warnings and (source != "all" or len(warnings) == 2):
            raise ReviewError("; ".join(f"{name}: {error}" for name, error in warnings.items()))
        payload = {"comments": comments}
        if warnings:
            payload["warnings"] = warnings
        local_project_id = resolve_project_id(root, project) if project or not server_project else None
        local_version_id = None
        if local_project_id:
            try:
                local_version_id = resolve_version_id(root, local_project_id, version)
            except FloopProjectError:
                local_version_id = None
        if local_project_id and local_version_id and source == "all" and not warnings:
            write_comments_cache(
                resolve_version_dir(root, local_project_id, local_version_id),
                {"serverProject": target, "versionId": version_id, **payload},
            )
    except (ReviewError, FloopProjectError) as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    if json_output:
        click.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    for name, error in warnings.items():
        click.echo(f"Warning: {name} unavailable: {error}", err=True)
    if not comments:
        click.echo("No comments in available sources." if warnings else "No comments found.")
        return
    for item in comments:
        click.echo(f"  {item.get('id')} ({item['type']}) [{item.get('status', 'open')}] {item.get('body') or item.get('text') or ''}")



@main.group("feedback")
def feedback_group():
    """Manage in-app SDK reports and errors. For prototype UI reviews use floop comments."""


@feedback_group.command("key")
@click.option("--project", default=None)
@click.option("--version-id", required=True)
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".")
def feedback_key_cmd(project, version_id, project_dir):
    """Issue or rotate a submission-only key for a server version."""
    try:
        server, server_project, credential = _resolve_review_settings(project_dir.resolve(), None, None, None, project)
        result = sdk_feedback_request(server_url=server, project_key=server_project, version_id=version_id,
                                      api_key=credential, issue_key=True)
        click.echo(result["feedbackKey"])
    except (ReviewError, FloopProjectError) as exc:
        raise click.ClickException(str(exc)) from exc


@feedback_group.command("list")
@click.option("--project", default=None)
@click.option("--version-id", required=True)
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".")
def feedback_list_cmd(project, version_id, project_dir):
    """List SDK feedback as structured JSON."""
    try:
        server, server_project, credential = _resolve_review_settings(project_dir.resolve(), None, None, None, project)
        result = sdk_feedback_request(server_url=server, project_key=server_project, version_id=version_id,
                                      api_key=credential)
        click.echo(json.dumps(result, indent=2, ensure_ascii=False))
    except (ReviewError, FloopProjectError) as exc:
        raise click.ClickException(str(exc)) from exc



@feedback_group.command("resolve")
@click.argument("feedback_id")
@click.option("--project", default=None)
@click.option("--version-id", required=True)
@click.option("--status", type=click.Choice(["open", "in_review", "resolved"]), default="resolved")
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".")
def feedback_resolve_cmd(feedback_id, project, version_id, status, project_dir):
    """Update the processing status of SDK feedback."""
    try:
        server, server_project, credential = _resolve_review_settings(project_dir.resolve(), None, None, None, project)
        result = update_sdk_feedback_status(server_url=server, project_key=server_project, version_id=version_id,
                                            api_key=credential, feedback_id=feedback_id, status=status)
        click.echo(json.dumps(result, indent=2, ensure_ascii=False))
    except (ReviewError, FloopProjectError) as exc:
        raise click.ClickException(str(exc)) from exc


@feedback_group.command("download")
@click.option("--project", default=None)
@click.option("--version-id", required=True)
@click.option("--feedback-id", "--id", required=True, help="SDK item ID from floop comments.")
@click.option("--attachment-id", required=True)
@click.option("--output", required=True, type=click.Path(dir_okay=False, path_type=Path))
@click.option("--project-dir", type=click.Path(exists=True, file_okay=False, path_type=Path), default=".")
def feedback_download_cmd(project, version_id, feedback_id, attachment_id, output, project_dir):
    """Download an SDK feedback attachment."""
    try:
        server, server_project, credential = _resolve_review_settings(project_dir.resolve(), None, None, None, project)
        data = download_sdk_feedback_attachment(server_url=server, project_key=server_project, version_id=version_id,
                                               api_key=credential, feedback_id=feedback_id.removeprefix("sdk:"), attachment_id=attachment_id)
        with output.open("xb") as file:
            file.write(data)
        click.echo(str(output))
    except (ReviewError, FloopProjectError, OSError) as exc:
        raise click.ClickException(str(exc)) from exc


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
    """Update a comment status after a new version addresses it."""
    root = project_dir.resolve()
    try:
        resolved_server, resolved_project, resolved_api_key = _resolve_review_settings(root, server_url, server_project, api_key, project)
        settings = dict(server_url=resolved_server, project_key=resolved_project, version_id=version_id,
                        api_key=resolved_api_key, status=status, timeout=timeout)
        if comment_id == "sdk:":
            raise ReviewError("Missing SDK feedback ID.")
        try:
            comment = update_comment_status(**settings, comment_id=comment_id)
        except ReviewError as exc:
            # Older servers only understand SDK IDs on the feedback endpoint.
            cause = exc.__cause__
            if not (comment_id.startswith("sdk:") and isinstance(cause, urllib.error.HTTPError)
                    and cause.code == 404):
                raise
            result = update_sdk_feedback_status(**settings, feedback_id=comment_id[4:])
            comment = dict(result, id=comment_id, source="sdk")
    except (ReviewError, FloopProjectError) as exc:
        click.secho(f"✗ {exc}", fg="red", err=True)
        raise SystemExit(1) from exc
    if json_output:
        click.echo(json.dumps({"comment": comment}, indent=2, ensure_ascii=False))
        return
    click.secho(f"✓ Comment '{comment_id}' updated to {status}", fg="green", bold=True)


comments_group.add_command(resolve_cmd)
comments_group.add_command(feedback_download_cmd)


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
    resolved_local_project = None
    if local_project:
        resolved_local_project = resolve_project_id(project_dir, local_project)
    elif not server_project:
        try:
            resolved_local_project = resolve_project_id(project_dir)
        except FloopProjectError:
            resolved_local_project = None
    local_binding = get_project(project_dir, resolved_local_project).server_project if resolved_local_project else None
    resolved_project = server_project or local_binding
    resolved_api_key = _review_credential(resolved_server, env_server, env_api_key, api_key)
    missing = []
    if not resolved_project:
        missing.append("localProject.serverProject or --server-project")
    if not resolved_api_key:
        missing.append("authorization")
    if missing:
        if not resolved_api_key:
            next_step = f"Run 'floop login --server-url {resolved_server}'."
        elif resolved_local_project:
            next_step = f"Run 'floop review set --project {resolved_local_project}'."
        else:
            next_step = "Pass --project <local-project> or --server-project <server-project>."
        raise ReviewError(f"Review setup required. Missing: {', '.join(missing)}. {next_step}")
    return resolved_server, resolved_project, resolved_api_key


def _review_credential(server: str, env_server: str | None, env_key: str | None, override: str | None) -> str | None:
    explicit = override or os.environ.get("FLOOP_API_KEY")
    if explicit:
        return explicit
    legacy = env_key if env_server in {None, server} else None
    if legacy and server != DEFAULT_SERVER_URL:
        return legacy
    try:
        return get_access_token(server) or legacy
    except CredentialStoreError:
        return legacy


def _resolve_review_set_server(server_url: str | None, env_server: str | None, *, json_output: bool) -> str:
    if server_url:
        return normalize_server_url(server_url)
    if env_server and env_server != DEFAULT_SERVER_URL:
        return normalize_server_url(env_server)
    if json_output:
        return normalize_server_url(env_server or DEFAULT_SERVER_URL)
    if click.confirm(f"Use floop SaaS server ({DEFAULT_SERVER_URL})?", default=True):
        return normalize_server_url(DEFAULT_SERVER_URL)
    return normalize_server_url(click.prompt("floop server URL"))


if __name__ == "__main__":
    main()  # pragma: no cover
