Add-Type -AssemblyName System.IO.Compression.FileSystem

# Check 1m klines format
$zip = [System.IO.Compression.ZipFile]::OpenRead('C:\Users\Sandeep\Documents\Trading project\SOLUSDT\klines\1m\SOLUSDT-1m-2024-01.zip')
$entry = $zip.Entries[0]
$stream = $entry.Open()
$reader = New-Object System.IO.StreamReader($stream)
$h = $reader.ReadLine(); $r1 = $reader.ReadLine(); $r2 = $reader.ReadLine()
$reader.Close(); $stream.Close(); $zip.Dispose()
Write-Host "=== 1m KLINES ==="
Write-Host "Header: $h"
Write-Host "Row 1:  $r1"
Write-Host "Row 2:  $r2"

# Check 5m klines format
$zip2 = [System.IO.Compression.ZipFile]::OpenRead('C:\Users\Sandeep\Documents\Trading project\SOLUSDT\klines\5m\SOLUSDT-5m-2024-01.zip')
$entry2 = $zip2.Entries[0]
$stream2 = $entry2.Open()
$reader2 = New-Object System.IO.StreamReader($stream2)
$h2 = $reader2.ReadLine(); $r1b = $reader2.ReadLine(); $r2b = $reader2.ReadLine()
$reader2.Close(); $stream2.Close(); $zip2.Dispose()
Write-Host "`n=== 5m KLINES ==="
Write-Host "Header: $h2"
Write-Host "Row 1:  $r1b"
Write-Host "Row 2:  $r2b"

# Check funding rate format
$zip3 = [System.IO.Compression.ZipFile]::OpenRead('C:\Users\Sandeep\Documents\Trading project\SOLUSDT\funding\SOLUSDT-fundingRate-2024-01.zip')
$entry3 = $zip3.Entries[0]
$stream3 = $entry3.Open()
$reader3 = New-Object System.IO.StreamReader($stream3)
$h3 = $reader3.ReadLine(); $r1c = $reader3.ReadLine(); $r2c = $reader3.ReadLine()
$reader3.Close(); $stream3.Close(); $zip3.Dispose()
Write-Host "`n=== FUNDING RATE ==="
Write-Host "Header: $h3"
Write-Host "Row 1:  $r1c"
Write-Host "Row 2:  $r2c"

# Check metrics (already know but confirm columns)
$zip4 = [System.IO.Compression.ZipFile]::OpenRead('C:\Users\Sandeep\Documents\Trading project\SOLUSDT\open_interest\daily\SOLUSDT-metrics-2024-01-01.zip')
$entry4 = $zip4.Entries[0]
$stream4 = $entry4.Open()
$reader4 = New-Object System.IO.StreamReader($stream4)
$h4 = $reader4.ReadLine(); $r1d = $reader4.ReadLine(); $r2d = $reader4.ReadLine()
$reader4.Close(); $stream4.Close(); $zip4.Dispose()
Write-Host "`n=== METRICS (OI + Ratios) ==="
Write-Host "Header: $h4"
Write-Host "Row 1:  $r1d"
Write-Host "Row 2:  $r2d"
