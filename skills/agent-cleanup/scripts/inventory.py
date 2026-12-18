#!/usr/bin/env python3
"""Inventory user-owned skills, plugins, MCP configs, and lockfiles."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterable, NamedTuple

SCRIPT_DIR = Path(__file__).resolve().parent
CATALOG_PATH = SCRIPT_DIR.parent / "references" / "catalog.json"

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", re.S)
KEY_RE = re.compile(r"^([A-Za-z0-9_.-]+)\s*:\s*(.*)$")


def load_catalog() -> dict[str, Any]:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def unique_paths(paths: Iterable[Path]) -> list[Path]:
    seen: set[str] = set()
    out: list[Path] = []
    for raw in paths:
        try:
            resolved = raw.expanduser()
            if not resolved.exists():
                continue
            key = str(resolved.resolve()).lower() if os.name == "nt" else str(resolved.resolve())
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        out.append(resolved)
    return out


def discover_homes() -> list[Path]:
    candidates: list[Path] = []
    for key in ("HOME", "USERPROFILE"):
        value = os.environ.get(key)
        if value:
            candidates.append(Path(value))
    candidates.append(Path.home())

    wsl = _wsl_windows_home()
    if wsl:
        candidates.append(wsl)

    mnt = Path("/mnt/c/Users")
    if mnt.is_dir():
        env_user = os.environ.get("USERPROFILE")
        if env_user:
            win = Path("/mnt/c/Users") / Path(env_user).name
            if win.is_dir():
                candidates.append(win)
        else:
            for child in mnt.iterdir():
                name = child.name.lower()
                if name in {"public", "default", "default user", "all users"}:
                    continue
                if child.is_dir():
                    candidates.append(child)

    return unique_paths(candidates)


def _wsl_windows_home() -> Path | None:
    if os.name != "nt":
        return None
    try:
        linux_home = subprocess.check_output(
            ["wsl", "-e", "sh", "-c", "printf %s \"$HOME\""],
            text=True,
            timeout=5,
            stderr=subprocess.DEVNULL,
        ).strip()
        if not linux_home:
            return None
        win = subprocess.check_output(
            ["wsl", "-e", "wslpath", "-w", linux_home],
            text=True,
            timeout=5,
            stderr=subprocess.DEVNULL,
        ).strip()
        return Path(win) if win else None
    except (OSError, subprocess.SubprocessError):
        return None


def expand_template(template: str, home: Path) -> Path:
    mapping = {
        "HOME": str(home),
        "USERPROFILE": os.environ.get("USERPROFILE", str(home)),
        "APPDATA": os.environ.get("APPDATA", str(home / "AppData" / "Roaming")),
        "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")),
        "XDG_CONFIG_HOME": os.environ.get("XDG_CONFIG_HOME", str(home / ".config")),
    }
    path = template
    for key, value in mapping.items():
        path = path.replace("{" + key + "}", value)
    if path.startswith("~/"):
        return home / path[2:]
    if path == "~":
        return home
    return Path(path)


def _indent_units(line: str) -> int:
    units = 0
    for char in line:
        if char == " ":
            units += 1
        elif char == "\t":
            units += 2
        else:
            break
    return units


def parse_frontmatter(text: str) -> dict[str, str]:
    """Parse flat and nested YAML frontmatter. No extra dependencies.

    `gh skill install` writes a nested block, which becomes dotted keys:

        metadata:
            github-repo: https://github.com/owner/repo
    """
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}
    data: dict[str, str] = {}
    stack: list[tuple[int, str]] = []
    for raw in match.group(1).splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = _indent_units(raw)
        key_match = KEY_RE.match(raw.strip())
        if not key_match:
            continue
        key = key_match.group(1)
        value = key_match.group(2).strip().strip("'\"")
        while stack and indent <= stack[-1][0]:
            stack.pop()
        full = f"{stack[-1][1]}.{key}" if stack else key
        data[full] = value
        # An empty value opens a nested map. `|` / `>` are block scalars, not maps.
        if value == "":
            stack.append((indent, full))
    return data


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_symlink(path: Path) -> bool:
    try:
        return path.is_symlink() or bool(path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return path.is_symlink()


def classify_skill_scope(path: Path, catalog: dict[str, Any]) -> str:
    text = str(path).replace("\\", "/").lower()
    if "/bundled/" in text:
        return "bundled"
    if "/plugins/" in text or "/installed-plugins/" in text or "claude extensions" in text:
        return "plugin"
    if "/skills/synced/" in text:
        return "synced"
    if "/managed" in text:
        return "managed"
    return "user"


def _has_gh_metadata(frontmatter: dict[str, str]) -> bool:
    for key, value in frontmatter.items():
        if key.lower() == "metadata.github-repo" and str(value).strip():
            return True
    return False


def _has_source_url(frontmatter: dict[str, str]) -> bool:
    for key, value in frontmatter.items():
        lowered = key.lower()
        if lowered in {"sourceurl", "source_url", "metadata.sourceurl"} or "sourceurl" in lowered:
            return True
        if "source" in lowered and "github" in (value or "").lower():
            return True
    return False


def classify_installer(path: Path, frontmatter: dict[str, str], npx_lock_names: set[str]) -> str:
    """First match wins. Nested `metadata.github-repo` is gh-skill.

    A skill name that merely appears in a lockfile is not npx-skills.
    `~/.agents/.skill-lock.json` is written by `gh skill` and is not consulted
    here. Only `skills-lock.json` / `.skills.json` names count, and only after
    stronger path and frontmatter signals miss.
    """
    text = str(path).replace("\\", "/").lower()
    name = frontmatter.get("name") or path.parent.name
    if _has_gh_metadata(frontmatter):
        return "gh-skill"
    if _has_source_url(frontmatter):
        return "gh-skill"
    if is_symlink(path.parent) or is_symlink(path):
        return "npx-skills"
    if "/plugins/" in text or "/installed-plugins/" in text:
        return "plugin"
    if "/skills/synced/" in text:
        return "claude-ai-sync"
    if "/bundled/" in text:
        return "bundled"
    if name in npx_lock_names:
        return "npx-skills"
    return "manual"


def protected(path: Path, name: str, catalog: dict[str, Any]) -> bool:
    if name in catalog.get("protected_skill_names", []):
        return True
    text = str(path).replace("\\", "/")
    for glob in catalog.get("never_delete_globs", []):
        token = glob.replace("/**", "").replace("~", "")
        if token and token.replace("\\", "/") in text.replace("\\", "/"):
            if "bundled" in glob and "bundled" in text.replace("\\", "/"):
                return True
            if any(part in text for part in ("mcp_credentials.json", "auth.json", ".credentials.json")):
                return True
    return False


def iter_skill_md(root: Path, skip_names: set[str], nested: bool = True) -> Iterable[Path]:
    if not root.exists():
        return
    if root.is_file() and root.name == "SKILL.md":
        yield root
        return
    if not root.is_dir():
        return
    if not nested:
        # User, compat, and bundled roots load a skill folder that sits directly
        # in the root. Nested trees such as Claude's synced/ are a separate root.
        for child in root.iterdir():
            if not child.is_dir() or child.name in skip_names or child.name.startswith("."):
                continue
            skill_md = child / "SKILL.md"
            if skill_md.is_file():
                yield skill_md
        return
    for dirpath, dirnames, filenames in os.walk(root):
        # Hosts do not load dot-directories (.trash, .git, .staging, ...).
        dirnames[:] = [d for d in dirnames if d not in skip_names and not d.startswith(".")]
        if "SKILL.md" in filenames:
            yield Path(dirpath) / "SKILL.md"
            dirnames[:] = []


USER_SCOPE_KEYS = ("skills_user", "skills_compat", "skills_synced", "skills_bundled")
KIND_RANK = {
    "skills_user": 0,
    "skills_project": 1,
    "skills_synced": 2,
    "skills_bundled": 3,
    "skills_compat": 4,
    "shared": 0,
}


class HostRoot(NamedTuple):
    key: str
    host: str
    kind: str
    order: int


def norm_path(path: Path) -> str:
    try:
        resolved = path.expanduser().resolve()
    except OSError:
        resolved = path.expanduser()
    text = str(resolved).replace("\\", "/").rstrip("/")
    if os.name == "nt":
        text = text.lower()
    return text


def is_under(child: str, root: str) -> bool:
    if not root:
        return False
    return child == root or child.startswith(root + "/")


def hidden_under_skill_root(path: Path) -> bool:
    """True when a dot-directory sits under a skills/ or commands/ root."""
    armed = False
    for part in path.parts:
        if armed and part.startswith("."):
            return True
        if part.lower() in {"skills", "commands"}:
            armed = True
    return False


def _shared_templates(catalog: dict[str, Any], key: str) -> set[str]:
    return set(catalog.get("shared", {}).get(key) or [])


def build_host_roots(
    homes: list[Path],
    catalog: dict[str, Any],
    project: Path | None,
) -> tuple[list[HostRoot], dict[str, list[str]]]:
    """User-scope roots as absolute prefixes. Longest prefix wins later.

    Project templates are anchored at `project` only. Shared user dirs are
    host `shared`; `readers` lists catalog agents whose user-scope paths
    include that directory.
    """
    roots: list[HostRoot] = []
    readers: dict[str, list[str]] = {}
    shared_user = _shared_templates(catalog, "skills_user")
    shared_project = _shared_templates(catalog, "skills_project")
    order = 0
    for home in homes:
        for template in catalog.get("shared", {}).get("skills_user") or []:
            key = norm_path(expand_template(template, home))
            roots.append(HostRoot(key, "shared", "shared", order))
            readers.setdefault(key, [])
        order += 1
        for agent in catalog.get("agents", []):
            agent_order = order
            for kind in USER_SCOPE_KEYS:
                for template in agent.get(kind) or []:
                    key = norm_path(expand_template(template, home))
                    if template in shared_user:
                        bucket = readers.setdefault(key, [])
                        if agent["id"] not in bucket:
                            bucket.append(agent["id"])
                        continue
                    roots.append(HostRoot(key, agent["id"], kind, agent_order))
            order += 1
    if project is not None:
        for template in catalog.get("shared", {}).get("skills_project") or []:
            key = norm_path(project / template)
            roots.append(HostRoot(key, "shared", "shared", order))
            readers.setdefault(key, [])
        order += 1
        for agent in catalog.get("agents", []):
            agent_order = order
            for template in agent.get("skills_project") or []:
                key = norm_path(project / template)
                if template in shared_project:
                    bucket = readers.setdefault(key, [])
                    if agent["id"] not in bucket:
                        bucket.append(agent["id"])
                    continue
                roots.append(HostRoot(key, agent["id"], "skills_project", agent_order))
            order += 1
    return roots, readers


def attribute_host(
    path: Path,
    roots: list[HostRoot],
    readers_by_key: dict[str, list[str]],
) -> tuple[str, list[str]]:
    child = norm_path(path)
    matches = [root for root in roots if is_under(child, root.key)]
    readers: list[str] = []
    seen: set[str] = set()
    for root in sorted(matches, key=lambda item: item.order):
        if root.host == "shared":
            for agent_id in readers_by_key.get(root.key, []):
                if agent_id not in seen:
                    seen.add(agent_id)
                    readers.append(agent_id)
        elif root.host not in seen:
            seen.add(root.host)
            readers.append(root.host)
    if not matches:
        text = str(path).replace("\\", "/").lower()
        if "/.agents/" in text or "/.github/skills" in text:
            return "shared", readers
        return "unknown", readers
    best = min(matches, key=lambda item: (-len(item.key), KIND_RANK.get(item.kind, 9), item.order))
    return best.host, readers


def collect_lock_names(homes: list[Path], catalog: dict[str, Any], project: Path | None) -> set[str]:
    names: set[str] = set()
    candidates: list[Path] = []
    for home in homes:
        for entry in catalog.get("lockfiles", []):
            # gh skill writes ~/.agents/.skill-lock.json (installer skills-cli).
            # Name membership there must not classify a skill as npx-skills.
            if entry.get("installer") != "npx-skills":
                continue
            path = entry["path"]
            if path.startswith("~"):
                candidates.append(expand_template(path, home))
            elif project is not None and entry.get("scope") == "project":
                candidates.append(project / path)
    if project is not None:
        candidates.append(project / "skills-lock.json")
        candidates.append(project / ".skills.json")
    for path in candidates:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        names.update(_lockfile_skill_names(data))
    return names


def _lockfile_skill_names(data: Any) -> set[str]:
    names: set[str] = set()
    if isinstance(data, dict):
        skills = data.get("skills") or data.get("lock") or data
        if isinstance(skills, dict):
            names.update(str(k) for k in skills.keys())
        elif isinstance(skills, list):
            for item in skills:
                if isinstance(item, dict):
                    name = item.get("name") or item.get("skill") or item.get("id")
                    if name:
                        names.add(str(name))
                elif isinstance(item, str):
                    names.add(item)
    return names


def scan_skills(
    homes: list[Path],
    catalog: dict[str, Any],
    npx_lock_names: set[str],
    project: Path | None,
    host_roots: list[HostRoot],
    readers_by_key: dict[str, list[str]],
) -> list[dict[str, Any]]:
    skip = set(catalog.get("catch_all", {}).get("skip_dir_names", []))
    found: dict[str, dict[str, Any]] = {}

    roots: list[Path] = []
    for home in homes:
        for agent in catalog.get("agents", []):
            for key in USER_SCOPE_KEYS:
                for template in agent.get(key) or []:
                    roots.append(expand_template(template, home))
        for template in catalog.get("shared", {}).get("skills_user") or []:
            roots.append(expand_template(template, home))
    if project is not None:
        for agent in catalog.get("agents", []):
            for template in agent.get("skills_project") or []:
                roots.append(project / template)
        for template in catalog.get("shared", {}).get("skills_project") or []:
            roots.append(project / template)

    for root in roots:
        for skill_md in iter_skill_md(root, skip):
            _record_skill(skill_md, catalog, npx_lock_names, found, host_roots, readers_by_key)

    for home in homes:
        for pattern in ("*/skills/*/SKILL.md", ".config/*/skills/*/SKILL.md"):
            for skill_md in home.glob(pattern):
                _record_skill(skill_md, catalog, npx_lock_names, found, host_roots, readers_by_key)

    return sorted(found.values(), key=lambda row: (row["name"], row["path"]))


def _source_url(frontmatter: dict[str, str]) -> str | None:
    return (
        frontmatter.get("sourceURL")
        or frontmatter.get("source_url")
        or frontmatter.get("metadata.sourceURL")
        or frontmatter.get("metadata.github-repo")
        or frontmatter.get("metadata.source")
    )


def _record_skill(
    skill_md: Path,
    catalog: dict[str, Any],
    npx_lock_names: set[str],
    found: dict[str, dict[str, Any]],
    host_roots: list[HostRoot],
    readers_by_key: dict[str, list[str]],
) -> None:
    if hidden_under_skill_root(skill_md):
        return
    try:
        text = skill_md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    frontmatter = parse_frontmatter(text)
    name = frontmatter.get("name") or skill_md.parent.name
    key = str(skill_md.resolve()) if skill_md.exists() else str(skill_md)
    try:
        link_target = str(skill_md.parent.resolve()) if is_symlink(skill_md.parent) else None
    except OSError:
        link_target = None
    host, readers = attribute_host(skill_md, host_roots, readers_by_key)
    found[key] = {
        "kind": "skill",
        "name": name,
        "path": str(skill_md.parent),
        "skill_md": str(skill_md),
        "host": host,
        "readers": readers,
        "scope": classify_skill_scope(skill_md, catalog),
        "installer": classify_installer(skill_md, frontmatter, npx_lock_names),
        "identity": file_sha256(skill_md),
        "symlink": bool(link_target),
        "symlink_target": link_target,
        "source_url": _source_url(frontmatter),
        "description": (frontmatter.get("description") or "")[:200],
        "protected": protected(skill_md, name, catalog),
    }


def scan_plugins(homes: list[Path], catalog: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for home in homes:
        for agent in catalog.get("agents", []):
            for template in agent.get("plugin_manifests", []) or []:
                path = expand_template(template, home)
                if path.is_file():
                    rows.append(
                        {
                            "kind": "plugin-manifest",
                            "host": agent["id"],
                            "path": str(path),
                            "size": path.stat().st_size,
                        }
                    )
            for template in agent.get("plugin_cache", []) or []:
                root = expand_template(template, home)
                if root.is_dir():
                    rows.append(
                        {
                            "kind": "plugin-cache",
                            "host": agent["id"],
                            "path": str(root),
                            "entries": [p.name for p in root.iterdir()][:50],
                        }
                    )
            for template in agent.get("plugins_user", []) or []:
                root = expand_template(template, home)
                if not root.is_dir():
                    continue
                for child in root.iterdir():
                    if not child.is_dir():
                        continue
                    if child.name in {"cache", "data"}:
                        continue
                    rows.append(
                        {
                            "kind": "plugin",
                            "host": agent["id"],
                            "name": child.name,
                            "path": str(child),
                        }
                    )
    return rows


def extract_mcp_entries(path: Path, host: str, scope: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return rows
    servers: dict[str, Any] = {}
    if path.suffix.lower() == ".toml":
        servers = _toml_mcp_servers(raw)
    else:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return rows
        servers = _json_mcp_servers(data)
        for project_path, proj in (data.get("projects") or {}).items() if isinstance(data.get("projects"), dict) else []:
            nested = (proj or {}).get("mcpServers") if isinstance(proj, dict) else None
            if not nested:
                continue
            for name, cfg in nested.items():
                rows.append(_mcp_row(name, cfg, path, host, "local", project_path))
    for name, cfg in servers.items():
        rows.append(_mcp_row(name, cfg, path, host, scope, None))
    return rows


def _json_mcp_servers(data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        return {}
    for key in ("mcpServers", "servers", "mcp_servers"):
        value = data.get(key)
        if isinstance(value, dict):
            return value
    mcp = data.get("mcp")
    if isinstance(mcp, dict):
        for key in ("servers", "mcpServers"):
            value = mcp.get(key)
            if isinstance(value, dict):
                return value
    return {}


def _toml_mcp_servers(raw: str) -> dict[str, Any]:
    try:
        import tomllib
    except ImportError:  # pragma: no cover
        return {}
    try:
        data = tomllib.loads(raw)
    except Exception:
        return {}
    servers = data.get("mcp_servers") or data.get("mcpServers")
    if isinstance(servers, dict):
        return servers
    mcp = data.get("mcp")
    if isinstance(mcp, dict) and isinstance(mcp.get("servers"), dict):
        return mcp["servers"]
    return {}


def _mcp_row(
    name: str,
    cfg: Any,
    path: Path,
    host: str,
    scope: str,
    project_path: str | None,
) -> dict[str, Any]:
    cfg = cfg or {}
    command = cfg.get("command") if isinstance(cfg, dict) else None
    args = cfg.get("args") if isinstance(cfg, dict) else None
    url = cfg.get("url") if isinstance(cfg, dict) else None
    enabled = True
    if isinstance(cfg, dict) and "enabled" in cfg:
        enabled = bool(cfg.get("enabled"))
    return {
        "kind": "mcp",
        "name": name,
        "host": host,
        "scope": scope,
        "path": str(path),
        "project_path": project_path,
        "command": command,
        "args": args if isinstance(args, list) else None,
        "url": url,
        "type": cfg.get("type") if isinstance(cfg, dict) else None,
        "enabled": enabled,
        "has_headers": bool(isinstance(cfg, dict) and cfg.get("headers")),
        "env_keys": list((cfg.get("env") or {}).keys()) if isinstance(cfg, dict) and isinstance(cfg.get("env"), dict) else [],
    }


# Marketplace checkouts are catalogs of available plugins, not installed servers.
_PLUGIN_SKIP_DIRS = {
    "marketplaces",
    "node_modules",
    ".git",
    "tests",
    "examples",
    "src",
    "references",
    "__pycache__",
    "dist",
    "data",
    ".cursor-plugin",
    ".github",
}


def _is_marketplace_repo(path: Path) -> bool:
    """A cloned marketplace (has .git and external_plugins), not an installed plugin."""
    return path.is_dir() and (path / ".git").exists() and (path / "external_plugins").is_dir()


def iter_plugin_mcp_files(root: Path) -> Iterable[Path]:
    """`.mcp.json` and `.claude-plugin/plugin.json` under an installed plugin root."""
    if not root.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        if _is_marketplace_repo(base):
            dirnames[:] = []
            continue
        dirnames[:] = [name for name in dirnames if name not in _PLUGIN_SKIP_DIRS]
        if ".mcp.json" in filenames:
            yield base / ".mcp.json"
        if base.name == ".claude-plugin" and "plugin.json" in filenames:
            yield base / "plugin.json"


def scan_mcp(homes: list[Path], catalog: dict[str, Any], project: Path | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    files: list[tuple[Path, str, str]] = []
    for home in homes:
        for agent in catalog.get("agents", []):
            for template in agent.get("mcp_user") or []:
                files.append((expand_template(template, home), agent["id"], "user"))
            for key in ("plugins_user", "plugin_cache"):
                for template in agent.get(key) or []:
                    root = expand_template(template, home)
                    for mcp_file in iter_plugin_mcp_files(root):
                        files.append((mcp_file, agent["id"], "plugin"))
        for template in catalog.get("shared", {}).get("mcp_user") or []:
            files.append((expand_template(template, home), "shared", "user"))
    if project is not None:
        for agent in catalog.get("agents", []):
            for template in agent.get("mcp_project") or []:
                files.append((project / template, agent["id"], "project"))
        for template in catalog.get("shared", {}).get("mcp_project") or []:
            files.append((project / template, "shared", "project"))
    for path, host, scope in files:
        if not path.is_file():
            continue
        key = (str(path.resolve()), host, scope)
        if key in seen:
            continue
        seen.add(key)
        rows.extend(extract_mcp_entries(path, host, scope))
    return rows


def scan_lockfiles(homes: list[Path], catalog: dict[str, Any], project: Path | None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for home in homes:
        for entry in catalog.get("lockfiles", []):
            if not entry["path"].startswith("~"):
                continue
            path = expand_template(entry["path"], home)
            if path.is_file():
                rows.append({"kind": "lockfile", **entry, "resolved": str(path)})
    if project is not None:
        for entry in catalog.get("lockfiles", []):
            if entry.get("scope") != "project":
                continue
            path = project / entry["path"]
            if path.is_file():
                rows.append({"kind": "lockfile", **entry, "resolved": str(path)})
    return rows


def _config_root_from_template(template: str, home: Path) -> Path:
    expanded = expand_template(template, home)
    if expanded.name.lower() in {"skills", "commands"} or expanded.suffix:
        return expanded.parent
    return expanded


def agent_config_root(agent: dict[str, Any], home: Path, catalog: dict[str, Any]) -> Path | None:
    """Private config directory for this agent on `home`, if it exists.

    Only the agent's own first user-skill root counts. A later compat path
    such as `~/.claude/skills` on Copilot must not mark Copilot installed
    just because Claude is. Shared dirs are not a private config root.
    """
    shared = _shared_templates(catalog, "skills_user")
    private = [template for template in (agent.get("skills_user") or []) if template not in shared]
    if private:
        root = _config_root_from_template(private[0], home)
        return root if root.exists() else None
    for key in ("plugins_user", "mcp_user", "skills_bundled"):
        templates = agent.get(key) or []
        if not templates:
            continue
        root = _config_root_from_template(templates[0], home)
        if root.exists():
            return root
    return None


def _skill_identity(skill_md: Path) -> tuple[str, str] | None:
    if hidden_under_skill_root(skill_md):
        return None
    try:
        text = skill_md.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    frontmatter = parse_frontmatter(text)
    name = frontmatter.get("name") or skill_md.parent.name
    return name, str(skill_md.parent)


def scan_loads(homes: list[Path], catalog: dict[str, Any]) -> list[dict[str, Any]]:
    """Skills each installed agent would load, and names that come from 2+ paths.

    Paths come from that agent's skills_user, skills_compat, skills_synced,
    and skills_bundled. User-scope shared dirs are included when the agent's
    catalog entry lists them (they live in skills_user). The same name in two
    homes is not a duplicate; each home is its own load.
    """
    skip = set(catalog.get("catch_all", {}).get("skip_dir_names", []))
    rows: list[dict[str, Any]] = []
    seen_roots: set[str] = set()
    for agent in catalog.get("agents", []):
        for home in homes:
            config_root = agent_config_root(agent, home, catalog)
            if config_root is None:
                continue
            root_key = norm_path(config_root)
            if root_key in seen_roots:
                continue
            seen_roots.add(root_key)
            by_name: dict[str, list[str]] = {}
            seen_paths: set[str] = set()
            for kind in USER_SCOPE_KEYS:
                # Synced skills are nested under an id directory. Other roots
                # are one skill folder deep; recursing would pull Claude synced
                # copies into every compat reader.
                nested = kind == "skills_synced"
                for template in agent.get(kind) or []:
                    skill_root = expand_template(template, home)
                    if not skill_root.exists():
                        continue
                    for skill_md in iter_skill_md(skill_root, skip, nested=nested):
                        identity = _skill_identity(skill_md)
                        if identity is None:
                            continue
                        name, folder = identity
                        folder_key = norm_path(Path(folder))
                        if folder_key in seen_paths:
                            continue
                        seen_paths.add(folder_key)
                        by_name.setdefault(name, []).append(folder)
            skills = [{"name": name, "paths": paths} for name, paths in sorted(by_name.items())]
            duplicates = [item for item in skills if len(item["paths"]) >= 2]
            rows.append(
                {
                    "host": agent["id"],
                    "home": str(home),
                    "config_root": str(config_root),
                    "skills": skills,
                    "duplicates": duplicates,
                }
            )
    return rows


def print_summary(report: dict[str, Any]) -> None:
    skills = report["skills"]
    installers: dict[str, int] = {}
    hosts: dict[str, int] = {}
    for row in skills:
        installers[row["installer"]] = installers.get(row["installer"], 0) + 1
        hosts[row["host"]] = hosts.get(row["host"], 0) + 1
    print(f"Homes: {len(report['homes'])}")
    for home in report["homes"]:
        print(f"  {home}")
    print(f"Skills: {len(skills)}")
    print("Installers: " + ", ".join(f"{key}={installers[key]}" for key in sorted(installers)))
    print("Hosts: " + ", ".join(f"{key}={hosts[key]}" for key in sorted(hosts)))
    print(f"Plugins: {len(report['plugins'])}")
    print(f"MCP: {len(report['mcp'])}")
    print(f"Lockfiles: {len(report['lockfiles'])}")
    print("Real duplicates (one host, one home, 2+ paths):")
    any_dup = False
    for load in report["loads"]:
        duplicates = load.get("duplicates") or []
        if not duplicates:
            continue
        any_dup = True
        names = ", ".join(f"{item['name']} ({len(item['paths'])})" for item in duplicates)
        print(f"  {load['host']} @ {load['home']}: {names}")
    if not any_dup:
        print("  none")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Write JSON to stdout")
    parser.add_argument("--project", type=Path, help="Also scan this project root")
    args = parser.parse_args()
    catalog = load_catalog()
    homes = discover_homes()
    project = args.project.resolve() if args.project else None
    npx_lock_names = collect_lock_names(homes, catalog, project)
    host_roots, readers_by_key = build_host_roots(homes, catalog, project)
    report = {
        "catalog_version": catalog.get("version"),
        "homes": [str(h) for h in homes],
        "project": str(project) if project else None,
        "skills": scan_skills(homes, catalog, npx_lock_names, project, host_roots, readers_by_key),
        "plugins": scan_plugins(homes, catalog),
        "mcp": scan_mcp(homes, catalog, project),
        "lockfiles": scan_lockfiles(homes, catalog, project),
        "loads": scan_loads(homes, catalog),
    }
    if args.json:
        json.dump(report, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print_summary(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
