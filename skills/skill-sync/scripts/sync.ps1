<#
.SYNOPSIS
skill-sync for Windows (sync.sh is the macOS/Linux twin; keep them in step).

.DESCRIPTION
Install the skills listed in skillset.json for every agent host on this machine.
Dry run by default: prints the plan. Pass -Apply to run it.

- Manifest: skillset.json, fetched from -Repo (default MageeSoft/agent-skills) at -Ref.
- Host paths: agent-cleanup's catalog.json from the same repo and ref.
- Installer: `gh skill install ... --scope user --force` (one call per host; gh only
  honours the last --agent flag).
- Duplicate-safe: a host that already reads another selected host's folder (catalog
  skills_compat, e.g. Grok reads ~/.claude/skills) is not installed separately, and
  copies of the manifest's skills in a known host folder that is not an install target
  are moved to ~/.agents/.skill-sync-trash/.

Needs only a signed-in GitHub CLI. Runs on PowerShell 7 (pwsh) and Windows PowerShell 5.1.
#>
[CmdletBinding()]
param(
    [switch]$Apply,
    [string]$Repo = 'MageeSoft/agent-skills',
    [string]$Ref = ''
)

$ErrorActionPreference = 'Continue'   # native stderr must not throw on Windows PowerShell 5.1
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false

$CatalogPath = 'skills/agent-cleanup/references/catalog.json'
$DefaultHosts = @('claude-code', 'grok', 'codex', 'cursor', 'gemini-cli', 'antigravity',
    'opencode', 'kiro-cli', 'pi', 'github-copilot')
# gh skill installs codex into ~/.agents/skills, not the catalog's first skills_user entry.
$GhDestOverride = @{ 'codex' = '~/.agents/skills' }
# Entries installers create on their own; a host folder holding only these is not a real install.
$SkillOnly = @('skills', 'commands', '.skill-lock.json', '.skill-sync-trash')
$Sep = [IO.Path]::DirectorySeparatorChar

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    [Console]::Error.WriteLine('gh CLI missing or not signed in. Install GitHub CLI and run `gh auth login`.'); exit 2
}
gh auth status *> $null
if ($LASTEXITCODE -ne 0) {
    [Console]::Error.WriteLine('gh CLI missing or not signed in. Install GitHub CLI and run `gh auth login`.'); exit 2
}

function Get-RepoJson([string]$Path) {
    $url = "repos/$Repo/contents/$Path"
    if ($Ref) { $url = "$url`?ref=$Ref" }
    $raw = gh api $url -H 'Accept: application/vnd.github.raw' 2> $null
    if ($LASTEXITCODE -ne 0) { [Console]::Error.WriteLine("Could not fetch $Path from $Repo."); exit 1 }
    ($raw -join "`n") | ConvertFrom-Json
}

function Get-List($Value) { if ($null -eq $Value) { @() } else { @($Value) } }

function Expand-HostPath([string]$Template) {
    $p = $Template
    if ($p -eq '~') { $p = $HOME } elseif ($p.StartsWith('~/')) { $p = Join-Path $HOME $p.Substring(2) }
    $p.Replace('/', $Sep)
}

# Like Python's Path.resolve(): absolute, with symlinks and junctions followed.
function Resolve-RealPath([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    $root = [IO.Path]::GetPathRoot($full)
    $cur = $root
    foreach ($part in $full.Substring($root.Length).Split([char[]]@('\', '/'), [StringSplitOptions]::RemoveEmptyEntries)) {
        $cur = Join-Path $cur $part
        $item = Get-Item -LiteralPath $cur -Force -ErrorAction SilentlyContinue
        if ($item -and $item.LinkType -and $item.Target) {
            $t = @($item.Target)[0]
            if (-not [IO.Path]::IsPathRooted($t)) { $t = Join-Path (Split-Path $cur -Parent) $t }
            $cur = Resolve-RealPath $t
        }
    }
    $cur
}

function Get-GhDest($Agent) {
    $t = $GhDestOverride[$Agent.id]
    if (-not $t) { $t = @(Get-List $Agent.skills_user)[0] }
    Resolve-RealPath (Expand-HostPath $t)
}

function Get-Reads($Agent) {
    $paths = @(Get-List $Agent.skills_user) + @(Get-List $Agent.skills_compat)
    if ($GhDestOverride.ContainsKey($Agent.id)) { $paths += $GhDestOverride[$Agent.id] }
    @($paths | ForEach-Object { Resolve-RealPath (Expand-HostPath $_) } | Sort-Object -Unique)
}

# True if the folder holds anything besides skill folders, looking $Depth levels down.
function Test-RealContent([string]$Dir, [int]$Depth) {
    foreach ($e in @(Get-ChildItem -LiteralPath $Dir -Force -ErrorAction SilentlyContinue)) {
        if ($SkillOnly -contains $e.Name) { continue }
        if (-not $e.PSIsContainer -or $Depth -le 0) { return $true }
        if (Test-RealContent $e.FullName ($Depth - 1)) { return $true }
    }
    $false
}

function Test-HostPresent($Agent) {
    $users = @(Get-List $Agent.skills_user)
    if ($users.Count -eq 0) { return $false }
    $root = Split-Path (Expand-HostPath $users[0]) -Parent
    if (-not (Test-Path -LiteralPath $root -PathType Container) -or $root -eq $HOME) { return $false }
    Test-RealContent $root 2
}

function Get-GithubRepo([string]$SkillMd) {
    foreach ($line in @(Get-Content -LiteralPath $SkillMd -TotalCount 40 -Encoding UTF8 -ErrorAction SilentlyContinue)) {
        if ($line -match '^\s*github-repo:(.*)$') {
            $v = $Matches[1].Trim().Trim('"').TrimEnd('/')
            if ($v.EndsWith('.git')) { $v = $v.Substring(0, $v.Length - 4) }
            return $v.ToLowerInvariant()
        }
    }
    $null
}

# --- Load manifest and catalog ------------------------------------------------------------
$manifest = Get-RepoJson 'skillset.json'
$catalog = Get-RepoJson $CatalogPath
$agents = @{}
foreach ($a in $catalog.agents) { if ($a.gh_agent) { $agents[$a.id] = $a } }

# --- Plan ---------------------------------------------------------------------------------
$wanted = if ($null -eq $manifest.hosts) { 'auto' } else { $manifest.hosts }
$auto = ($wanted -is [string]) -and $wanted -eq 'auto'
$candidates = if ($auto) { $DefaultHosts } else { @($wanted) }
$excluded = @(Get-List $manifest.exclude_hosts)
$present = @($candidates | Where-Object {
        $agents.ContainsKey($_) -and $excluded -notcontains $_ -and (-not $auto -or (Test-HostPresent $agents[$_]))
    })

# Destination -> host, first host per destination wins.
$install = [ordered]@{}
foreach ($h in $present) {
    $d = Get-GhDest $agents[$h]
    if (-not $install.Contains($d)) { $install[$d] = $h }
}

# Skip a host whose read set already covers another chosen destination.
$covered = [ordered]@{}
foreach ($h in $present) {
    $own = Get-GhDest $agents[$h]
    $others = @($install.Keys | Where-Object { $install[$_] -ne $h -and $_ -ne $own })
    $hit = @(Get-Reads $agents[$h] | Where-Object { $others -contains $_ } | Sort-Object)
    if ($hit.Count -gt 0 -and $install[$own] -eq $h) {
        $covered[$h] = $hit[0]
        $install.Remove($own)
    }
}
$targets = @($install.Keys)

# Prune copies of the manifest's sources in known host folders that are not install targets.
$repos = @($manifest.sources | ForEach-Object { $_.repo.ToLowerInvariant() })
$known = @($DefaultHosts | Where-Object { $agents.ContainsKey($_) } | ForEach-Object { Get-GhDest $agents[$_] } | Sort-Object -Unique)
$prune = @()
foreach ($folder in $known) {
    if ($targets -contains $folder -or -not (Test-Path -LiteralPath $folder -PathType Container)) { continue }
    foreach ($d in @(Get-ChildItem -LiteralPath $folder -Directory -Force -ErrorAction SilentlyContinue)) {
        $md = Join-Path $d.FullName 'SKILL.md'
        if (-not (Test-Path -LiteralPath $md -PathType Leaf)) { continue }
        $repo = Get-GithubRepo $md
        if ($repo -and $repos -contains ($repo -split 'github.com/')[-1]) { $prune += $d.FullName }
    }
}

# --- Report -------------------------------------------------------------------------------
$hostsText = if ($present.Count) { $present -join ', ' } else { 'none' }
Write-Output "Hosts found: $hostsText"
foreach ($d in $install.Keys) { Write-Output ('  install -> {0,-14} {1}' -f $install[$d], $d) }
foreach ($h in $covered.Keys) { Write-Output ('  skip       {0,-14} already reads {1}' -f $h, $covered[$h]) }
foreach ($h in $present) {
    $seen = @(Get-Reads $agents[$h] | Where-Object { $targets -contains $_ })
    if ($seen.Count -gt 1) {
        Write-Output ('  warning    {0,-14} will see each skill {1} times: {2}' -f $h, $seen.Count, ($seen -join ', '))
    }
}
foreach ($d in $prune) { Write-Output "  prune      $d" }
$sourceText = @($manifest.sources | ForEach-Object {
        $s = if ($_.skills -is [string]) { $_.skills } else { @($_.skills) -join ' ' }
        "$($_.repo):$s"
    }) -join ', '
Write-Output "Sources: $sourceText"

if (-not $Apply) {
    Write-Output "`nDry run. Re-run with -Apply to install."
    exit 0
}

# --- Apply --------------------------------------------------------------------------------
$failures = 0
foreach ($dest in @($install.Keys)) {
    $h = $install[$dest]
    foreach ($src in $manifest.sources) {
        $calls = if ($src.skills -is [string] -and $src.skills -eq '*') { @('--all') } else { @($src.skills) }
        foreach ($skill in $calls) {
            $ghArgs = @('skill', 'install', $src.repo, $skill, '--agent', $h, '--scope', 'user', '--force')
            $out = (& gh @ghArgs 2>&1 | ForEach-Object { "$_" }) -join "`n"
            if ($LASTEXITCODE -eq 0) {
                Write-Output "ok   gh $($ghArgs -join ' ')"
            } else {
                $failures++
                Write-Output "FAIL gh $($ghArgs -join ' ')"
                Write-Output ('     ' + $out.Trim().Replace("`n", "`n     "))
            }
        }
    }
}

if ($prune.Count) {
    $trash = Join-Path $HOME (Join-Path '.agents' (Join-Path '.skill-sync-trash' (Get-Date -Format 'yyyyMMdd-HHmmss')))
    foreach ($d in $prune) {
        $parent = Split-Path $d -Parent
        $group = (Split-Path (Split-Path $parent -Parent) -Leaf) + (Split-Path $parent -Leaf)
        $target = Join-Path (Join-Path $trash $group) (Split-Path $d -Leaf)
        New-Item -ItemType Directory -Force -Path (Split-Path $target -Parent) | Out-Null
        Move-Item -LiteralPath $d -Destination $target
        Write-Output "moved duplicate $d -> $target"
    }
}

if ($failures) { exit 1 }
exit 0
