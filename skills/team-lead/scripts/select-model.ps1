param(
    [Parameter(Mandatory)][string]$Candidates,
    [Parameter(Mandatory)][ValidateSet('coding','agentic','intelligence')][string]$Metric,
    [Parameter(Mandatory)][double]$Minimum,
    [double]$MaxOutput = [double]::PositiveInfinity,
    [int]$InputTokens = 10000,
    [int]$OutputTokens = 2000,
    [string]$Snapshot = "$HOME/.agents/team-lead/benchmarks/latest.json"
)
$ErrorActionPreference = 'Stop'
if ($InputTokens -lt 0 -or $OutputTokens -lt 0 -or $Minimum -lt 0 -or $MaxOutput -lt 0) { throw 'Negative parameter' }
$data = Get-Content -Raw -Encoding UTF8 -LiteralPath $Snapshot | ConvertFrom-Json
$age = [datetimeoffset]::UtcNow - [datetimeoffset]$data.capturedAt
if ($age.TotalDays -gt 35 -or $age.TotalDays -lt 0) { throw 'Refresh benchmarks before ranking' }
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
