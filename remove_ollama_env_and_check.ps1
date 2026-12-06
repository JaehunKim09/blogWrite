[Environment]::SetEnvironmentVariable('OLLAMA_HOST', $null, 'User')
Write-Host "OLLAMA_HOST_USER=$([Environment]::GetEnvironmentVariable('OLLAMA_HOST','User'))"
Write-Host '=== Top AppData Local ==='
$base='C:\Users\kknuh\AppData\Local'
$rows = foreach($d in Get-ChildItem $base -Force -Directory -ErrorAction SilentlyContinue){
  $size=(Get-ChildItem $d.FullName -Force -Recurse -ErrorAction SilentlyContinue | Where-Object { -not $_.PSIsContainer } | Measure-Object -Property Length -Sum).Sum
  [PSCustomObject]@{Path=$d.FullName; SizeGB=[math]::Round($size/1GB,1)}
}
$rows | Sort-Object SizeGB -Descending | Select-Object -First 25 | Format-Table -AutoSize
Write-Host '=== Largest files on C: over 1GB ==='
Get-ChildItem C:\ -Force -Recurse -ErrorAction SilentlyContinue | Where-Object { -not $_.PSIsContainer -and $_.Length -gt 1GB } | Sort-Object Length -Descending | Select-Object -First 25 FullName,@{Name='SizeGB';Expression={[math]::Round($_.Length/1GB,1)}} | Format-Table -AutoSize
