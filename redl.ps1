$url = "https://data.binance.vision/data/futures/um/monthly/aggTrades/SOLUSDT/SOLUSDT-aggTrades-2024-03.zip"
$out = "C:\Users\Sandeep\Documents\Trading project\SOLUSDT\aggTrades\SOLUSDT-aggTrades-2024-03.zip"
Remove-Item $out -ErrorAction SilentlyContinue
Write-Host "Re-downloading March..."
Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing
$f = Get-Item $out
Write-Host "Done. Size: $([math]::Round($f.Length/1MB,1)) MB"
