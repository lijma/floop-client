"""Local floop-client preview shell for projects and versions."""

from __future__ import annotations

import html
import http.server
from pathlib import Path

from floop.project import LocalVersion, list_projects, list_versions


def create_preview_request_handler(floop_dir: Path):
    """Return a request handler serving a neutral project/version preview."""
    root = floop_dir.parent

    class PreviewHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):  # pragma: no cover - stdlib server wiring
            super().__init__(*args, directory=str(floop_dir), **kwargs)

        def do_GET(self):  # noqa: N802
            if self.path in {"/", "/index.html"}:
                self._send_index(root)
                return
            super().do_GET()  # pragma: no cover - delegated static file serving

        def log_message(self, format, *args):  # noqa: A002  # pragma: no cover
            return

        def _send_index(self, workspace_root: Path) -> None:
            content = render_preview_index(workspace_root)
            body = content.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return PreviewHandler


def render_preview_index(workspace_root: Path) -> str:
    """Render the neutral floop project/version preview shell."""
    rows: list[str] = []
    first_src = ""
    try:
        projects = list_projects(workspace_root)
    except Exception:
        projects = []
    for project in projects:
        rows.append(f'<div class="section">{html.escape(project.title)}</div>')
        for version in list_versions(workspace_root, project.name):
            src = _version_src(workspace_root, version)
            if not first_src:
                first_src = src
            rows.append(
                '<button class="item" data-src="{src}">'
                '<strong>{version}</strong><span>{artifact}</span></button>'.format(
                    src=html.escape(src, quote=True),
                    version=html.escape(version.version),
                    artifact=html.escape(version.artifact_type),
                )
            )
    nav = "\n".join(rows) or '<p class="empty">No versions yet. Run floop versions create.</p>'
    frame_src = html.escape(first_src, quote=True)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>floop-client preview</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;min-height:100vh;display:grid;grid-template-columns:300px 1fr;font-family:Inter,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;background:#f7f8fb;color:#172033}}
aside{{border-right:1px solid #e4e7ee;background:#fff;padding:18px;overflow:auto}}main{{min-width:0;padding:20px}}h1{{font-size:18px;margin:0 0 14px}}.section{{margin:18px 0 8px;color:#6b7280;font-size:11px;text-transform:uppercase;font-weight:800;letter-spacing:.08em}}
.item{{display:block;width:100%;text-align:left;border:1px solid transparent;background:transparent;border-radius:8px;padding:10px 12px;margin:3px 0;cursor:pointer}}.item:hover,.item.active{{background:#eef4ff;border-color:#c8d8ff}}.item strong{{display:block;font-size:14px}}.item span{{display:block;color:#6b7280;font-size:12px;margin-top:2px}}.empty{{color:#6b7280;line-height:1.5}}
iframe{{display:block;width:100%;height:calc(100vh - 40px);border:1px solid #d8deea;border-radius:10px;background:#fff;box-shadow:0 18px 42px rgba(15,23,42,.08)}}
</style>
</head>
<body>
<aside><h1>floop-client</h1>{nav}</aside>
<main><iframe id="frame" src="{frame_src}" title="Version preview"></iframe></main>
<script>
const frame=document.getElementById('frame');
const items=[...document.querySelectorAll('.item')];
function select(btn){{items.forEach(item=>item.classList.toggle('active',item===btn));frame.src=btn.dataset.src;}}
items.forEach(btn=>btn.addEventListener('click',()=>select(btn)));
if(items[0]) select(items[0]);
</script>
</body>
</html>"""


def _version_src(workspace_root: Path, version: LocalVersion) -> str:
    entrypoint = version.entrypoint.lstrip("/")
    relative = version.path.relative_to(workspace_root / ".floop").as_posix()
    return f"/{relative}/{entrypoint}"
