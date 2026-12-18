#!/usr/bin/env python3
"""Install the skills listed in a skillset manifest for every agent host on this machine.

Dry run by default: prints the plan. Pass --apply to run it.

- Manifest: skillset.json (default: fetched from MageeSoft/agent-skills on GitHub).
- Host paths: agent-cleanup's catalog.json (sibling skill if installed, else GitHub).
- Installer: `gh skill install ... --scope user --force` (one call per host; gh only
  honours the last --agent flag).
- Duplicate-safe: a host that already reads another selected host's folder (catalog
  `skills_compat`, e.g. Grok reads ~/.claude/skills) is not installed separately, and
  copies this tool previously put in that host's own folder are moved to a trash folder.

Stdlib only. Works on Windows, macOS and Linux.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_REPO = "MageeSoft/agent-skills"
CATALOG_PATH = "skills/agent-cleanup/references/catalog.json"
HERE = Path(__file__).resolve().parent
HOME = Path.home()

# gh skill's install destination differs from the catalog's first skills_user entry
# for these hosts (verified with `gh skill list`): codex installs into ~/.agents/skills.
GH_DEST_OVERRIDE = {"codex": "~/.agents/skills"}

# Hosts this tool manages. Other catalog agents are ignored unless named in the manifest.
DEFAULT_HOSTS = [
    "claude-code", "grok", "codex", "cursor", "gemini-cli", "antigravity",
    "opencode", "kiro-cli", "pi", "github-copilot",
]


def gh(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", check=check)


def gh_raw(repo: str, path: str) -> str:
    return gh("api", f"repos/{repo}/contents/{path}", "-H", "Accept: application/vnd.github.raw").stdout


def expand(template: str) -> Path:
    return Path(os.path.expanduser(template.replace("/", os.sep)))


def load_json(local: Path | None, repo: str, path: str) -> dict[str, Any]:
    if local and local.is_file():
        return json.loads(local.read_text(encoding="utf-8"))
    return json.loads(gh_raw(repo, path))


def host_root(dest: Path) -> Path:
    # ~/.claude/skills -> ~/.claude ; ~/.pi/agent/skills -> ~/.pi/agent
    return dest.parent


def host_present(agent: dict[str, Any]) -> bool:
    """A host counts as present when its config root has something besides skill folders."""
    users = agent.get("skills_user") or []
    if not users:
        return False
    root = host_root(expand(users[0]))
    if not root.is_dir() or root == HOME:
        return False
    return _real_content(root, depth=2)


SKILL_ONLY = {"skills", "commands", ".skill-lock.json", ".skill-sync-trash"}


def _real_content(d: Path, depth: int) -> bool:
    """True if d holds anything besides skill folders (which installers create on their own)."""
    try:
        entries = list(d.iterdir())
    except OSError:
        return False
    for e in entries:
        if e.name in SKILL_ONLY:
            continue
        if e.is_file() or depth <= 0 or _real_content(e, depth - 1):
            return True
    return False


def gh_dest(agent: dict[str, Any]) -> Path:
    return expand(GH_DEST_OVERRIDE.get(agent["id"], (agent.get("skills_user") or [""])[0]))


def reads(agent: dict[str, Any]) -> set[Path]:
    paths = list(agent.get("skills_user") or []) + list(agent.get("skills_compat") or [])
    if agent["id"] in GH_DEST_OVERRIDE:
        paths.append(GH_DEST_OVERRIDE[agent["id"]])
    return {expand(p).resolve() for p in paths}


def github_repo_of(skill_md: Path) -> str | None:
    try:
        for line in skill_md.read_text(encoding="utf-8", errors="replace").splitlines()[:40]:
            s = line.strip()
            if s.startswith("github-repo:"):
                return s.split(":", 1)[1].strip().strip('"').rstrip("/").removesuffix(".git").lower()
    except OSError:
        pass
    return None


def plan(manifest: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    agents = {a["id"]: a for a in catalog["agents"] if a.get("gh_agent")}
    wanted = manifest.get("hosts", "auto")
    candidates = DEFAULT_HOSTS if wanted == "auto" else list(wanted)
    excluded = set(manifest.get("exclude_hosts") or [])
    present = [h for h in candidates if h in agents and h not in excluded
               and (wanted != "auto" or host_present(agents[h]))]

    # Choose install destinations; skip a host whose read set already covers a chosen dest.
    install: dict[Path, str] = {}
    for h in present:
        dest = gh_dest(agents[h]).resolve()
        install.setdefault(dest, h)
    covered: dict[str, str] = {}
    for h in present:
        own = gh_dest(agents[h]).resolve()
        others = {d for d, owner in install.items() if owner != h and d != own}
        hit = sorted(reads(agents[h]) & others)
        if hit and install.get(own) == h:
            covered[h] = str(hit[0])
            del install[own]

    # Prune copies this manifest's sources put in any known host folder that is not an
    # install target now: hosts skipped for compat, hosts no longer installed, and shared
    # dirs like ~/.agents/skills that a present host would read as a second copy.
    repos = {s["repo"].lower() for s in manifest["sources"]}
    targets = set(install)
    known = {gh_dest(agents[h]).resolve() for h in DEFAULT_HOSTS if h in agents}
    prune: list[Path] = []
    for folder in sorted(known - targets):
        if not folder.is_dir():
            continue
        for d in folder.iterdir():
            md = d / "SKILL.md"
            repo = github_repo_of(md) if md.is_file() else None
            if repo and repo.split("github.com/")[-1] in repos:
                prune.append(d)

    chosen = set(install)
    multi = {h: sorted(str(d) for d in reads(agents[h]) & chosen)
             for h in present if len(reads(agents[h]) & chosen) > 1}

    return {
        "present": present,
        "multi_copy": multi,
        "install": {owner: str(dest) for dest, owner in install.items()},
        "covered": covered,
        "prune": [str(p) for p in prune],
        "sources": manifest["sources"],
    }


def apply(p: dict[str, Any]) -> int:
    failures = 0
    for host in p["install"]:
        for src in p["sources"]:
            names = src["skills"]
            calls = [["--all"]] if names == "*" else [[n] for n in names]
            for extra in calls:
                cmd = ["skill", "install", src["repo"], *extra, "--agent", host, "--scope", "user", "--force"]
                r = gh(*cmd, check=False)
                ok = r.returncode == 0
                failures += not ok
                print(f"{'ok  ' if ok else 'FAIL'} gh {' '.join(cmd)}")
                if not ok:
                    print("     " + (r.stderr or r.stdout).strip().replace("\n", "\n     "))
    if p["prune"]:
        trash = HOME / ".agents" / ".skill-sync-trash" / dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        for d in map(Path, p["prune"]):
            target = trash / f"{d.parent.parent.name}{d.parent.name}" / d.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(d), str(target))
            print(f"moved duplicate {d} -> {target}")
    return 1 if failures else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="install and prune (default: print plan only)")
    ap.add_argument("--manifest", help="local skillset.json (default: fetched from --repo)")
    ap.add_argument("--repo", default=DEFAULT_REPO, help=f"repo holding skillset.json (default {DEFAULT_REPO})")
    ap.add_argument("--json", action="store_true", help="print the plan as JSON")
    args = ap.parse_args()

    if shutil.which("gh") is None or gh("auth", "status", check=False).returncode != 0:
        print("gh CLI missing or not signed in. Install GitHub CLI and run `gh auth login`.", file=sys.stderr)
        return 2

    manifest = load_json(Path(args.manifest) if args.manifest else None, args.repo, "skillset.json")
    catalog = load_json(HERE.parent.parent / "agent-cleanup" / "references" / "catalog.json", args.repo, CATALOG_PATH)
    p = plan(manifest, catalog)

    if args.json:
        print(json.dumps(p, indent=2))
    else:
        print("Hosts found:", ", ".join(p["present"]) or "none")
        for h, d in p["install"].items():
            print(f"  install -> {h:14} {d}")
        for h, via in p["covered"].items():
            print(f"  skip       {h:14} already reads {via}")
        for h, ds in p["multi_copy"].items():
            print(f"  warning    {h:14} will see each skill {len(ds)} times: {', '.join(ds)}")
        for d in p["prune"]:
            print(f"  prune      {d}")
        print("Sources:", ", ".join(f"{s['repo']}:{s['skills']}" for s in p["sources"]))
    if not args.apply:
        print("\nDry run. Re-run with --apply to install." if not args.json else "", end="\n" if not args.json else "")
        return 0
    return apply(p)


if __name__ == "__main__":
    sys.exit(main())
