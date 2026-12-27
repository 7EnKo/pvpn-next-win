param(
  [string]$Jar = "$env:LOCALAPPDATA\Programs\PVPN-Next\app\pvpn-next.jar",
  [string]$Java = "C:\Program Files\Java\jdk-17\bin\java.exe",
  [int]$PerCountry = 1,
  [string]$Out = "$env:USERPROFILE\pvpn-itest.csv",
  [string[]]$Only = @()
)
# Интеграционный тест: подключение к каждому бесплатному серверу через CLI,
# проверка службы туннеля и реального трафика (внешний IP + google.com).
$ErrorActionPreference = 'Continue'
function Invoke-Cli([string[]]$a) {
  $out = & $Java -jar $Jar @a 2>&1 | Out-String
  return @{ code = $LASTEXITCODE; out = $out }
}
function Svc {
  $s = Get-Service 'AmneziaWGTunnel$pvpn-next' -ErrorAction SilentlyContinue
  if ($s) { return $s.Status } else { return 'none' }
}
function Ip { return (curl.exe -s -m 8 https://api.ipify.org) }
function Google { return (curl.exe -s -o NUL -w "%{http_code}" -m 8 https://www.google.com) }

$json = Join-Path $env:LOCALAPPDATA 'PVPN-Next\servers.json'
$all = Get-Content $json -Raw | ConvertFrom-Json
$free = $all | Where-Object { $_.Tier -eq 0 }
$hostIp = Ip
"host_ip=$hostIp" | Set-Content $Out
"country,server,connect,service,exit_ip,traffic,google" | Add-Content $Out

$countries = $free | Group-Object ExitCountry | Sort-Object Name
foreach ($g in $countries) {
  $cc = $g.Name
  if ($Only.Count -gt 0 -and $Only -notcontains $cc) { continue }
  $cands = $g.Group | Sort-Object { [int]$_.Load } | Select-Object -First $PerCountry
  foreach ($srv in $cands) {
    $r = Invoke-Cli @('disconnect')
    Start-Sleep -Seconds 1
    $c = Invoke-Cli @('connect', $srv.Name)
    "connect $($srv.Name) code=$($c.code) out=$($c.out -replace "\r?\n", " | ")" | Add-Content "$Out.log"
    Start-Sleep -Seconds 3
    $svc = Svc
    $ip = Ip
    $gcode = Google
    $traffic = if ($ip -and $ip -ne $hostIp) { 'ok' } else { 'no' }
    "$cc,$($srv.Name),$($c.code),$svc,$ip,$traffic,$gcode" | Add-Content $Out
    Cli @('disconnect') | Out-Null
    Start-Sleep -Seconds 2
  }
}
"done" | Add-Content $Out
