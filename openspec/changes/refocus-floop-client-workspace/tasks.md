## 1. Workspace Model

- [x] 1.1 Update workspace initialization to create only `.floop/`, `.floop/floop.env`, and `.floop/projects.csv`.
- [x] 1.2 Remove default creation of `.floop/cache`, `.floop/config.json`, and `.floop/.gitignore`.
- [x] 1.3 Add `projects.csv` read/write helpers with required header validation, duplicate project detection, selected project validation, and actionable errors.
- [x] 1.4 Update project creation/listing/get/binding logic to use `.floop/projects.csv` and canonical `.floop/<projectid>/` directories.
- [x] 1.5 Add legacy project discovery for `.floop/projects/<project>/project.json` without moving or deleting legacy files.

## 2. Project and Version Selection

- [x] 2.1 Add project selection support that marks exactly one project as selected in `.floop/projects.csv`.
- [x] 2.2 Add version selection support that records the selected version for a project in `.floop/projects.csv`.
- [x] 2.3 Update project and version resolution helpers to use selected defaults when command flags are omitted.
- [x] 2.4 Add clear errors for missing or ambiguous selected project/version state.
- [x] 2.5 Add CLI commands or subcommands for switching active project and version.

## 3. Version Containers and Caches

- [x] 3.1 Update version creation/listing/resolution to use `.floop/<projectid>/<version>/` as the canonical layout.
- [x] 3.2 Store version metadata in reserved version-local floop metadata files.
- [x] 3.3 Preserve read/upload compatibility for legacy `.floop/projects/<project>/versions/<version>/` directories.
- [x] 3.4 Persist successful upload result metadata inside the relevant version directory.
- [x] 3.5 Persist downloaded server comments inside the relevant version directory when local project/version context is available.
- [x] 3.6 Exclude reserved floop metadata and comment cache files from upload archives.

## 4. Review Commands and Preview

- [x] 4.1 Update `floop review set` so server project bindings are saved in `.floop/projects.csv`.
- [x] 4.2 Update `floop review upload` to allow selected project/version defaults and to write upload cache metadata.
- [x] 4.3 Update `floop comments` to support selected project/version context where available and write comment cache metadata.
- [x] 4.4 Update `floop resolve` to use selected project defaults while preserving explicit override behavior.
- [x] 4.5 Update `floop preview` to render canonical version paths and continue reading legacy paths.

## 5. Docs and Agent Guidance

- [x] 5.1 Update `README.md` workspace diagrams, quick start, review-loop copy, and responsibility boundary to match `.floop/floop.env`, `.floop/projects.csv`, `.floop/<projectid>/`, and `.floop/<projectid>/<version>/`.
- [x] 5.2 Review and rewrite generated agent skill guidance in `src/floop/skills.py` so the skill is named `floop`.
- [x] 5.3 Remove feedback/prototype positioning from the agent skill text while keeping clear upload, server comment, and resolve workflows.
- [x] 5.4 Update adapter output and tests so installed instructions use the `floop` skill name and do not claim fdesign/token/build ownership.
- [x] 5.5 Add tests that fail if the generated skill text reintroduces prohibited feedback/prototype positioning.
- [x] 5.6 Add user-facing warnings or docs that `.floop/floop.env` contains secrets without automatically creating `.floop/.gitignore`.

## 6. Tests and Validation

- [x] 6.1 Update project unit tests for lean initialization, `projects.csv`, canonical paths, selection state, and invalid CSV errors.
- [x] 6.2 Update CLI tests for project/version switching, selected defaults, missing selection errors, and JSON output.
- [x] 6.3 Update review tests for environment handling, server binding storage, upload cache writes, comment cache writes, and reserved-file archive exclusions.
- [x] 6.4 Update preview tests for canonical and legacy version rendering.
- [x] 6.5 Add migration compatibility tests proving legacy project/version data is readable and never automatically deleted.
- [x] 6.6 Run `pytest --cov=floop --cov-report=term-missing --cov-fail-under=100` and fix gaps until the changed behavior has 100% coverage.
