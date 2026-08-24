$interval = $args[0]
$baseUrl = "https://data.binance.vision/data/futures/um/monthly/klines/SOLUSDT/$interval"
$destDir = "C:\Users\Sandeep\Documents\Trading project\SOLUSDT\klines\$interval"

if (!(Test-Path $destDir)) {
    New-Item -ItemType Directory -Path $destDir | Out-Null
}

for ($m = 1; $m -le 12; $m++) {
    $month = $m.ToString("D2")
    $file = "SOLUSDT-$interval-2024-$month.zip"
    $url = "$baseUrl/$file"
    $out = Join-Path $destDir $file

    if (Test-Path $out) {
        Write-Host "[SKIP] $file"
        continue
    }

    Write-Host "[DL] $file ..."
    try {
        Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing
        $f = Get-Item $out
        Write-Host "[OK] $([math]::Round($f.Length/1MB,1)) MB"
    } catch {
        Write-Host "[FAIL] $($_.Exception.Message)"
    }
}
Write-Host "Done: $interval"
