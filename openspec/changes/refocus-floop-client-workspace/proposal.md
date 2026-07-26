## Why

fdesign has moved out of floop, but floop-client still carries workspace assumptions and documentation that make it feel partially responsible for artifact builds, design tokens, and local ignore-file management. This change refocuses floop-client on its real job: helping other projects select the right local project/version, upload the correct files, and collect server comments in a predictable `.floop` workspace.

## What Changes

- **BREAKING**: Stop creating or relying on `.floop/cache`, `.floop/config.json`, and `.floop/.gitignore` as part of the default workspace contract.
- Treat `.floop/floop.env` as the workspace-level server configuration file, including workspace parameters such as server URL and API key.
- Introduce `.floop/projects.csv` as the local project index for project selection, server project binding, and user-facing project switching.
- Standardize local project directories under `.floop/<projectid>/` instead of `.floop/projects/<project>/`.
- Standardize local versions under `.floop/<projectid>/<version>/`, where each version can cache uploaded artifact files and downloaded server comments.
- Add project and version switching behavior so CLI commands can operate on the currently selected project/version when explicit flags are omitted.
- Update user-facing copy, skill guidance, and tests so floop-client is artifact-agnostic and no longer names fdesign as an internal build owner.
- Rename and review the agent skill surface so the installed skill is clearly named `floop` and avoids feedback/prototype terminology.
- Require 100% unit test coverage for the changed behavior.

## Capabilities

### New Capabilities
- `focused-floop-workspace`: Defines the lean `.floop` workspace layout, project/version selection behavior, artifact upload cache, downloaded comment cache, and reviewed `floop` agent skill guidance.

### Modified Capabilities

## Impact

- Affected code: `src/floop/project.py`, `src/floop/cli.py`, `src/floop/review.py`, `src/floop/preview.py`, `src/floop/skills.py`, `src/floop/adapters.py`.
- Affected docs: `README.md` and generated agent skill text.
- Affected tests: project, CLI, review, preview, and adapter tests; coverage gate must remain at 100%.
- No new runtime service dependency is expected; the change reshapes local workspace persistence and CLI behavior around existing floop-server APIs.
