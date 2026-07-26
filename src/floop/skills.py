"""Built-in floop agent skill."""

INSTRUCTION = """\
This project uses **floop** to manage local project/version upload flows and
server comments.

floop owns this local workspace shape:

```text
.floop/
├─ floop.env
├─ projects.csv
└─ <projectid>/
   └─ <version>/
```

Canonical version path: `.floop/<projectid>/<version>/`.

floop does not build artifacts, validate design tokens, generate UI, or decide
artifact internals. Other tools prepare the files. floop selects the local
project/version, uploads the version directory, reads server comments, and
updates comment status.

Core commands:

- `floop init`
- `floop init --server-url <url> --api-key <key>`
- `floop projects`
- `floop projects create <project>`
- `floop projects use <project>`
- `floop versions --project <project>`
- `floop versions create <version> --project <project> --artifact-type <type> --entrypoint index.html`
- `floop versions use <version> --project <project>`
- `floop review set --project <project>`
- `floop review upload --project <project> --version <version> --json-output`
- `floop comments --project <project> --version <local-version> --version-id <server-version-id> --json-output`
- `floop resolve <comment-id> --project <project> --version-id <server-version-id> --status resolved`
- `floop preview`

Keep the boundary simple: floop owns local project/version state, upload,
server comments, and resolve. File creation belongs to the tool or user that
owns those files.
"""


SKILLS = {
    "floop": {
        "name": "floop",
        "description": "Manage floop project/version selection, uploads, server comments, and comment resolution.",
        "content": """\
# floop

Use this skill when the user asks to create or select a floop project/version,
upload version files, read server comments, or resolve comments.

## Workspace

floop uses:

```text
.floop/
├─ floop.env
├─ projects.csv
└─ <projectid>/
   └─ <version>/
```

Canonical version path: `.floop/<projectid>/<version>/`.

- `.floop/floop.env` stores server URL and API key only.
- `.floop/projects.csv` stores local projects, server project bindings, and
  selected project/version state.
- `.floop/<projectid>/<version>/` stores uploadable files plus floop metadata
  such as `floop.version.json`, `floop.upload.json`, and
  `floop.comments.json`.

## Commands

Initialize and choose local state:

```bash
floop init --server-url <url> --api-key <key>
floop projects create <project>
floop projects use <project>
floop versions create <version> --project <project> --artifact-type <type> --entrypoint index.html
floop versions use <version> --project <project>
```

Configure server access:

```bash
floop review set --project <project>
```

Before asking for an API key, first confirm the floop server URL:

- Default floop SaaS: `https://floop-server.vercel.app`
- Custom floop-server: ask the user for the full URL, for example
  `http://localhost:3000`

After the server URL is known, tell the user exactly where to create a key:
open `<server-url>/dashboard`, use the top-right user menu, choose `API Keys`,
and create a key. Then run setup with `--server-url <url> --api-key <key>`.

`floop review set` is non-interactive for API keys. If no API key is already in
`.floop/floop.env` or `FLOOP_API_KEY`, pass `--api-key <key>` only when the user
has explicitly provided the key, or ask the user to put `FLOOP_API_KEY=<key>` in
`.floop/floop.env` and rerun the command.

Do not ask for a key generically before the server URL is chosen. Do not invent
keys, inspect unrelated files for secrets, or leave a command waiting for hidden
input.

Upload a local version:

```bash
floop review upload --project <project> --version <version> --json-output
```

Upload success requires `previewUrl`. The server no longer returns `shareUrl`
from the CLI upload API. Show `previewUrl` to the user; the user can open the
preview UI and click `Share` there when they want a share link.

Read server comments:

```bash
floop comments --project <project> --version <local-version> --version-id <server-version-id> --json-output
```

Resolve a comment after a newer uploaded version addresses it:

```bash
floop resolve <comment-id> --project <project> --version-id <server-version-id> --status resolved
```

## Rules

- Do not create artifact files unless the user explicitly asks for that file
  work in this task.
- Do not upload an empty version directory.
- Verify the version entrypoint exists before upload when possible.
- Confirm floop SaaS vs custom floop-server before setup when server choice is
  not already explicit.
- After server choice, direct the user to `<server-url>/dashboard` -> top-right
  user menu -> `API Keys` to create the API key.
- Prefer `floop init --server-url <url> --api-key <key>` when starting a new
  workspace and the user has already provided both values.
- Do not run `floop review set` expecting it to wait for API key input; provide
  a key via `--api-key`, environment, or `.floop/floop.env`.
- Check the local project's server binding before upload.
- Do not put project ids or selected project/version state in `.floop/floop.env`.
- Do not inspect or print API keys.
- Do not require `shareUrl` from CLI upload responses. Use `previewUrl` as the
  success URL and tell the user to click `Share` in the preview UI.
- Do not resolve comments before the addressed version has been uploaded.
- Keep floop independent from artifact internals.
""",
    }
}
