## ADDED Requirements

### Requirement: Lean workspace initialization
The system SHALL initialize a floop-client workspace with only review-loop workspace files and directories required by the new local contract.

#### Scenario: New workspace is initialized
- **WHEN** the user runs workspace initialization in a directory without `.floop`
- **THEN** the system creates `.floop/`, `.floop/floop.env`, and `.floop/projects.csv`
- **AND** the system does not create `.floop/cache`, `.floop/config.json`, `.floop/.gitignore`, build directories, token directories, or other artifact-owner directories

#### Scenario: Existing workspace is initialized again
- **WHEN** the user runs workspace initialization in a directory that already contains `.floop/`
- **THEN** the system preserves existing workspace data
- **AND** the system ensures required workspace files for the new contract exist without creating removed default files

### Requirement: Workspace environment settings
The system SHALL use `.floop/floop.env` for workspace-level floop-server connection parameters and MUST NOT store project selection or server project binding in that file.

#### Scenario: Review settings are saved
- **WHEN** review server settings are saved
- **THEN** `.floop/floop.env` contains the server URL and API key values
- **AND** project ids, selected project ids, selected version ids, and artifact build settings are not written to `.floop/floop.env`

#### Scenario: Review settings are loaded
- **WHEN** a command needs floop-server connection settings
- **THEN** the system reads them from `.floop/floop.env`
- **AND** placeholder or empty values are treated as missing setup

### Requirement: Project index
The system SHALL store local project records in `.floop/projects.csv`.

#### Scenario: Project is created
- **WHEN** the user creates a local project
- **THEN** the system adds a row to `.floop/projects.csv` with the project id, title, optional server project binding, selection fields, and timestamps
- **AND** the system creates the canonical project directory `.floop/<projectid>/`

#### Scenario: Projects are listed
- **WHEN** the user lists local projects
- **THEN** the system reads project records from `.floop/projects.csv`
- **AND** the system reports each project with its title, server project binding, selected state, and selected version when present

#### Scenario: Invalid project index is encountered
- **WHEN** `.floop/projects.csv` is missing required headers, contains duplicate project ids, or contains multiple selected projects
- **THEN** the system fails with an actionable workspace error

### Requirement: Project and version selection
The system SHALL support switching the active local project and the active version within that project.

#### Scenario: Project is selected
- **WHEN** the user selects a local project
- **THEN** the system marks exactly that project as selected in `.floop/projects.csv`
- **AND** subsequent commands that allow omitted project flags use the selected project

#### Scenario: Version is selected
- **WHEN** the user selects a version for a local project
- **THEN** the system records that selected version for the project in `.floop/projects.csv`
- **AND** subsequent commands that allow omitted version flags use the selected version for the selected or specified project

#### Scenario: Selection is missing
- **WHEN** a command omits the project or version and no unambiguous selection exists
- **THEN** the system fails with an actionable message explaining how to select or pass the missing value

### Requirement: Canonical version containers
The system SHALL store local version containers under `.floop/<projectid>/<version>/`.

#### Scenario: Version is created
- **WHEN** the user creates a version for a project
- **THEN** the system creates `.floop/<projectid>/<version>/`
- **AND** the system writes version metadata inside the version directory
- **AND** the version directory is ready for another project or artifact owner to place uploadable files in it

#### Scenario: Versions are listed
- **WHEN** the user lists versions for a project
- **THEN** the system lists canonical version directories under `.floop/<projectid>/`
- **AND** the system excludes reserved floop metadata/cache files from the displayed artifact file set

### Requirement: Legacy workspace compatibility
The system SHALL read existing legacy project/version workspaces without automatically deleting or rewriting user files.

#### Scenario: Legacy project is discovered
- **WHEN** `.floop/projects/<project>/project.json` exists and the project is absent from `.floop/projects.csv`
- **THEN** the system can list and resolve that project as a legacy project
- **AND** the system preserves the legacy files in place

#### Scenario: Legacy version is resolved
- **WHEN** a command targets a project/version that exists only at `.floop/projects/<project>/versions/<version>/`
- **THEN** the system resolves that version directory for read or upload operations
- **AND** the system does not move or delete legacy files automatically

### Requirement: Upload and comment caches
The system SHALL cache upload results and downloaded server comments inside the relevant version container.

#### Scenario: Version is uploaded
- **WHEN** a local version is uploaded successfully
- **THEN** the system writes upload result metadata into the version directory
- **AND** the upload archive excludes floop metadata and downloaded comment cache files

#### Scenario: Comments are downloaded
- **WHEN** comments are fetched for a server version associated with a local project/version
- **THEN** the system writes the downloaded server comments into the local version directory
- **AND** future commands can inspect the cached comments without requiring artifact-owner build outputs

### Requirement: Artifact-agnostic ownership boundary
The system SHALL present floop-client as responsible for review project/version selection, uploads, server comment retrieval, and comment status updates only.

#### Scenario: User-facing docs and skills are generated
- **WHEN** documentation, CLI help, or agent skill instructions describe floop-client responsibilities
- **THEN** they state that floop-client does not build artifacts, validate design tokens, manage fdesign internals, or own artifact-specific file generation
- **AND** references to fdesign appear only as examples of external artifact owners when needed

### Requirement: Agent skill is named floop
The system SHALL install and expose the agent skill as `floop`.

#### Scenario: Agent skill is installed
- **WHEN** the user enables floop support for an agent platform
- **THEN** the installed skill or instruction surface is named `floop`
- **AND** the skill description presents floop as the project/version upload and server comment workflow

#### Scenario: Agent skill text is reviewed
- **WHEN** generated agent skill instructions are validated
- **THEN** they do not use feedback or prototype positioning to describe floop
- **AND** they avoid claiming floop owns artifact builds, design tokens, fdesign internals, or prototype generation

### Requirement: Full unit test coverage
The system SHALL maintain 100% unit test coverage for changed floop-client behavior.

#### Scenario: Test suite is run with coverage gate
- **WHEN** the implementation test suite runs with coverage enforcement
- **THEN** project, CLI, review, preview, adapter, migration, cache, and selection behavior are covered
- **AND** the coverage gate requires 100% line coverage for the `floop` package
