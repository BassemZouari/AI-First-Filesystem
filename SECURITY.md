# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 1.0.x | Yes |
| 0.1.0-preview.1 | No; upgrade to 1.0.x |

## Reporting a vulnerability

Report suspected vulnerabilities privately through GitHub: open the repository's **Security** tab and choose **Report a vulnerability**. Do not open a public issue for a security problem.

Include the version (`--version`), Windows, Python and Git versions, the command you ran and what you observed. Use a synthetic registry and repository where possible; do not send real registry files, private paths or repository contents.

## Scope

The tool is designed to be read-only: it runs Git metadata queries and reads the registry file you pass with `--config`. Behaviour that writes to the workspace or the registry, runs a program other than the Git executable found on an absolute `PATH` entry, or reports a checkout identity that does not match native Git metadata is in scope.

The tool is not a sandbox or an authorization system. Its documented limitations, such as observation-time path checks that are not race-safe and unresolved 8.3 short-name aliases, are listed in [RELEASE-STATUS.md](RELEASE-STATUS.md) and are not vulnerabilities on their own.
