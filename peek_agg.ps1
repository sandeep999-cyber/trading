Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead('C:\Users\Sandeep\Documents\Trading project\SOLUSDT\aggTrades\SOLUSDT-aggTrades-2024-01.zip')
$entry = $zip.Entries[0]
$stream = $entry.Open()
$reader = New-Object System.IO.StreamReader($stream)
$line1 = $reader.ReadLine()
$line2 = $reader.ReadLine()
$line3 = $reader.ReadLine()
$line4 = $reader.ReadLine()
$line5 = $reader.ReadLine()
$reader.Close()
$stream.Close()
$zip.Dispose()
Write-Host "Header: $line1"
Write-Host "Row 1:  $line2"
Write-Host "Row 2:  $line3"
Write-Host "Row 3:  $line4"
Write-Host "Row 4:  $line5"
