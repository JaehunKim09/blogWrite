$ErrorActionPreference = 'SilentlyContinue'
Write-Host '=== Ollama check ==='
Write-Host 'OLLAMA_CMD:'
Get-Command ollama | Select-Object Source | Format-Table -AutoSize
Write-Host 'OLLAMA_PROCESS:'
Get-Process ollama | Select-Object Id,ProcessName,Path | Format-Table -AutoSize
Write-Host 'OLLAMA_PATHS:'
foreach ($p in @("$env:LOCALAPPDATA\Programs\Ollama", "$env:USERPROFILE\.ollama")) {
  if (Test-Path $p) { Write-Host "EXISTS $p" } else { Write-Host "MISSING $p" }
}
Write-Host "OLLAMA_HOST_USER=$([Environment]::GetEnvironmentVariable('OLLAMA_HOST','User'))"
Write-Host "OLLAMA_HOST_MACHINE=$([Environment]::GetEnvironmentVariable('OLLAMA_HOST','Machine'))"

Write-Host '=== Drives ==='
Get-PSDrive -PSProvider FileSystem | Select-Object Name,@{Name='UsedGB';Expression={[math]::Round($_.Used/1GB,1)}},@{Name='FreeGB';Expression={[math]::Round($_.Free/1GB,1)}},@{Name='TotalGB';Expression={[math]::Round(($_.Used+$_.Free)/1GB,1)}} | Format-Table -AutoSize

Write-Host '=== Top root folders ==='
$roots = @('C:\Users\kknuh','D:\workspace','C:\Program Files','C:\Program Files (x86)','C:\Windows','C:\ProgramData')
$rows = foreach ($r in $roots) {
  if (Test-Path $r) {
    $size = (Get-ChildItem $r -Force -Recurse -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    [PSCustomObject]@{Path=$r; SizeGB=[math]::Round($size/1GB,1)}
  }
}
$rows | Sort-Object SizeGB -Descending | Format-Table -AutoSize

Write-Host '=== Top folders under user ==='
$rows = foreach ($d in Get-ChildItem 'C:\Users\kknuh' -Force -Directory -ErrorAction SilentlyContinue) {
  $size = (Get-ChildItem $d.FullName -Force -Recurse -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
  [PSCustomObject]@{Path=$d.FullName; SizeGB=[math]::Round($size/1GB,1)}
}
$rows | Sort-Object SizeGB -Descending | Select-Object -First 20 | Format-Table -AutoSize

Write-Host '=== Top folders under workspace ==='
$rows = foreach ($d in Get-ChildItem 'D:\workspace' -Force -Directory -ErrorAction SilentlyContinue) {
  $size = (Get-ChildItem $d.FullName -Force -Recurse -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
  [PSCustomObject]@{Path=$d.FullName; SizeGB=[math]::Round($size/1GB,1)}
}
$rows | Sort-Object SizeGB -Descending | Select-Object -First 20 | Format-Table -AutoSize
