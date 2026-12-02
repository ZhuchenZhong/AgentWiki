# AgentWiki development

This repository contains the open-source software, not a user's private Wiki.
Never add real personal records, credentials, imported Wiki content, or agent-home configuration.
Use synthetic data for examples and verification. Keep local instances under ignored `.local/`.

Use Git Flow: `main` for releases, `develop` for integration, `feature/*` for features,
`release/*` for releases, and `hotfix/*` for urgent fixes. Merge with `--no-ff`.
Use Conventional Commits and maintain the extensionless `CHANGELOG` in its existing text DSL.
Commits use the maintainer's configured identity; do not add generated co-author trailers.
Normal record updates in installed instances do not create development branches.

The Python core is the authority for data validation, revisions, migration and storage.
Both CLI and local UI use it. Support only Codex and GitHub Copilot client adapters in v0.1.
No hooks, MCP, automatic chat harvesting, or background cloud synchronization in v0.1.
Registration must preview changes, preserve unrelated instructions, and support rollback.
Use project-local dependencies. Run risk-based checks for data loss, concurrency, secrets,
registration, migration and packaging. Document actual verification limits.
