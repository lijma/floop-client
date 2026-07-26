## Context

floop-client currently manages local review projects under `.floop/projects/<project>/versions/<version>/` and initializes extra workspace files such as `.floop/cache`, `.floop/config.json`, and `.floop/.gitignore`. Some docs and command copy still frame floop as adjacent to fppt/fdesign build outputs, even though fdesign has moved out and floop-client should stay focused on review logistics.

The new workspace model makes `.floop/floop.env`, `.floop/projects.csv`, `.floop/<projectid>/`, and `.floop/<projectid>/<version>/` the main local contract. The CLI should help users and agents pick the right project/version, upload exactly the intended files, and cache server comments locally for repeatable review loops.

## Goals / Non-Goals

**Goals:**

- Make the default `.floop` workspace lean and review-focused.
- Store workspace connection parameters in `.floop/floop.env`.
- Store project index, selected project, and server project bindings in `.floop/projects.csv`.
- Store local versions directly under `.floop/<projectid>/<version>/`.
- Support project and version switching so commands can use selected defaults.
- Cache uploaded files and downloaded server comments inside the selected version directory.
- Make the installed agent skill clearly named `floop` and review its instructions so they are concise, artifact-agnostic, and free of feedback/prototype positioning.
- Preserve 100% unit test coverage for all changed code.

**Non-Goals:**

- Reintroduce fdesign, fppt, token, component, or build validation responsibilities into floop-client.
- Change floop-server API contracts unless existing responses need to be persisted locally.
- Implement artifact-specific file selection rules; artifact owners remain responsible for preparing files before floop uploads them.
- Add new secrets management beyond the existing `.floop/floop.env` pattern.

## Decisions

1. Use `.floop/projects.csv` as the project index.

   Rationale: the user explicitly called out `projects.csv`, and a CSV index is easy for humans and agents to inspect. It will include stable columns such as `projectId`, `title`, `serverProject`, `selected`, `selectedVersion`, `createdAt`, and `updatedAt`.

   Alternative considered: keep one `project.json` file per project as the source of truth. That preserves the current implementation but makes project switching and project-wide listing more scattered.

2. Use `.floop/<projectid>/<version>/` as the canonical version path.

   Rationale: this removes the extra `projects/versions` nesting and makes the workspace match the mental model the user described. Version metadata and caches live beside the uploaded files.

   Alternative considered: keep `.floop/projects/<project>/versions/<version>/` and hide it behind commands. That avoids migration work but keeps the old floop/fdesign-era structure alive.

3. Maintain read compatibility for legacy workspaces during migration.

   Rationale: existing users may already have `.floop/projects/<project>/versions/<version>/`. Listing and resolving should detect legacy paths long enough to guide migration or operate without data loss.

   Alternative considered: hard break on old layouts. This is simpler but increases support risk.

4. Store caches inside version directories with reserved metadata paths.

   Rationale: upload and server comment state belong to a version. Suggested reserved paths are `.floop/<projectid>/<version>/floop.version.json`, `.floop/<projectid>/<version>/floop.upload.json`, and `.floop/<projectid>/<version>/floop.comments.json`. These names avoid colliding with typical static artifact files while keeping all review context portable with the version.

   Alternative considered: keep a global `.floop/cache/` directory keyed by project/version. That centralizes cache cleanup but violates the desired lean workspace contract.

5. Remove automatic `.floop/.gitignore` management from floop-client.

   Rationale: floop-client should not own repository ignore policy. It can warn that `floop.env` contains secrets, but creating or editing `.gitignore` should be left to the host project or user.

   Alternative considered: continue creating `.floop/.gitignore` only for secrets. That protects users by default, but the requested scope explicitly says `.floop` no longer needs gitignore files.

6. Treat the agent skill as a first-class `floop` surface.

   Rationale: agents should see one clear capability named `floop`, focused on selecting local projects/versions, uploading files, reading server comments, and resolving comments. The skill text should avoid vague feedback/prototype language because those terms pull the tool back toward old fdesign-era positioning.

   Alternative considered: keep the existing longer review/prototype wording and only update examples. That is less disruptive but leaves the skill ambiguous for agents.

## Risks / Trade-offs

- Existing workspaces may contain only legacy project directories -> keep legacy reads and add migration-oriented tests.
- `projects.csv` can be hand-edited into invalid states -> validate required headers, reject duplicate project ids, and surface actionable errors.
- Multiple selected projects or versions can appear after manual edits -> normalize selection through CLI commands and fail clearly when ambiguity remains.
- Version directories can contain both artifact files and floop metadata -> reserve `floop.*.json` files and exclude comment cache files from upload archives.
- Agent skill wording can drift from the product boundary -> add explicit tests against the installed skill name and prohibited wording.
- Removing `.floop/.gitignore` creation can expose secrets if users commit `.floop/floop.env` -> update warnings/docs and avoid printing API keys.
- 100% coverage can regress when adding branches -> add focused tests for new CSV parsing, selection defaults, migration paths, upload cache, comment cache, and CLI error cases.

## Migration Plan

1. Update workspace initialization to create only `.floop/`, `.floop/floop.env`, and `.floop/projects.csv`.
2. Add project index helpers that can read/write `projects.csv` and fall back to existing `project.json` metadata during listing.
3. Add canonical path helpers for `.floop/<projectid>/<version>/` while keeping legacy resolution for `.floop/projects/<project>/versions/<version>/`.
4. Add CLI commands/options for selecting current project and version, and update upload/comments/resolve to use selected defaults when explicit flags are omitted.
5. Persist upload results and downloaded comments into version-local cache files.
6. Update docs and agent skill text to remove fdesign/build ownership language from floop-client responsibilities.
7. Review the full agent skill output and enforce the installed skill name `floop`, with no feedback/prototype positioning.
8. Update and expand tests, then enforce `pytest --cov=floop --cov-report=term-missing --cov-fail-under=100`.

Rollback is possible by keeping legacy reads in place until a future archive removes support. Since this is a local workspace format change, implementation should avoid deleting legacy files automatically.

## Open Questions

- Should the CLI expose a single `floop select` command, or separate `floop projects use` and `floop versions use` commands?
- Should uploaded artifact files be copied into a reserved `files/` subdirectory inside each version, or should the version root itself remain the upload root with reserved floop metadata filenames?
