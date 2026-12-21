$ErrorActionPreference = 'Stop'
$root = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$null = New-Item -ItemType Directory $root
$refresh = "$PSScriptRoot/../skills/refresh-model-benchmarks/scripts/refresh.ps1"
$select = "$PSScriptRoot/../skills/team-lead/scripts/select-model.ps1"
function Expect-Failure($action, $message) {
    try { & $action } catch { if ($_.Exception.Message -like "*$message*") { return }; throw }
    throw "Expected $message"
}
try {
    $pages = @(foreach ($i in 1,2) {
        @{intelligence_index_version=5; pagination=@{page=$i;total_pages=2}; data=@(
            @{id="id$i";name="test$i";slug="test$i";evaluations=@{artificial_analysis_intelligence_index=80;artificial_analysis_coding_index=60+$i};
              pricing=@{price_1m_input_tokens=1;price_1m_output_tokens=$i}}
        )}
    })
    $pages | ConvertTo-Json -Depth 8 | Set-Content "$root/export.json"
    $argsRefresh = @{Root=$root;Import="$root/export.json";CapturedAt=[datetimeoffset]::UtcNow.AddDays(-36)}
    & $refresh @argsRefresh
    '[{"provider":"p","model":"b","benchmarkId":"id2"},{"provider":"p","model":"a","benchmarkId":"id1"}]' | Set-Content "$root/live.json"
    $rank = @{Candidates="$root/live.json";Snapshot="$root/latest.json";Metric='coding';Minimum=60}
    Expect-Failure { & $select @rank } 'Refresh benchmarks'
    $argsRefresh.CapturedAt = [datetimeoffset]::UtcNow
    & $refresh @argsRefresh
    if ((& $select @rank)[0].model -ne 'a') { throw 'cost order' }
    if (@(& $select @rank -MaxOutput 1).Count -ne 1) { throw 'cap' }
    $rank.Minimum = 62
    if ((& $select @rank).model -ne 'b') { throw 'threshold' }
    $rank.Metric = 'agentic'
    if (@(& $select @rank).Count) { throw 'missing metric' }
    $before = (Get-FileHash $rank.Snapshot).Hash
    $pages[0] | ConvertTo-Json -Depth 8 | Set-Content $argsRefresh.Import
    Expect-Failure { & $refresh @argsRefresh } 'Incomplete'
    if ((Get-FileHash $rank.Snapshot).Hash -ne $before) { throw 'lost good snapshot' }
    $pages[0].pagination.has_more = $true
    $pages[1].pagination.has_more = $false
    $fixturePages = $pages | ConvertTo-Json -Depth 8 | ConvertFrom-Json
    function Invoke-RestMethod($Uri,$Headers,$TimeoutSec,$MaximumRedirection) {
        if ($Uri -notmatch '/free\?page=([12])$') { throw 'Unexpected request' }
        return $fixturePages[([int]$Matches[1])-1]
    }
    $previousKey = $env:AA_API_KEY
    try {
        $env:AA_API_KEY = 'test-only'
        & $refresh -Root $root
    } finally { $env:AA_API_KEY = $previousKey }
    if ((Get-Content -Raw $rank.Snapshot | ConvertFrom-Json).models.Count -ne 2) { throw 'pagination' }
    $fixture = @{source='fixture';capturedAt=[datetimeoffset]::UtcNow.ToString('o');metrics=@{terminal='terminal test'}
        rows=@(@{agent='A';model='m';effort='high';terminal=60;usdPerTask=2},
               @{agent='A';model='m';effort='low';terminal=51;usdPerTask=1})}
    $fixture | ConvertTo-Json -Depth 6 | Set-Content "$root/coding.json"
    '[{"provider":"p","agent":"A","model":"m","effort":"low"},{"provider":"p","agent":"A","model":"m","effort":"high"},{"provider":"p","agent":"B","model":"m","effort":"high"}]' | Set-Content "$root/live.json"
    $rank.Snapshot = "$root/coding.json"
    $rank.Metric = 'terminal'
    $rank.Minimum = 50
    $choices = @(& $select @rank)
    if ($choices.Count -ne 2 -or $choices[0].effort -ne 'low') { throw 'agent match or price order' }
    $rank.Minimum = 55
    if ((& $select @rank).effort -ne 'high') { throw 'effort selection' }
    Expect-Failure { & $select @rank -MaxOutput 5 } 'Verify output price'
    'PASS'
} finally {
    Remove-Item -LiteralPath $root -Recurse -Force
}
