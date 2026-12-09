"""Read-only discovery and candidate routing. No file mutation."""
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess


class Refusal(ValueError):
    pass

def norm(path):
    return ntpath.normcase(ntpath.normpath(str(path)))

def within(path, root):
    try:
        return ntpath.commonpath([norm(path), norm(root)]) == norm(root)
    except ValueError:
        return False

def unique(rows, key):
    hits = [r for r in rows if r["id"].casefold() == key.casefold()]
    if len(hits) != 1:
        raise Refusal("unknown or ambiguous identity; use an exact ID")
    return hits[0]

def probe(path):
    """Treat all reparse points, inaccessible ancestors and missing parents conservatively."""
    p = Path(path)
    if not p.is_absolute():
        raise Refusal("absolute path required")
    for part in reversed([p, *p.parents]):
        try:
            meta = part.lstat()
        except FileNotFoundError:
            return False
        except OSError as e:
            raise Refusal("path inaccessible") from e
        if getattr(meta, "st_file_attributes", 0) & 0x400 or stat.S_ISLNK(meta.st_mode):
            raise Refusal("reparse point or symlink in path")
    return True

def resolve(roots, groups, key):
    row = unique([*roots, *groups], key)
    path = row.get("path", row.get("primary_path"))
    # Presence alone is not authoritative, and no refresh of Git is implied.
    present = probe(path)
    if not present or not Path(path).is_dir():
        raise Refusal("catalog identity missing, stale or not a directory")
    return dict(id=row["id"], path=path, status="candidate-discovery-only",
                authority=row.get("authority", row.get("placement")),
                worktree_count=len(row.get("worktrees", [])))

def describe(roots, groups, path):
    if not PureWindowsPath(path).is_absolute():
        raise Refusal("absolute Windows path required")
    matches=[]
    for r in roots:
        if within(path,r["path"]):
            matches.append(dict(id=r["id"],root=r["path"],kind=r["kind"],placement=r["placement"]))
    for g in groups:
        metadata = {g["common_git_dir"]} if "common_git_dir" in g else set()
        metadata.update(ntpath.join(w["path"], ".git") for w in g["worktrees"])
        for location in sorted(metadata):
            if within(path, location):
                matches.append(dict(id=g["id"],root=location,kind="git-metadata",placement="protected"))
        for w in g["worktrees"]:
            if within(path,w["path"]):
                matches.append(dict(id=g["id"],root=w["path"],kind=w["role"],placement="unverified"))
    matches.sort(key=lambda m:(m["kind"] == "git-metadata", len(norm(m["root"]))),reverse=True)
    return dict(path=path,matches=matches,status="candidate-discovery-only" if matches else "unclassified",authorized=False)

_RESERVED=re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]|CONIN\$|CONOUT\$)(?:\.|$)",re.I)

def segments(value):
    # No Windows ADS, rooted paths, dot segments, device names, trailing aliases or wildcards.
    bits=re.split(r"[\\/]",value)
    if not value or any(not x or x in (".","..") or x[-1] in ". " or
        any(ord(c)<32 or c in '<>:"|?*' for c in x) or _RESERVED.match(x) for x in bits):
        raise Refusal("unsafe relative path")
    return bits

def route(roots, policies, root_id, category, filename, *, groups=(), probe_fn=probe):
    """Destination preview only: explicit root, explicit category, existing directory, no overwrite."""
    root=unique(roots,root_id)
    if root.get("placement")!="candidate":
        raise Refusal("root not eligible for candidate placement")
    policy=unique(policies,root_id)
    if category not in policy["categories"]:
        raise Refusal("unknown category; classification required")
    names=segments(filename)
    if len(names)!=1:
        raise Refusal("filename must be a single path component")
    relative=segments(policy["categories"][category])
    base=Path(root["path"])
    parent=base.joinpath(*relative)
    dest=parent / names[0]
    if not within(parent,base) or not within(dest,base):
        raise Refusal("destination escapes root")
    if any(r.get("placement") != "candidate" and within(dest, r["path"]) for r in roots):
        raise Refusal("destination overlaps a noncandidate root")
    if any(part.casefold() == ".git" for part in PureWindowsPath(dest).parts):
        raise Refusal("destination overlaps Git metadata")
    for group in groups:
        locations = [group["common_git_dir"], *(w["path"] for w in group["worktrees"])]
        if any(within(dest, location) for location in locations):
            raise Refusal("destination overlaps a registered Git workspace")
    if not probe_fn(parent) or not parent.is_dir():
        raise Refusal("destination directory missing; no automatic creation")
    if probe_fn(dest):
        raise Refusal("destination already exists; no overwrite")
    return dict(status="preview-only",destination=str(dest),root_id=root_id,category=category,
                authorized=False, note="Revalidate live dependencies, permissions and path state before any write.")

def git_executable():
    """Use explicit absolute PATH entries, never implicit current-directory search."""
    cwd = norm(Path.cwd())
    for item in os.environ.get("PATH", "").split(os.pathsep):
        directory = Path(item.strip('"'))
        if not directory.is_absolute() or norm(directory) == cwd:
            continue
        candidate = directory / "git.exe"
        try:
            if probe(candidate) and candidate.is_file():
                return str(candidate)
        except Refusal:
            continue
    raise Refusal("trusted Git executable unavailable on absolute PATH")


def git_metadata(root, *args):
    # Fixed metadata-only commands; no network, hooks, status refresh or source execution.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1", GIT_LITERAL_PATHSPECS="1")
    try:
        result = subprocess.run([git_executable(), "-c", "core.fsmonitor=false",
                                 "-c", "core.untrackedCache=false", "-C", str(root), *args], env=env,
                                capture_output=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Refusal("Git metadata unavailable") from exc
    if result.returncode:
        raise Refusal("Git metadata verification failed")
    try:
        return result.stdout.decode("utf-8")
    except UnicodeError as exc:
        raise Refusal("Git metadata is not valid UTF-8") from exc


# Deliberately bounded: exact conventional filenames, never recursive document reads.
_CONTEXT_PATHS = ("AGENTS.md", "CLAUDE.md", "README.md", "ARCHITECTURE.md",
                  "STATUS.md", "CONTRIBUTING.md", "docs/README.md",
                  "docs/ARCHITECTURE.md", "docs/architecture.md", "docs/operations.md",
                  "pyproject.toml", "package.json", "Cargo.toml", "go.mod",
                  "CMakeLists.txt", "Taskfile.yml", "Makefile")


def project_context(groups, key, *, checkout=None, git_fn=git_metadata):
    """Live identity and bounded tracked entry points; no authority or content inference."""
    g = unique(groups, key)
    registrations = g["worktrees"]
    path = checkout if checkout is not None else g["primary_path"]
    if not PureWindowsPath(path).is_absolute():
        raise Refusal("absolute checkout path required")
    matches = [w for w in registrations if norm(w["path"]) == norm(path)]
    if len(matches) != 1:
        raise Refusal("checkout not uniquely cataloged for identity")
    w = matches[0]
    if w.get("state") != "present" or w.get("locked") or w.get("prunable"):
        raise Refusal("catalog checkout unavailable or held")
    # Probe the catalog spelling, not a caller-controlled path alias.
    root = Path(w["path"])
    if not probe(root) or not root.is_dir():
        raise Refusal("catalog checkout missing")
    if not probe(root / ".git") or not probe(g["common_git_dir"]) or not Path(g["common_git_dir"]).is_dir():
        raise Refusal("common Git directory missing")
    common = git_fn(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    top = git_fn(root, "rev-parse", "--show-toplevel").strip()
    if norm(common) != norm(g["common_git_dir"]) or norm(top) != norm(root):
        raise Refusal("live Git identity differs from catalog")
    head = git_fn(root, "rev-parse", "HEAD").strip()
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", head):
        raise Refusal("unexpected HEAD identity")
    branch = git_fn(root, "branch", "--show-current").strip() or None
    # Verify live registration and HEAD from the same Git common directory.
    records = git_fn(root, "worktree", "list", "--porcelain", "-z").split("\0\0")
    found = []
    for record in records:
        fields = record.split("\0")
        if fields and fields[0].startswith("worktree ") and norm(fields[0][9:]) == norm(root):
            found.append(fields)
    if len(found) != 1 or "HEAD " + head not in found[0] or any(x.startswith(("locked", "prunable")) for x in found[0]):
        raise Refusal("live registration missing, held or changed")
    if ("branch refs/heads/" + branch if branch else "detached") not in found[0]:
        raise Refusal("live branch registration changed")
    entries = git_fn(root, "ls-files", "--stage", "-z", "--", *_CONTEXT_PATHS)
    tracked = {}
    for record in entries.split("\0"):
        if not record:
            continue
        meta, sep, rel = record.partition("\t")
        if not sep:
            raise Refusal("malformed tracked entry point")
        if rel not in _CONTEXT_PATHS:
            # Even literal Git pathspecs may match descendants of a directory.
            segments(rel)
            if any(rel.startswith(name + "/") for name in _CONTEXT_PATHS):
                continue
            raise Refusal("unexpected tracked entry point")
        tracked.setdefault(rel, []).append(meta.split())
    documents = []
    for rel in _CONTEXT_PATHS:
        if rel not in tracked:
            continue
        modes = tracked[rel]
        if len(modes) != 1 or len(modes[0]) != 3 or modes[0][0] not in ("100644", "100755") or modes[0][2] != "0":
            continue
        target = root.joinpath(*segments(rel))
        if probe(target) and target.is_file():
            documents.append(rel)
    return dict(id=g["id"], checkout=str(root), common_git_dir=common, head=head,
                branch=branch, role=w["role"], entry_points=documents,
                catalog_worktree_count=len(registrations),
                authority=g.get("authority", "unverified"), authorized=False,
                status="live-identity-verified-metadata-only",
                scope="Known tracked entry points only; no contents, dirty-state check or authoritative revision selection. Revalidate before writes.")

