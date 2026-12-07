$targets = @(
  "$env:LOCALAPPDATA\NVIDIA\DXCache",
  "$env:LOCALAPPDATA\NVIDIA\GLCache",
  "$env:APPDATA\npm-cache",
  "$env:LOCALAPPDATA\npm-cache",
  "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Cache",
  "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Code Cache",
  "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\GPUCache",
  "$env:LOCALAPPDATA\Google\Chrome\User Data\Default\Service Worker\CacheStorage",
  "C:\Windows\Temp",
  "$env:TEMP"
)
$rows = foreach($p in $targets){
  if(Test-Path $p){
    $size=(Get-ChildItem $p -Force -Recurse -ErrorAction SilentlyContinue | Where-Object { -not $_.PSIsContainer } | Measure-Object -Property Length -Sum).Sum
    [PSCustomObject]@{Path=$p; SizeGB=[math]::Round($size/1GB,2); SizeMB=[math]::Round($size/1MB,0)}
  } else {
    [PSCustomObject]@{Path=$p; SizeGB=0; SizeMB=0}
  }
}
$rows | Sort-Object SizeGB -Descending | Format-Table -AutoSize
$total=($rows | Measure-Object -Property SizeMB -Sum).Sum
Write-Host "TOTAL_ESTIMATE_GB=$([math]::Round($total/1024,2))"
