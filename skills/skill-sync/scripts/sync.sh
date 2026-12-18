#!/bin/sh
# skill-sync for macOS and Linux (sync.ps1 is the Windows twin; keep them in step).
#
# Install the skills listed in skillset.json for every agent host on this machine.
# Dry run by default: prints the plan. Pass --apply to run it.
#
# - Manifest: skillset.json, fetched from --repo (default MageeSoft/agent-skills) at --ref.
# - Host paths: agent-cleanup's catalog.json from the same repo and ref.
# - Installer: `gh skill install ... --scope user --force` (one call per host; gh only
#   honours the last --agent flag).
# - Duplicate-safe: a host that already reads another selected host's folder (catalog
#   skills_compat, e.g. Grok reads ~/.claude/skills) is not installed separately, and
#   copies of the manifest's skills in a known host folder that is not an install target
#   are moved to ~/.agents/.skill-sync-trash/.
#
# Needs only POSIX sh and a signed-in GitHub CLI; JSON is parsed with gh's built-in --jq.
set -u
export LC_ALL=C

REPO=MageeSoft/agent-skills
REF=
APPLY=0
CATALOG_PATH=skills/agent-cleanup/references/catalog.json
DEFAULT_HOSTS="claude-code grok codex cursor gemini-cli antigravity opencode kiro-cli pi github-copilot"
# Entries installers create on their own; a host folder holding only these is not a real install.
SKILL_ONLY=" skills commands .skill-lock.json .skill-sync-trash "
TAB=$(printf '\t')
NL='
'

usage() {
  echo "usage: sh sync.sh [--apply] [--repo OWNER/REPO] [--ref BRANCH|TAG|SHA]"
}

while [ $# -gt 0 ]; do
  case $1 in
    --apply) APPLY=1 ;;
    --repo) REPO=${2:?--repo needs a value}; shift ;;
    --ref) REF=${2:?--ref needs a value}; shift ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
  shift
done

if ! command -v gh >/dev/null 2>&1 || ! gh auth status >/dev/null 2>&1; then
  echo "gh CLI missing or not signed in. Install GitHub CLI and run \`gh auth login\`." >&2
  exit 2
fi

TMP=$(mktemp -d) || exit 1
trap 'rm -rf "$TMP"' EXIT

# fetch PATH JQ: read a JSON file from the repo and filter it with gh's built-in jq.
fetch() {
  url="repos/$REPO/contents/$1"
  [ -n "$REF" ] && url="$url?ref=$REF"
  gh api "$url" -H "Accept: application/vnd.github.raw" --jq "$2" </dev/null
}

expand() {
  case $1 in
    "~") printf '%s\n' "$HOME" ;;
    "~"/*) printf '%s/%s\n' "$HOME" "${1#\~/}" ;;
    *) printf '%s\n' "$1" ;;
  esac
}

# Like Python's Path.resolve(): resolve symlinks in the deepest existing ancestor.
resolve() {
  p=$1 rest=
  while [ ! -d "$p" ] && [ "$p" != / ] && [ -n "$p" ]; do
    rest="/${p##*/}$rest"
    p=${p%/*}
  done
  [ -z "$p" ] && p=/
  p=$(cd -P -- "$p" 2>/dev/null && pwd -P) || p=$1 rest=
  printf '%s%s\n' "${p%/}" "$rest"
}

# Lines on stdin that also appear in $1 (newline list), sorted and unique.
intersect() {
  printf '%s\n' "$1" > "$TMP/set"
  grep -Fx -f "$TMP/set" | grep -v '^$' | sort -u
}

agent_field() { # ID COLUMN (2 = skills_user, 3 = skills_compat; comma lists)
  printf '%s\n' "$CATALOG" | awk -F '\t' -v id="$1" -v c="$2" '$1 == id { print $c }'
}

has_agent() { printf '%s\n' "$CATALOG" | cut -f1 | grep -Fxq -- "$1"; }

gh_dest() {
  if [ "$1" = codex ]; then t="~/.agents/skills"; else t=$(agent_field "$1" 2); t=${t%%,*}; fi
  resolve "$(expand "$t")"
}

reads() {
  all="$(agent_field "$1" 2),$(agent_field "$1" 3)"
  [ "$1" = codex ] && all="$all,~/.agents/skills"
  printf '%s\n' "$all" | tr ',' '\n' | while IFS= read -r t; do
    [ -n "$t" ] && resolve "$(expand "$t")"
  done | sort -u
}

# True if dir $1 holds anything besides skill folders, looking $2 levels down.
real_content() (
  depth=$2
  for e in "$1"/* "$1"/.[!.]* "$1"/..?*; do
    [ -e "$e" ] || [ -L "$e" ] || continue
    case $SKILL_ONLY in *" ${e##*/} "*) continue ;; esac
    if [ -f "$e" ] || [ "$depth" -le 0 ]; then exit 0; fi
    if [ -d "$e" ] && real_content "$e" $((depth - 1)); then exit 0; fi
  done
  exit 1
)

host_present() {
  users=$(agent_field "$1" 2)
  [ -n "$users" ] || return 1
  root=$(dirname "$(expand "${users%%,*}")")
  [ -d "$root" ] && [ "$root" != "$HOME" ] && real_content "$root" 2
}

github_repo_of() {
  head -n 40 "$1" | tr -d '\r' | sed -n 's/^[[:space:]]*github-repo:[[:space:]]*//p' | head -n 1 |
    sed 's/[[:space:]]*$//; s/^"*//; s/"*$//; s:/*$::; s/\.git$//' | tr 'A-Z' 'a-z'
}

# --- Load manifest and catalog --------------------------------------------------------------
HOSTS_WANTED=$(fetch skillset.json 'if (.hosts // "auto") == "auto" then "auto" else (.hosts | join(" ")) end') || exit 1
EXCLUDE=$(fetch skillset.json '(.exclude_hosts // []) | join(" ")') || exit 1
SOURCES=$(fetch skillset.json '.sources[] | [.repo, (if .skills == "*" then "*" else (.skills | join(" ")) end)] | @tsv') || exit 1
CATALOG=$(fetch "$CATALOG_PATH" '.agents[] | select(.gh_agent) | [.id, ((.skills_user // []) | join(",")), ((.skills_compat // []) | join(","))] | @tsv') || exit 1

# --- Plan -----------------------------------------------------------------------------------
if [ "$HOSTS_WANTED" = auto ]; then candidates=$DEFAULT_HOSTS; else candidates=$HOSTS_WANTED; fi
PRESENT=
for h in $candidates; do
  has_agent "$h" || continue
  case " $EXCLUDE " in *" $h "*) continue ;; esac
  if [ "$HOSTS_WANTED" = auto ] && ! host_present "$h"; then continue; fi
  PRESENT="$PRESENT $h"
done
PRESENT=${PRESENT# }

# INSTALL: "dest<TAB>host" lines, first host per destination wins.
INSTALL=
for h in $PRESENT; do
  d=$(gh_dest "$h")
  printf '%s' "$INSTALL" | cut -f1 | grep -Fxq -- "$d" || INSTALL="$INSTALL$d$TAB$h$NL"
done

# Skip a host whose read set already covers another chosen destination.
COVERED=
for h in $PRESENT; do
  own=$(gh_dest "$h")
  others=$(printf '%s' "$INSTALL" | awk -F '\t' -v h="$h" -v own="$own" '$2 != h && $1 != own { print $1 }')
  hit=$(reads "$h" | intersect "$others" | head -n 1)
  owner=$(printf '%s' "$INSTALL" | awk -F '\t' -v d="$own" '$1 == d { print $2 }')
  if [ -n "$hit" ] && [ "$owner" = "$h" ]; then
    COVERED="$COVERED$h$TAB$hit$NL"
    INSTALL=$(printf '%s' "$INSTALL" | awk -F '\t' -v d="$own" '$1 != d')
    [ -n "$INSTALL" ] && INSTALL="$INSTALL$NL"
  fi
done
TARGETS=$(printf '%s' "$INSTALL" | cut -f1)

# Prune copies of the manifest's sources in known host folders that are not install targets.
REPOS=$(printf '%s\n' "$SOURCES" | cut -f1 | tr 'A-Z' 'a-z')
: > "$TMP/prune"
for h in $DEFAULT_HOSTS; do has_agent "$h" && gh_dest "$h"; done | sort -u > "$TMP/known"
printf '%s\n' "$TARGETS" > "$TMP/targets"
grep -Fxv -f "$TMP/targets" "$TMP/known" > "$TMP/folders"
while IFS= read -r folder; do
  [ -d "$folder" ] || continue
  for d in "$folder"/* "$folder"/.[!.]*; do
    [ -f "$d/SKILL.md" ] || continue
    repo=$(github_repo_of "$d/SKILL.md")
    [ -n "$repo" ] || continue
    printf '%s\n' "$REPOS" | grep -Fxq -- "${repo##*github.com/}" && printf '%s\n' "$d" >> "$TMP/prune"
  done
done < "$TMP/folders"

# --- Report ---------------------------------------------------------------------------------
present_list=$(printf '%s' "$PRESENT" | sed 's/ /, /g')
echo "Hosts found: ${present_list:-none}"
printf '%s' "$INSTALL" | while IFS="$TAB" read -r d h; do
  printf '  install -> %-14s %s\n' "$h" "$d"
done
printf '%s' "$COVERED" | while IFS="$TAB" read -r h via; do
  printf '  skip       %-14s already reads %s\n' "$h" "$via"
done
for h in $PRESENT; do
  seen=$(reads "$h" | intersect "$TARGETS")
  n=$(printf '%s\n' "$seen" | grep -c .)
  [ "$n" -gt 1 ] && printf '  warning    %-14s will see each skill %s times: %s\n' "$h" "$n" "$(printf '%s' "$seen" | tr '\n' ',' | sed 's/,/, /g')"
done
while IFS= read -r d; do printf '  prune      %s\n' "$d"; done < "$TMP/prune"
printf 'Sources: %s\n' "$(printf '%s\n' "$SOURCES" | awk -F '\t' '{ printf "%s%s:%s", (NR > 1 ? ", " : ""), $1, $2 }')"

if [ "$APPLY" -ne 1 ]; then
  printf '\nDry run. Re-run with --apply to install.\n'
  exit 0
fi

# --- Apply ----------------------------------------------------------------------------------
failures=0
while IFS="$TAB" read -r dest host; do
  [ -n "$host" ] || continue
  while IFS="$TAB" read -r repo names; do
    [ -n "$repo" ] || continue
    if [ "$names" = "*" ]; then set -- --all; else set -f; set -- $names; set +f; fi
    for skill in "$@"; do
      out=$(gh skill install "$repo" "$skill" --agent "$host" --scope user --force </dev/null 2>&1)
      if [ $? -eq 0 ]; then
        echo "ok   gh skill install $repo $skill --agent $host --scope user --force"
      else
        failures=$((failures + 1))
        echo "FAIL gh skill install $repo $skill --agent $host --scope user --force"
        printf '%s\n' "$out" | sed 's/^/     /'
      fi
    done
  done <<EOF
$SOURCES
EOF
done <<EOF
$INSTALL
EOF

if [ -s "$TMP/prune" ]; then
  trash="$HOME/.agents/.skill-sync-trash/$(date +%Y%m%d-%H%M%S)"
  while IFS= read -r d; do
    parent=$(dirname "$d")
    target="$trash/$(basename "$(dirname "$parent")")$(basename "$parent")/$(basename "$d")"
    mkdir -p "$(dirname "$target")" && mv "$d" "$target" && echo "moved duplicate $d -> $target"
  done < "$TMP/prune"
fi

[ "$failures" -eq 0 ]
