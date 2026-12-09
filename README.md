# AI-First Filesystem — Workspace Intelligence

Windows-first, local, read-only workspace discovery for humans and coding agents. It is the reusable metadata layer of a real filesystem-organization effort, not a file manager or an agent orchestrator. It complements native Git and tools such as Worktrunk; it does not create, merge, delete or move worktrees.

## At a glance

**Version 1.0.0** · Windows · Python 3.12–3.15 standard library and Git · MIT

[Download the latest release](https://github.com/bassemzouari/AI-First-Filesystem/releases/latest) | [Registry format](REGISTRY.md) | [Verification and limitations](RELEASE-STATUS.md) | [Changelog](CHANGELOG.md) | [Windows CI](https://github.com/bassemzouari/AI-First-Filesystem/actions/workflows/ci.yml)

The problem is not finding another file manager. It is resolving a logical project to the correct checkout and verifying its Git identity before a developer or coding agent acts.

| Capability | Engineering approach |
| --- | --- |
| Discover | Inspect native Git worktree metadata rather than infer ownership from directory names. |
| Resolve | Select an explicitly registered project and, where needed, a specific linked checkout. |
| Explain | Return structured JSON with checkout identity, branch, HEAD and tracked entry points. |
| Audit | Compare declared inventory against live Git metadata; report discrepancies without changing the workspace. |

### How it fits together

~~~mermaid
flowchart LR
    A["Registry (except inspect)"] --> C["Read-only discovery CLI"]
    B["Native Git metadata"] --> C
    C --> D["Structured context or audit findings"]
~~~

The registry is maintained by its owner. The CLI provides observations, not permission to move files, select a release or execute a command. For a reproducible evaluation, use the synthetic demo below and the published release verification record.

## Requirements

Windows, Python 3.12, 3.13, 3.14 or 3.15, and a trusted Git executable on an absolute PATH entry (implicit current-directory search is not used) supporting `worktree list --porcelain -z` and `rev-parse --path-format=absolute`. CI runs the full test suite on every supported Python version on GitHub's `windows-latest` runner. No third-party Python packages, network services, accounts or AI subscriptions required. Other platforms, UNC paths, bare repositories and unusual filesystem aliases, including 8.3 short names such as `RUNNER~1`, are not supported. Supply long-form paths.

## Quick start

From the source root, build the dependency-free zip application:

```powershell
python -I -B build.py ..\ai-first-filesystem.pyz
python -I -B ..\ai-first-filesystem.pyz --version
```

The builder refuses an existing output. Alternatively run `python -B src\__main__.py --help`. The packaged form works with `-I -B` from any working directory.

To use a release download instead, check its hash against `SHA256SUMS.txt` from the same release before running it:

```powershell
(Get-FileHash -Algorithm SHA256 .\ai-first-filesystem-1.0.0.pyz).Hash
python -I -B .\ai-first-filesystem-1.0.0.pyz --version
```

Building the tagged source with `build.py` reproduces the same bytes. Releases from 1.0.0 onward also carry a signed build provenance attestation from the repository's release workflow. With the GitHub CLI installed, check it with:

```powershell
gh attestation verify .\ai-first-filesystem-1.0.0.pyz --repo bassemzouari/AI-First-Filesystem --signer-workflow bassemzouari/AI-First-Filesystem/.github/workflows/release.yml
```

Use a trusted existing Git checkout and choose a stable local logical ID:

```powershell
$app = (Resolve-Path ..\ai-first-filesystem.pyz).Path
$repo = 'C:\Example\sample' # replace with your actual absolute checkout root
$record = python -I -B $app inspect git.sample $repo | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Inspect refused' }
$registry = @{schema_version=1;roots=@();groups=@($record.group);policies=@()}
if (Test-Path -LiteralPath .\registry.local.json) { throw 'Registry already exists; preserve it' }
New-Item -ItemType File -Path .\registry.local.json -Value ($registry | ConvertTo-Json -Depth 10) | Out-Null
python -I -B $app --config .\registry.local.json context git.sample
python -I -B $app --config .\registry.local.json audit
```

The above PowerShell creates a private registry file; the CLI itself never writes it. Keep registry files and command output private: they contain local paths and repository metadata. The `inspect` command emits a candidate group, not authority to select a version or perform an operation. Review it before registering. Use `--checkout` with the exact absolute path to select a linked checkout.

For a self-contained synthetic demo, run `python -I -B examples\make_demo.py <new-absolute-directory>`. This separate helper creates only a new demonstration directory, a fictional Git repository, a linked checkout and a local registry. It is not part of the read-only CLI. The target must not exist, and its parent must exist. Then run the packaged application with the generated `registry.json`.

## Commands

| Command | Behavior |
|---|---|
| `inspect git.sample <checkout>` | Native Git membership and candidate group for one explicit checkout |
| `roots` | Configured storage domains |
| `projects` | Configured logical repository identities |
| `resolve <id>` | Candidate location with live existence check |
| `describe <absolute-path>` | Lexical path ownership matches, most specific first |
| `context <id> [--checkout <path>]` | Live-verified selected checkout, common Git identity, HEAD, branch, tracked conventional entry points |
| `route <root> <category> <filename>` | Non-overwriting destination preview outside registered Git workspaces and protected roots |
| `audit` | Compare native membership, lock/prunable flags, existence and live checkout identity against explicit registry |

All commands except `inspect` require `--config <local-json>` before the subcommand. Results are JSON on stdout (help/version are text). Successful commands return 0. `audit` returns 1 for review findings, 2 for incomplete inventory. Other refusals and invalid input return 2. Argparse may use stderr for syntax errors. Do not equate exit 0 with write permission.

## Configuration and trust model

See [examples/registry.example.json](examples/registry.example.json) for a fictional registry and [REGISTRY.md](REGISTRY.md) for the schema. You create and maintain the registry; no automatic drive scan, secret indexing or registry rewrite. Audit is intentionally narrower than a whole-machine health audit. Context returns paths to conventional tracked entry points, not document contents. Git metadata commands explicitly disable fsmonitor and the untracked cache and use literal pathspecs; directory descendants are not returned as entry-point files. No dirty-status or release-authority selection. Read applicable project and inherited instructions separately. Use trusted local repositories, Git executable, environment and registry. Paths and registrations are checked at observation time, not race-safe filesystem containment. Windows case normalization does not qualify every NTFS alias or case-sensitive directory. Do not use this as a security sandbox, dependency proof, backup or authorization system.

Use native Git or a qualified worktree manager for writes; verify exact owner, dependencies and dirty/ignored data independently. Agents may receive a minimal selected context record, never the entire registry by default.

## Tests

```powershell
python -B -m unittest discover -s tests -v
```

The suite uses mocked failure cases and temporary native Git fixtures, including an independently packaged CLI. It does not require the developer's personal workstation catalogs. The tool has no MCP server, automatic organization, full-text/vector indexing, encrypted backup engine or automatic worktree lifecycle. See [RELEASE-STATUS.md](RELEASE-STATUS.md) for verification and known limitations.

## Compatibility

Version 1.x keeps the command names and arguments, JSON field names and status values, exit codes and registry `schema_version` 1 compatible. Refusal `reason` texts are human-readable and may change. Incompatible changes require a new major version and are listed in [CHANGELOG.md](CHANGELOG.md).

## Security

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## License

MIT; see [LICENSE](LICENSE). The built Python archive includes the same license notice.
