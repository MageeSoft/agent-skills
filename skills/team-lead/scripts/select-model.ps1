param(
    [Parameter(Mandatory)][string]$Candidates,
    [Parameter(Mandatory)][ValidateSet('coding','agentic','intelligence','index','frontier','terminal','repoQA')][string]$Metric,
    [Parameter(Mandatory)][double]$Minimum,
    [double]$MaxOutput = [double]::PositiveInfinity,
    [int]$InputTokens = 10000,
    [int]$OutputTokens = 2000,
    [string]$Snapshot = "$HOME/.agents/team-lead/benchmarks/latest.json"
)
$ErrorActionPreference = 'Stop'
if ($InputTokens -lt 0 -or $OutputTokens -lt 0 -or $Minimum -lt 0 -or $MaxOutput -lt 0) { throw 'Negative parameter' }
$publicMetric = $Metric -in 'index','frontier','terminal','repoQA'
if ($publicMetric -and !$PSBoundParameters.ContainsKey('Snapshot')) {
    $Snapshot = "$HOME/.agents/team-lead/benchmarks/coding.json"
}
$data = Get-Content -Raw -Encoding UTF8 -LiteralPath $Snapshot | ConvertFrom-Json
$age = [datetimeoffset]::UtcNow - [datetimeoffset]$data.capturedAt
if ($age.TotalDays -gt 35 -or $age.TotalDays -lt 0) { throw 'Refresh benchmarks before ranking' }
if ($publicMetric) {
    if (!$data.metrics.$Metric -or !$data.source) { throw 'Missing benchmark metadata' }
    if ($PSBoundParameters.ContainsKey('MaxOutput')) { throw 'Verify output price separately before ranking' }
    $ranked = foreach ($c in (Get-Content -Raw -Encoding UTF8 -LiteralPath $Candidates | ConvertFrom-Json)) {
        if (!$c.agent -or !$c.model -or !$c.effort -or !$c.provider) { throw 'Missing live candidate details' }
        $rows = @($data.rows | Where-Object {
            $_.agent -ceq $c.agent -and $_.model -ceq $c.model -and $_.effort -ceq $c.effort
        })
        if ($rows.Count -ne 1) { continue }
        $row = $rows[0]
        $score = $row.$Metric
        if ($null -eq $score -or $null -eq $row.usdPerTask) { continue }
        foreach ($number in $score,$row.usdPerTask) {
            if ($number -isnot [ValueType] -or $number -is [bool] -or $number -lt 0) { throw 'Invalid benchmark number' }
        }
        if ($score -lt $Minimum) { continue }
        [pscustomobject]@{provider=$c.provider; model=$c.model; effort=$c.effort;
            benchmark=$data.metrics.$Metric; score=$score; benchmarkUSD=$row.usdPerTask}
    }
    $ranked | Sort-Object benchmarkUSD,@{Expression='score';Descending=$true},provider,model,effort
    return
}
$field = "artificial_analysis_$($Metric.ToLowerInvariant())_index"
$results = foreach ($c in (Get-Content -Raw -Encoding UTF8 -LiteralPath $Candidates | ConvertFrom-Json)) {
    if (!$c.provider -or !$c.model -or !$c.benchmarkId) { throw 'Missing candidate identifier' }
    $matched = @($data.models | Where-Object { $_.id -ceq $c.benchmarkId })
    if ($matched.Count -ne 1) { continue }
    $m = $matched[0]
    $score = $m.evaluations.$field
    $inPrice = $m.pricing.price_1m_input_tokens
    $outPrice = $m.pricing.price_1m_output_tokens
    if ($null -eq $score -or $score -lt $Minimum -or $null -eq $inPrice -or
        $null -eq $outPrice -or $outPrice -gt $MaxOutput) { continue }
    [pscustomobject]@{provider=$c.provider; model=$c.model; effort=$c.effort; tested=$m.name;
        score=$score; estimatedUSD=($InputTokens*$inPrice + $OutputTokens*$outPrice)/1000000}
}
$results | Sort-Object estimatedUSD,@{Expression='score';Descending=$true},provider,model
