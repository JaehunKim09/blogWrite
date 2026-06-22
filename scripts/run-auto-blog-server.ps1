$ErrorActionPreference = "Stop"

$workspace = Split-Path -Parent $PSScriptRoot
$logDirectory = Join-Path $workspace ".server-logs"
$healthUrl = "http://127.0.0.1:3000/api/scheduler/start"
$serverCommand = Join-Path $PSScriptRoot "run-next-dev.cmd"

New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
Set-Location -LiteralPath $workspace

function Test-AutoBlogServer {
  try {
    $response = Invoke-WebRequest -UseBasicParsing -Uri $healthUrl -Method Get -TimeoutSec 5
    return $response.StatusCode -eq 200
  } catch {
    return $false
  }
}

while ($true) {
  if (Test-AutoBlogServer) {
    Start-Sleep -Seconds 30
    continue
  }

  $startInfo = [System.Diagnostics.ProcessStartInfo]::new()
  $startInfo.FileName = $env:ComSpec
  $startInfo.Arguments = "/d /c `"$serverCommand`""
  $startInfo.WorkingDirectory = $workspace
  $startInfo.UseShellExecute = $false
  $startInfo.CreateNoWindow = $true
  $server = [System.Diagnostics.Process]::Start($startInfo)

  $ready = $false
  for ($attempt = 0; $attempt -lt 60; $attempt++) {
    if ($server.HasExited) {
      break
    }

    if (Test-AutoBlogServer) {
      $ready = $true
      break
    }

    Start-Sleep -Seconds 2
    $server.Refresh()
  }

  if ($ready) {
    Wait-Process -Id $server.Id -ErrorAction SilentlyContinue
  } elseif (-not $server.HasExited) {
    Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
  }

  Start-Sleep -Seconds 10
}
