# Runs one scenario against the local coldchain-command agent through the TrueForge API.
# - Retries after free-tier rate limits (429) by waiting and sending "continue".
# - Answers every approval prompt with -Approval allow|deny (default: allow), or with
#   -Approval pause stops at the first prompt so you can click Allow/Deny in the TrueForge UI.
# - Prints the main-thread steps and the final message.
#
# Usage (from the repo root):
#   .\scripts\run-scenario.ps1 -Shipment DAI-017
#   .\scripts\run-scenario.ps1 -Shipment DAI-042 -Approval deny
param(
  [Parameter(Mandatory)] [string]$Shipment,
  [ValidateSet('allow', 'deny', 'pause')] [string]$Approval = 'allow',
  [string]$Base = 'http://localhost:8790/api/v1',
  [int]$MaxRetries = 4
)
$ErrorActionPreference = 'Stop'

function Wait-Turn($sid, $tid) {
  while ($true) {
    Start-Sleep -Seconds 3
    $d = (Invoke-RestMethod "$Base/sessions/$sid/turns/$tid").data
    if ($d.state.status -ne 'running') { return $d }
  }
}

function Start-Turn($sid, $text, $prev) {
  $body = @{ stream = $false; input = @(@{ type = 'user.message'; content = $text }) }
  if ($prev) { $body.previous_turn_id = $prev }
  (Invoke-RestMethod -Method Post "$Base/sessions/$sid/turns" -ContentType 'application/json' -Body ($body | ConvertTo-Json -Depth 5)).data.id
}

function Show-Events($sid, $tid) {
  $ev = (Invoke-RestMethod "$Base/sessions/$sid/turns/$tid/events").data | Where-Object { $_.thread_id -eq 'main' }
  foreach ($e in $ev) {
    if ($e.tool_calls) {
      foreach ($c in $e.tool_calls) {
        if (-not $c.function) { continue }
        $n = $c.function.name; $a = "$($c.function.arguments)"
        if ($n -in 'get_tool_info', 'list_tools', 'get_tool_output_schema') { continue }
        "  CALL $n " + $a.Substring(0, [Math]::Min(140, $a.Length)).Replace("`n", ' ')
      }
    } elseif ($e.type -eq 'tool.approval_required') { "  [approval requested]" }
    elseif ($e.type -eq 'user.tool_approval') { "  [approval answered]" }
  }
  $last = $ev | Where-Object { $_.type -eq 'model.message' -and $_.content } | Select-Object -Last 1
  if ($last) { "--- final message ---"; "$($last.content)" }
}

$sid = (Invoke-RestMethod -Method Post "$Base/sessions" -ContentType 'application/json' -Body '{"agent":{"name":"coldchain-command"}}').data.id
"SESSION $sid  (open: http://localhost:8790/sessions/$sid)"
$tid = Start-Turn $sid "Temperature alert for $Shipment" $null
$retries = 0
while ($true) {
  $d = Wait-Turn $sid $tid
  $status = $d.state.status
  if ($status -eq 'paused' -and $Approval -eq 'pause') {
    "PAUSED at an approval prompt. Open http://localhost:8790/sessions/$sid to answer it. (turn $tid)"
    Show-Events $sid $tid
    break
  }
  if ($status -eq 'paused') {
    $pending = (Invoke-RestMethod "$Base/sessions/$sid/turns/$tid/events").data |
      Where-Object { $_.type -eq 'tool.approval_required' } | Select-Object -Last 1
    $events = foreach ($c in $pending.tool_calls) {
      @{ type = 'user.tool_approval'; thread_id = $pending.thread_id; tool_call_id = $c.id; approval = @{ status = $Approval } }
    }
    "  -> answering approval: $Approval"
    Invoke-RestMethod -Method Post "$Base/sessions/$sid/turns/$tid/events" -ContentType 'application/json' -Body (@{ events = @($events) } | ConvertTo-Json -Depth 6) | Out-Null
    continue
  }
  if ($status -eq 'error' -and $d.state.message -match '\(429\)|\(503\)|high demand|quota|Timeout|ECONNRESET' -and $retries -lt $MaxRetries) {
    $retries++
    "  -> model busy/rate-limited, waiting 60 s then 'continue' (retry $retries)"
    Show-Events $sid $tid | Where-Object { $_ -like '  CALL*' }
    Start-Sleep -Seconds 60
    $tid = Start-Turn $sid 'continue' $tid
    continue
  }
  "STATUS $status $($d.state.message)"
  Show-Events $sid $tid
  break
}
