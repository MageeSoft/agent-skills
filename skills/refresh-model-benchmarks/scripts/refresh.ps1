param(
    [string]$Root = "$HOME/.agents/team-lead/benchmarks",
    [string]$Roster,
    [switch]$InventoryOnly,
    [string]$Import,
    [datetimeoffset]$CapturedAt
)
$ErrorActionPreference = 'Stop'
$Root = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Root)
$now = [datetimeoffset]::UtcNow
$stamp = $now.ToString('yyyyMMddTHHmmssfffffffZ')
$null = New-Item -ItemType Directory -Force "$Root/snapshots"

function Save-Snapshot($kind, $value) {
    $json = ConvertTo-Json -InputObject $value -Depth 30
    $archive = "$Root/snapshots/$kind-$stamp.json"
    $latest = "$Root/$kind.json"
    $tmp = "$archive.tmp"
    [IO.File]::WriteAllText($archive, $json, [Text.UTF8Encoding]::new($false))
    Copy-Item -LiteralPath $archive -Destination $tmp
    if (Test-Path -LiteralPath $latest) {
        [IO.File]::Replace($tmp, $latest, "$tmp.bak")
        Remove-Item -LiteralPath "$tmp.bak"
    } else {
        [IO.File]::Move($tmp, $latest)
    }
    Write-Output $archive
}

if ($Roster) {
    $providers = @(foreach ($p in (Get-Content -Raw -LiteralPath $Roster | ConvertFrom-Json).providers) {
        if ($p.canRunChildTask -ne $true -or !$p.providerInstanceId) { continue }
        $models = @(foreach ($m in $p.models) {
            if (!$m.id) { throw 'Missing model id' }
            $options = @($m.options | Where-Object { $_.id -match 'effort|reasoning' } |
                Select-Object id,values,default)
            @{id=$m.id; options=$options}
        })
        @{providerInstanceId=$p.providerInstanceId; models=$models; omittedModels=$p.omittedModels}
    })
    if (!$providers.Count) { throw 'No runnable providers' }
    Save-Snapshot inventory @{capturedAt=$now.ToString('o'); providers=$providers}
}
if ($InventoryOnly) {
    if (!$Roster) { throw 'Supply -Roster with -InventoryOnly' }
    return
}

$url = 'https://artificialanalysis.ai/api/v2/language/models/free'
if ($Import) {
    if (!$PSBoundParameters.ContainsKey('CapturedAt') -or $CapturedAt -gt $now) { throw 'Supply original -CapturedAt in ISO 8601' }
    $export = Get-Content -Raw -Encoding UTF8 -LiteralPath $Import | ConvertFrom-Json
    $pages = @($export)
} else {
    if (!$env:AA_API_KEY) { throw 'Set AA_API_KEY or use -Import and -CapturedAt' }
    $CapturedAt = $now
    $pages = @()
    do {
        $n = $pages.Count + 1
        $page = Invoke-RestMethod -Uri "${url}?page=$n" -Headers @{'x-api-key'=$env:AA_API_KEY} -TimeoutSec 45 -MaximumRedirection 0
        $pages += $page
        if ($page.pagination.page -ne $n -or $n -gt 1000) { throw 'Unexpected page' }
    } while ($page.pagination.has_more)
}
$version = $pages[0].intelligence_index_version
if (!$version) { throw 'Missing index version' }
$seen = @{}
$scored = 0
$rows = @(for ($i=0; $i -lt $pages.Count; $i++) {
    $page = $pages[$i]
    if ($page.pagination.page -ne ($i+1) -or $page.pagination.total_pages -ne $pages.Count -or
        $page.intelligence_index_version -ne $version -or !$page.data) { throw 'Incomplete or inconsistent export' }
    foreach ($m in $page.data) {
        if (!$m.id -or !$m.name -or !$m.slug -or $seen.ContainsKey($m.id)) { throw 'Invalid or duplicate model' }
        $seen[$m.id] = $true
        $scores = $m.evaluations
        foreach ($v in @($scores.artificial_analysis_intelligence_index, $scores.artificial_analysis_coding_index,
            $scores.artificial_analysis_agentic_index, $m.pricing.price_1m_input_tokens, $m.pricing.price_1m_output_tokens)) {
            if ($null -ne $v -and ($v -isnot [ValueType] -or $v -is [bool] -or $v -lt 0)) { throw 'Invalid metric' }
        }
        if ($null -ne $scores.artificial_analysis_intelligence_index) { $scored++ }
        $m | Select-Object id,name,slug,model_creator,evaluations,pricing,performance_v3
    }
})
if (!$scored) { throw 'No intelligence scores' }
if (Test-Path "$Root/latest.json") {
    $old = Get-Content -Encoding UTF8 -Raw "$Root/latest.json" | ConvertFrom-Json
    if ([datetimeoffset]$old.capturedAt -gt $CapturedAt) { throw 'Older than current snapshot' }
    Compare-Object @($old.models.id) @($rows.id) | Format-Table
    foreach ($row in $rows) {
        $prior = $old.models | Where-Object { $_.id -ceq $row.id }
        if (!$prior) { continue }
        foreach ($key in 'pricing','evaluations') {
            if ($key -eq 'evaluations' -and $old.version -ne $version) { continue }
            foreach ($field in $row.$key.psobject.Properties.Name) {
                $from = $prior.$key.$field
                $to = $row.$key.$field
                if ("$from" -ne "$to") { Write-Output "$($row.id) $field $from -> $to" }
            }
        }
    }
    if ($old.version -ne $version) { Write-Warning 'Index version changed. Avoid comparing scores across versions.' }
}
Save-Snapshot latest @{source=$url; attribution='Artificial Analysis https://artificialanalysis.ai/';
    capturedAt=$CapturedAt.ToUniversalTime().ToString('o'); version=$version; models=$rows}
