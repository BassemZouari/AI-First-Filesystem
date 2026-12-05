# Release status: 0.1.0-preview.1

This is a preview for evaluation, not a stable release. Scope: Windows-only, read-only registry and Git metadata queries. Private workspace catalogs, migration history, personal documents, backups and the experimental MCP service of the original project are not part of this distribution.

## Distribution

| Item | Value |
|---|---|
| Application | `ai-first-filesystem-0.1.0-preview.1.pyz` (zip application: `__main__.py`, `cli.py`, `workspace_discovery.py`, `LICENSE`) |
| Application SHA-256 | `2f1ab73404db43d7894ba027d1ee420a2775fcd3e875d519446c9bca09f60cda` |
| License | MIT, included in the source and inside the application |
| Dependencies | Python standard library and a trusted Git executable only |

The application is built deterministically by `build.py` (fixed timestamps and permissions, allowlisted members). Rebuilding from the tagged source gives the same bytes. `.gitattributes` forces LF checkouts so the result does not depend on `core.autocrlf`.

## Verification performed

- 62 regression tests passed on Windows 11 with Python 3.12.10 and Git 2.56.1, using mocked failure cases and temporary native Git fixtures, including a packaged-application run.
- Byte-identical builds from the working tree, a `git archive` extraction, and fresh clones with `core.autocrlf` set to `true` and `false`.
- Hosted Windows CI (GitHub-hosted `windows-latest`) runs the tests, builds the application and reports its SHA-256. The release notes link the run for the tagged commit.
- Synthetic demo: every command was exercised against the generated fictional workspace. Unsafe route names were refused and the CLI wrote nothing.
- The workflow is audited with actionlint and zizmor (pedantic, offline). The two third-party actions are pinned to full commit SHAs that match their tags.
- Independent code review of the runtime modules found one blocking and four nonblocking issues. All five were corrected, and a follow-up review reported no blocking findings.
- Publication privacy review: all published files and the full commit history were scanned for local paths, personal identifiers and credential patterns, and none were found. Commit author metadata is a non-public placeholder.

## Known limitations

- Qualified only on Python 3.12 and Git 2.56 for Windows. Newer Python versions, older Git for Windows configurations (including legacy fsmonitor settings), other platforms, UNC paths and bare repositories are untested or out of scope.
- The guard that disables Git fsmonitor and the untracked cache is verified by asserting command arguments. Hook or daemon side effects were not reproduced.
- 8.3 short-name aliases are not resolved. `inspect` refuses a checkout given by its short name (regression-tested). Other commands compare paths lexically, so registry paths must use the same long form that Git reports. The first hosted CI run surfaced this, because the runner's temporary directory uses a short name; the integration test now canonicalizes its fixture path.
- Paths are checked at observation time. This is not race-safe containment, a security sandbox, a backup or an authorization system.
- A directory whose descendants have unsafe names makes `context` refuse rather than skip silently.
- `build.py` reports an existing output file as an uncaught `FileExistsError` (exit 1) and never overwrites it.
- Artifacts are not code-signed. Verify downloads with the published SHA-256.
