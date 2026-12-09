# Release status: 1.0.0

1.0.0 is the first stable release. Scope: Windows-only, read-only registry and Git metadata queries. Private workspace catalogs, migration history, personal documents, backups and the experimental MCP service of the original project are not part of this distribution. Changes since the preview are listed in [CHANGELOG.md](CHANGELOG.md).

## Distribution

| Item | Value |
|---|---|
| Application | `ai-first-filesystem-1.0.0.pyz` (zip application: `__main__.py`, `cli.py`, `workspace_discovery.py`, `LICENSE`) |
| Application SHA-256 | `f0f8f7b289e3b23f32c7a2871e6d9e2099803f5f5ff70a47115fc25453f892d4` (25,825 bytes) |
| Provenance | Signed build provenance attestation from `.github/workflows/release.yml` on the `v1.0.0` tag |
| License | MIT, included in the source and inside the application |
| Dependencies | Python standard library and a trusted Git executable only |

`build.py` builds the application deterministically: fixed timestamps and permissions, allowlisted members in a fixed order, stored without compression. Rebuilding from the tagged source gives the same bytes on every supported Python version. `.gitattributes` forces LF checkouts so the result does not depend on `core.autocrlf`.

## Verification performed

- 65 regression tests passed on GitHub-hosted `windows-latest` with Python 3.12.10, 3.13.17, 3.14.10 and 3.15.2 (Git for Windows 2.56.1), and locally on Windows 11 with Python 3.12.10 and Git 2.56.1. The suite uses mocked failure cases and temporary native Git fixtures, including a run of the packaged application.
- The application hash above was produced by all four hosted Python versions and by local builds from fresh clones with `core.autocrlf` set to `true` and `false`.
- Synthetic demo: the packaged application was run against the generated fictional workspace. `roots`, `projects`, `context` and `audit` behaved as documented, an unsafe route name was refused with exit status 2, and the CLI wrote nothing.
- Both workflows pass actionlint and zizmor (pedantic, offline). Every action is pinned to a full commit SHA that matches its release tag.
- Independent fresh-session review of the release changes. It reported two blocking findings (this file was still the preview record, and compressed builds differed on Python 3.14 and later) and several smaller ones; all were fixed or verified before tagging. A planned cross-model review could not run because that reviewer's configured model was unavailable.
- Publication privacy review: every published file and all commit messages were scanned for local paths, personal data and credential patterns, with no findings. Commits use the maintainer's GitHub no-reply address.
- After publication, the release assets are downloaded anonymously and checked against `SHA256SUMS.txt` and with `gh attestation verify`, which fails unless the uploaded bytes are exactly the attested build.

## Known limitations

- Supported on Windows with Python 3.12 to 3.15. Older Git for Windows configurations (including legacy fsmonitor settings), other platforms, UNC paths and bare repositories are untested or not supported.
- The guard that disables Git fsmonitor and the untracked cache is verified by asserting command arguments. Hook or daemon side effects were not reproduced.
- 8.3 short-name aliases are not resolved. `inspect` refuses a checkout given by its short name (regression-tested). Other commands compare paths lexically, so registry paths must use the same long form that Git reports.
- Paths are checked at observation time. This is not race-safe containment, a security sandbox, a backup or an authorization system.
- A directory whose descendants have unsafe names makes `context` refuse rather than skip silently.
- The application is not Authenticode-signed. Verify downloads with the published SHA-256 and the provenance attestation.
