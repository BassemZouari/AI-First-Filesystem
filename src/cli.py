"""Standalone Windows-first local workspace discovery and drift audit."""
import argparse
import json
from pathlib import Path
import ntpath
import re
import os
import sys
import workspace_discovery as core

VERSION = "0.1.0-preview.1"


def require(condition, reason):
    if not condition:
        raise core.Refusal(reason)


def local_path(value):
    require(isinstance(value, str), "path must be a string")
    drive, tail = ntpath.splitdrive(value)
    require(bool(re.fullmatch(r"[A-Za-z]:", drive)) and tail.startswith(("/", "\\")), "absolute local Windows drive path required")
    if tail.strip("/\\"):
        core.segments(tail[1:].rstrip("/\\"))
    return value


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9._-]{0,127}", value) is not None, "invalid logical ID")
    return value


def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def validate_config(data):
    require(isinstance(data, dict) and type(data.get("schema_version")) is int and data["schema_version"] == 1, "unsupported registry schema")
    require(set(data) == {"schema_version", "roots", "groups", "policies"}, "registry fields must be schema_version, roots, groups, policies")
    roots, groups, policies = (data[name] for name in ("roots", "groups", "policies"))
    require(all(isinstance(x, list) for x in (roots, groups, policies)), "registry collections must be arrays")
    require(bool(roots or groups), "registry has no roots or repositories to inspect")
    ids, owners, registered, policy_ids = set(), set(), set(), set()
    root_paths = set()
    root_ids = set()
    for root in roots:
        require(isinstance(root, dict) and set(root) == {"id", "path", "kind", "placement"}, "invalid root fields")
        key = identifier(root.get("id")); require(key not in ids, "duplicate identity"); ids.add(key); root_ids.add(key)
        path = core.norm(local_path(root.get("path"))); require(path not in root_paths, "duplicate root path"); root_paths.add(path)
        require(isinstance(root.get("kind"), str) and bool(root["kind"]), "root kind required")
        require(root.get("placement") in ("candidate", "protected", "restricted", "unresolved", "inbox"), "unknown root placement")
    for group in groups:
        require(isinstance(group, dict) and {"id", "primary_path", "common_git_dir", "worktrees"} <= set(group) <= {"id", "primary_path", "common_git_dir", "worktrees", "authority"}, "invalid group fields")
        key = identifier(group.get("id")); require(key.startswith("git."), "Git identity must start with git."); require(key not in ids, "duplicate identity"); ids.add(key)
        primary = core.norm(local_path(group.get("primary_path")))
        common = core.norm(local_path(group.get("common_git_dir")))
        require(common not in owners, "duplicate repository owner"); owners.add(common)
        rows = group.get("worktrees"); require(isinstance(rows, list) and bool(rows), "worktree registrations required")
        primary_count = 0
        for row in rows:
            require(isinstance(row, dict) and set(row) == {"path", "role", "state", "locked", "prunable"}, "invalid worktree fields")
            path = core.norm(local_path(row.get("path")))
            require(path not in registered, "duplicate checkout registration"); registered.add(path)
            primary_count += path == primary
            require(row.get("role") == ("primary-registration" if path == primary else "linked-worktree"), "inconsistent checkout role")
            require(row.get("state") in ("present", "missing"), "invalid checkout state")
            require(type(row.get("locked")) is bool and type(row.get("prunable")) is bool, "worktree flags must be booleans")
        require(primary_count == 1, "primary must be registered exactly once")
        require(isinstance(group.get("authority", "unverified"), str), "authority annotation must be text")
    for policy in policies:
        require(isinstance(policy, dict) and set(policy) == {"id", "categories"}, "invalid policy fields")
        key = identifier(policy.get("id")); require(key in root_ids and key not in policy_ids, "duplicate or unknown policy root"); policy_ids.add(key)
        categories = policy.get("categories"); require(isinstance(categories, dict), "categories must be an object")
        for name, value in categories.items():
            identifier(name); require(isinstance(value, str), "category path must be a string"); core.segments(value)
    return roots, groups, policies


def load_config(path):
    path = Path(path).absolute()
    local_path(str(path)); require(core.probe(path) and path.is_file(), "registry unavailable")
    require(path.stat().st_size <= 2 * 1024 * 1024, "registry too large")
    with path.open("rb") as stream:
        payload = stream.read(2 * 1024 * 1024 + 1)
    require(len(payload) <= 2 * 1024 * 1024, "registry too large")
    return validate_config(json.loads(payload.decode("utf-8-sig"), object_pairs_hook=no_duplicate_keys))


def native_rows(raw):
    require(raw.endswith("\0\0"), "incomplete native worktree inventory")
    records, seen = [], set()
    for block in raw[:-2].split("\0\0"):
        fields = block.split("\0")
        require(bool(fields) and fields[0].startswith("worktree ") and not any(x.startswith("worktree ") for x in fields[1:]), "invalid native registration")
        require("bare" not in fields[1:], "bare repositories are outside preview scope")
        path = local_path(fields[0][9:]); key = core.norm(path)
        require(key not in seen, "duplicate native registration"); seen.add(key)
        records.append(dict(path=path, locked=any(x == "locked" or x.startswith("locked ") for x in fields[1:]), prunable=any(x == "prunable" or x.startswith("prunable ") for x in fields[1:])))
    require(bool(records), "empty native registration list")
    return records


def inventory(path):
    path = local_path(path); require(core.probe(path) and Path(path).is_dir(), "checkout unavailable")
    require(core.probe(Path(path) / ".git"), "checkout Git metadata unavailable")
    top = core.git_metadata(path, "rev-parse", "--show-toplevel").rstrip("\r\n")
    require(core.norm(local_path(top)) == core.norm(path), "checkout root required")
    common = local_path(core.git_metadata(path, "rev-parse", "--path-format=absolute", "--git-common-dir").rstrip("\r\n"))
    require(core.probe(common) and Path(common).is_dir(), "common Git directory unavailable")
    rows = native_rows(core.git_metadata(path, "worktree", "list", "--porcelain", "-z"))
    require(sum(core.norm(r["path"]) == core.norm(path) for r in rows) == 1, "selected checkout not registered")
    return common, rows


def verify_checkout_identity(checkout, common):
    require(core.probe(Path(checkout) / ".git"), "checkout Git metadata missing")
    top = core.git_metadata(checkout, "rev-parse", "--show-toplevel").rstrip("\r\n")
    owner = core.git_metadata(checkout, "rev-parse", "--path-format=absolute", "--git-common-dir").rstrip("\r\n")
    require(core.norm(local_path(top)) == core.norm(checkout) and core.norm(local_path(owner)) == core.norm(common), "checkout identity differs")


def inspect(repo, key):
    identifier(key); require(key.startswith("git."), "Git identity must start with git.")
    common, rows = inventory(repo)
    primary = rows[0]["path"]
    for i, row in enumerate(rows):
        row["role"] = "primary-registration" if i == 0 else "linked-worktree"
        row["state"] = "present" if core.probe(row["path"]) and Path(row["path"]).is_dir() else "missing"
        if row["state"] == "present":
            verify_checkout_identity(row["path"], common)
    group = dict(id=key, primary_path=primary, common_git_dir=common, authority="unverified", worktrees=rows)
    validate_config(dict(schema_version=1, roots=[], groups=[group], policies=[]))
    return dict(status="registry-candidate-only", group=group, authorized=False)


def audit(roots, groups):
    findings, errors = [], []
    for root in roots:
        try:
            require(core.probe(root["path"]) and Path(root["path"]).is_dir(), "root unavailable")
        except (OSError, ValueError):
            errors.append(dict(code="root_unavailable", id=root["id"]))
    count = 0
    for group in groups:
        key = group["id"]
        try:
            common, rows = inventory(group["primary_path"])
            require(core.norm(common) == core.norm(group["common_git_dir"]), "common Git identity differs")
            require(core.norm(rows[0]["path"]) == core.norm(group["primary_path"]), "primary registration differs")
        except (OSError, ValueError):
            errors.append(dict(code="repository_inventory_unavailable", id=key)); continue
        actual = {core.norm(r["path"]):r for r in rows}; expected = {core.norm(r["path"]):r for r in group["worktrees"]}; count += len(actual)
        for path in sorted(expected.keys() - actual.keys()):
            findings.append(dict(code="catalog_registration_missing_from_git", id=key, path=path))
        for path in sorted(actual.keys() - expected.keys()):
            findings.append(dict(code="native_registration_missing_from_catalog", id=key, path=path))
        for path, row in actual.items():
            if row["prunable"]:
                findings.append(dict(code="prunable_registration", id=key, path=path))
            if path in expected and any(row[k] != expected[path][k] for k in ("locked", "prunable")):
                findings.append(dict(code="registration_flags_changed", id=key, path=path))
            try:
                present = core.probe(row["path"]) and Path(row["path"]).is_dir()
                if path in expected and present != (expected[path]["state"] == "present"):
                    findings.append(dict(code="checkout_presence_changed", id=key, path=path))
                if present:
                    try:
                        verify_checkout_identity(row["path"], common)
                    except (OSError, ValueError):
                        errors.append(dict(code="checkout_identity_unverified", id=key, path=path))
            except (OSError, ValueError):
                errors.append(dict(code="checkout_unavailable", id=key, path=path))
    status = "incomplete" if errors else "review_required" if findings else "no_new_drift_observed"
    return dict(status=status, authorized=False, roots_checked=len(roots), identities=len(groups), native_registrations=count, findings=findings, errors=errors, scope="Configured roots and native registrations only; no recursive inventory, content or mutation.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--config", help="Explicit local registry JSON path; keep private")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("roots", "projects", "audit"):
        sub.add_parser(name)
    p = sub.add_parser("inspect"); p.add_argument("id"); p.add_argument("checkout")
    p = sub.add_parser("resolve"); p.add_argument("id")
    p = sub.add_parser("context"); p.add_argument("id"); p.add_argument("--checkout")
    p = sub.add_parser("describe"); p.add_argument("path")
    p = sub.add_parser("route"); p.add_argument("root"); p.add_argument("category"); p.add_argument("filename")
    args = parser.parse_args(argv)
    try:
        require(os.name == "nt", "this preview supports Windows only")
        if args.cmd == "inspect":
            require(args.config is None, "inspect does not use a registry")
            result = inspect(args.checkout, args.id)
        else:
            require(args.config is not None, "--config is required")
            roots, groups, policies = load_config(args.config)
            if args.cmd == "roots": result = roots
            elif args.cmd == "projects": result = [dict(id=g["id"], primary_path=g["primary_path"], worktrees=len(g["worktrees"]), authority=g.get("authority", "unverified")) for g in groups]
            elif args.cmd == "resolve": result = core.resolve(roots, groups, args.id)
            elif args.cmd == "context": result = core.project_context(groups, args.id, checkout=local_path(args.checkout) if args.checkout is not None else None)
            elif args.cmd == "describe": result = core.describe(roots, groups, local_path(args.path))
            elif args.cmd == "route": result = core.route(roots, policies, args.root, args.category, args.filename, groups=groups)
            else: result = audit(roots, groups)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        if args.cmd == "audit": return {"no_new_drift_observed":0, "review_required":1, "incomplete":2}[result["status"]]
        return 0
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        reason = str(exc) if isinstance(exc, core.Refusal) else "invalid or unavailable local input"
        print(json.dumps(dict(status="refused", reason=reason, authorized=False), ensure_ascii=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())