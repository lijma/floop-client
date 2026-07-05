"""Built-in floop-client review skill."""

INSTRUCTION = """\
This project uses **floop-client** for artifact review loops.

floop-client owns local review projects and versions under:

```text
.floop/projects/<project>/versions/<version>/
```

It does not build fppt decks, fdesign prototypes, design tokens, components, or
artifact internals. The artifact service decides what files belong in a version;
floop-client only creates version containers, uploads version contents to
floop-server, fetches comments, and resolves comments after fixes.

Core commands:

- `floop init`
- `floop projects`
- `floop projects create <project>`
- `floop versions --project <project>`
- `floop versions create <version> --project <project> --artifact-type fppt|fdesign|custom --entrypoint index.html`
- `floop review set --project <project>`
- `floop review upload --project <project> --version <version> --json-output`
- `floop comments --project <project> --version-id <server-version-id> --json-output`
- `floop resolve <comment-id> --project <project> --version-id <server-version-id> --status resolved`
- `floop preview`

Always keep responsibility boundaries clear:

- fppt owns deck YAML, themes, authored presentation UI, build/check.
- fdesign owns prototype assets, tokens, UI build/check.
- floop-client owns project/version containers, upload, comments, and resolve.
"""


SKILLS = {
    "review": {
        "name": "floop-review",
        "description": "Publish artifact versions to floop-server, collect comments, and route fixes back to the owning artifact skill.",
        "content": """\
# floop Review SOP

Use this skill when the user asks to publish, review, collect feedback, inspect
comments, resolve comments, or create local floop project/version containers.

## Responsibility Split

- floop-client owns `.floop/projects/<project>/versions/<version>/`, upload,
  comments, and resolve.
- fppt owns `.fppt` deck generation and decides which build files to copy into a
  floop version.
- fdesign owns `.fdesign` prototype generation and decides which build files to
  copy into a floop version.
- Do not use floop-client to validate deck YAML, design tokens, prototype
  components, or any artifact internals.

## Local Version Container

Create a local project and version:

```bash
floop init
floop projects create <project>
floop versions create <version> --project <project> --artifact-type fppt --entrypoint index.html
```

This creates:

```text
.floop/projects/<project>/versions/<version>/
```

After that, the owning artifact skill must copy files into the version:

- fppt example: copy `.fppt/projects/<p>/build/<deck>/` into the floop version.
- fdesign example: copy the selected `.fdesign/projects/<p>/build/` output into
  the floop version.

The version directory should contain a runnable entrypoint, usually `index.html`.

## Review Setup

Run:

```bash
floop review set --project <project>
```

This configures `.floop/floop.env` with server URL/API key and binds the local
project to the selected floop-server project in
`.floop/projects/<project>/project.json`.

`.floop/floop.env` must not contain a project key. Server project ids are
per-local-project state, not global state. Do not manually edit or inspect API
keys. If setup is missing, rerun `floop review set --project <project>` instead
of grepping the CLI source.

## Publish Loop

1. Ask the artifact owner to build and check the artifact first.
2. Run `floop projects --json-output` and resolve the local floop project.
3. Verify that the selected local project has the correct `serverProject`
   binding. If it is missing or belongs to a different business project, run
   `floop review set --project <project>` and select/create the matching
   floop-server project before upload.
4. Run `floop versions create <version> --project <project> --artifact-type <fppt|fdesign|custom>`.
5. Let the artifact owner copy the right files into `.floop/projects/<project>/versions/<version>/`.
6. Verify the version entrypoint exists.
7. Run:

```bash
floop review upload --project <project> --version <version> --json-output
```

8. Parse the JSON. A publish is successful only if `shareUrl` exists.
9. Show the `shareUrl` clearly to the user.

## Comments Loop

Fetch comments:

```bash
floop comments --project <project> --version-id <server-version-id> --json-output
```

Classify comments by artifact owner:

- Deck content, slide layout, theme, presentation navigation -> fppt.
- Prototype UI, tokens, components, responsive behavior -> fdesign.
- Review link, upload, comment status, server/project/version issues -> floop-client.

After the owning artifact skill fixes feedback and a new version is uploaded,
resolve only the comments that were actually addressed:

```bash
floop resolve <comment-id> --project <project> --version-id <server-version-id> --status resolved
```

## Rules

- Do not copy files into a version unless you are acting as the owning artifact
  skill or the user explicitly asks you to do so.
- Do not upload an empty version directory.
- Do not upload a local project until its `serverProject` binding has been
  checked against the intended floop-server project.
- Do not reuse `.floop/floop.env` as a project selector; it contains connection
  settings only.
- Do not claim upload success unless `shareUrl` is present.
- Do not resolve comments before the fixed artifact version has been published.
- Keep floop-client independent from fppt/fdesign internals.
""",
    }
}
