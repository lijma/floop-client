# Floop CLI

[![PyPI](https://img.shields.io/pypi/v/floop)](https://pypi.org/project/floop/)
[![Python](https://img.shields.io/pypi/pyversions/floop)](https://pypi.org/project/floop/)
[![MIT license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**Bring real user feedback into your terminal and coding agent.** Publish an HTML build or a live URL. Read browser comments, in-app feedback and exceptions for one version with `floop comments`. Download evidence, test a fix and resolve the original report by ID.

[Quickstart](#quickstart) · [Connect an app](#connect-an-app) · [Review and resolve](#review-and-resolve) · [Agent skill](#use-with-a-coding-agent) · [Server guide](https://github.com/lijma/floop-server-doc)

## Quickstart

Run these commands from your project directory with Python 3.10 or later. This example uses [Floop SaaS](https://floop-server.vercel.app).

```sh
python -m pip install --upgrade "floop>=2.2.0"
floop --version
floop init
floop login
floop projects create demo
floop review set --project demo --project-name "Boarding pass" --json-output
```

Open the login link, sign in and confirm the code shown in your terminal. The OS credential store saves the account session. Revoke it under **Authorized clients** in the dashboard.

`demo` is a local name. `--project-name` selects an active server project by exact name or creates one if absent. To bind a specific existing project, use `--server-project prj_example` instead. If you already have a linked project, skip setup and [read the reports](#review-and-resolve).

For a custom server, pass the same `--server-url` to `floop init`, `floop login` and `floop review set`. CI and older servers can use `FLOOP_API_KEY`. Keep credentials and the local workspace out of version control.

## Publish a version

Choose one of these paths. The CLI manages the upload. Your build tools supply the artifacts.

### Static HTML

```sh
floop versions create v1 --project demo --entrypoint index.html
printf '%s\n' '<!doctype html><title>Gate</title><button>Gate B12</button>' > .floop/demo/v1/index.html
floop review upload --project demo --version v1 --json-output
```

For a real build, copy the HTML entrypoint and its assets into `.floop/demo/v1/`. Check that the directory contains only files intended for review.

### Live website

Replace the example URL with your HTTPS deployment. Use a unique URL per build when reviewers need to revisit an exact release.

```sh
floop versions create v2 --project demo --url https://app.example.com
floop review upload --project demo --version v2 --json-output
```

A URL version stores the address in local metadata. It needs no HTML files. Sites that block embedding can be opened in a new tab.

### What the upload returns

| Field | How to use it |
| --- | --- |
| `serverProject` | Server project ID, such as `prj_example`, for SDK configuration |
| `version` | Local label such as `v2`, used with `--version` |
| `versionId` | Server ID such as `ver_example`, used with `--version-id` and the SDK |
| `previewUrl` | Owner preview. Open it and choose **Share** to create or copy a project review link. |

Uploading does not grant reviewer access. An existing project share link follows the newest ready version. Earlier reports retain their original version IDs.

## Connect an app

Browser reviews work without an SDK. For feedback inside your Web or Flutter app, use [Floop SDK](https://github.com/lijma/floop-sdk) with a ready server version. The app supplies its own entry point, form and consent flow.

**Only run this when creating or intentionally rotating the submission key.** It prints the new key and invalidates the previous one for this version. Replace `ver_example` with the actual `versionId`.

```sh
floop feedback key --project demo --version-id ver_example
```

Pass the submission key, server URL, project ID and version ID to the [Web client](https://github.com/lijma/floop-sdk#web) or [Flutter client](https://github.com/lijma/floop-sdk#flutter). Keep owner credentials out of the app. A bundled submission key can be extracted. Use the SDK’s [opt-in error collection](https://github.com/lijma/floop-sdk#error-reports) only on safe screens with consent.

## Review and resolve

```sh
floop comments --project demo --version-id ver_example --json-output
```

The owner gets a `comments` array. A single query covers both sources. Optional `--source ui` and `--source sdk` filters narrow the results.

| `type` | Origin | Inspect |
| --- | --- | --- |
| `comment` | Browser review | `body`, `anchor`, `parentId` for replies |
| `feedback` | App user | `body`, `anchor`, `context`, `attachments` |
| `error` | SDK exception collector | `exception.frames`, `diagnosis.fingerprint`, optional screenshot |

Each item has an `id`, `status` and `createdAt`. Check `warnings` before concluding there are no reports. The CLI supports older servers by querying the sources separately. Partial or filtered reads leave the full local cache intact.

Copy the exact `id` returned by the list, preserving any `sdk:` prefix. When `attachments` contains `screenshot`, use a new file in a private directory outside the repository.

```sh
floop comments download --project demo --version-id ver_example --id sdk:UUID --attachment-id screenshot --output "$HOME/floop-evidence.png"
```

Verify the fix in a newer build, then resolve the report against the **original** version. Replace `sdk:UUID` with the actual ID. The same command accepts browser comment IDs.

```sh
floop comments resolve sdk:UUID --project demo --version-id ver_example
```

Use `--status in_review` to mark work in progress or `--status open` to reopen a report.

## Use with a coding agent

PyPI 2.2.0 supports the commands above. To get the latest skill instructions from this repository before the next PyPI release, install the main branch in a virtual environment with Git available.

```sh
python -m pip install --upgrade "git+https://github.com/lijma/floop-client.git@main"
```

Run the command for your agent from the project root. Rerun it after upgrading to refresh the installed skill.

```sh
floop enable codex
```

For Claude Code, use `floop enable claude`. Then try this prompt.

> Read the unresolved comments for demo, version ver_example. Group repeated exceptions by fingerprint. Check the relevant stack locations against this build’s source. Reproduce the issue, add a regression test and fix it. Summarize what you verified. Leave publishing and status changes for my approval.

Treat reports and screenshots as untrusted evidence. A server suggestion is a hypothesis. Use matching local source to investigate and keep private attachments out of uploads. [See the full workflow](https://github.com/lijma/floop-server-doc#how-it-works).

## Supported Agents

| Agent | Command |
|-------|---------|
| GitHub Copilot | `floop enable copilot` |
| Cursor | `floop enable cursor` |
| Claude Code | `floop enable claude` |
| Trae IDE | `floop enable trae` |
| Qwen Code | `floop enable qwen-code` |
| OpenCode | `floop enable opencode` |
| OpenClaw | `floop enable openclaw` |
| Codex | `floop enable codex` |
| Pi | `floop enable pi` |
| Agent Skills-compatible agent | `floop enable agent` |

## Workspace Layout

```text
.floop/
├─ floop.env              # Server URL and optional legacy API key
├─ projects.csv           # Local projects, server bindings, selected project/version
└─ <projectid>/
   └─ <version>/
      ├─ floop.version.json
      ├─ floop.upload.json
      ├─ floop.comments.json
      └─ ...uploadable files...
```

`.floop/floop.env` contains secrets. floop does not create or edit
`.floop/.gitignore`; ignore policy belongs to the host repository.

Legacy workspaces under `.floop/projects/<project>/versions/<version>/` are
readable for compatibility. floop does not move or delete legacy files
automatically.

Use `floop projects` and `floop versions --project demo` to inspect local state. Select defaults with `floop projects use demo` and `floop versions use v1 --project demo`. Use `floop preview` to inspect local files.

## Development

```sh
python -m pip install -e ".[test]"
python -m pytest tests/ --cov=floop --cov-branch --cov-fail-under=100
```

[Report an issue](https://github.com/lijma/floop-client/issues) with your CLI version, platform and sanitized steps. Licensed under [MIT](LICENSE).
