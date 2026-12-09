# Changelog

All notable changes to this project are documented here. The project follows [Semantic Versioning](https://semver.org/); the compatibility promise for 1.x is in the [README](README.md#compatibility).

## 1.0.0 - 2026-12-09

First stable release. Command names and arguments, JSON field names and status values, exit codes and the registry schema are unchanged from 0.1.0-preview.1, so existing registries and scripts keep working. Two refusal reason texts changed (see below).

### Added

- Signed build provenance attestation for the release application, produced by the tag-triggered `release.yml` workflow and verifiable with `gh attestation verify`.
- CI runs the test suite and the build on Python 3.12, 3.13, 3.14 and 3.15.
- `SECURITY.md` with the private vulnerability reporting route.

### Changed

- `--version` reports `1.0.0`.
- Two refusal reasons no longer mention the preview: bare repositories now give "bare repositories are not supported", and non-Windows systems give "only Windows is supported".
- Supported Python versions are stated as 3.12 to 3.15, the versions tested in CI, instead of "3.12 or newer".

### Fixed

- The application build is now byte-identical on every supported Python version. Archive members are stored uncompressed, because deflate output differs between zlib builds (Python 3.14 and later on Windows use zlib-ng). The application grows from about 9 KB to about 26 KB.
- `build.py` now reports an existing output path as a one-line error with exit status 2 instead of a `FileExistsError` traceback, and reports an unwritable output path the same way. It still never overwrites an existing file and does not leave a partial file behind.

## 0.1.0-preview.1 - 2026-12-05

Initial public preview: read-only `inspect`, `roots`, `projects`, `resolve`, `describe`, `context`, `route` and `audit` commands, registry schema version 1, and a deterministic zip application build.
