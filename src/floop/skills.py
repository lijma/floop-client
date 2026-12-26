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
- `floop versions create <version> --project <project> --url https://app.example.com`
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

- `.floop/floop.env` stores the server URL and an optional legacy API key.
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

Use the configured server URL or the default Floop SaaS server
(`https://floop-server.vercel.app`). For a custom server, use its full URL.

When a command requires authorization, run `floop login --server-url <url>` in a
terminal where you can read its output while it waits. Give the user the link
and confirmation code right away. The user signs in and approves access to the
account's projects, versions, and content. Wait for login to succeed, then retry
the command. `floop review set` binds the local project to its publish target.

For a live website, create a URL version with
`floop versions create <version> --project <project> --url https://app.example.com`.
The URL is saved in version metadata and the usual upload command registers the live website.

Upload a local version:

```bash
floop review upload --project <project> --version <version> --json-output
```

Upload success requires `previewUrl`. Show `previewUrl` to the user. The project Owner can explicitly create a project Share Link from the preview UI or the dedicated project share API.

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
- Use explicit API keys for CI or a legacy server when the user has already
  configured them. SaaS user sessions use `floop login`.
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
