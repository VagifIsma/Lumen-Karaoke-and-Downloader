# Exercise rollback with a locked version marker, then update the same fixture.
# Run build.ps1 and Lumen-Setup.exe --verify first.
param([string]$PreviousVersion = '1.3.0')
$ErrorActionPreference = 'Stop'
$release = (Resolve-Path (Join-Path $PSScriptRoot '..\.venv\release')).Path
if ($PreviousVersion -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid fixture version' }
$source = Join-Path $release "verification\$PreviousVersion"
$target = Join-Path $release 'patch-test'
$package = Join-Path $release 'Lumen-Update.exe'
$version = (Get-Item $package).VersionInfo.ProductVersion -replace '\.0$',''
New-Item -ItemType Directory -Path $target -Force | Out-Null
foreach ($file in 'app.py','lumen.files','lumen.version','windows.txt') {
    Copy-Item -LiteralPath (Join-Path $source $file) -Destination $target -Force
}
Copy-Item -LiteralPath "$source\ui" -Destination $target -Recurse -Force
$before = (Get-FileHash "$target\app.py").Hash
$lock = [IO.File]::Open("$target\lumen.version",'Open','Read','Read')
try {
    $proc = Start-Process $package -ArgumentList '--verify' -PassThru -Wait -WindowStyle Hidden
    if (!$proc.ExitCode) {throw 'Expected the locked file to stop the update'}
} finally { $lock.Dispose() }
if ((Get-FileHash "$target\app.py").Hash -ne $before) {throw 'Rollback failed'}
Get-Content "$target\update.log" -TotalCount 2
$proc = Start-Process $package -ArgumentList '--verify' -PassThru -Wait -WindowStyle Hidden
if ($proc.ExitCode) {Get-Content "$target\update.log"; throw 'Patch failed'}
if ((Get-Content "$target\lumen.version") -ne $version) {throw 'Version mismatch'}
$reference = Join-Path $release "verification\$version"
foreach ($file in 'app.py','updater.py','ui\index.html','ui\lyrics.js') {
    if ((Get-FileHash "$target\$file").Hash -ne (Get-FileHash "$reference\$file").Hash) {throw "Unexpected $file"}
}
"Rollback and migration verified ($PreviousVersion to $version)"
