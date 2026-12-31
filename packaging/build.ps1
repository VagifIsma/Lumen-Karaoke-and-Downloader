$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$build = Join-Path $PWD '.venv\release'
$tools = Join-Path $build 'tools'
New-Item -ItemType Directory -Force $tools | Out-Null
$uvZip = Join-Path $build 'uv.zip'
if (!(Test-Path $uvZip)) {
    Invoke-WebRequest https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip -OutFile $uvZip
}
if ((Get-FileHash $uvZip).Hash -ne '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f') {throw 'Wrong uv hash'}
Expand-Archive -LiteralPath $uvZip -DestinationPath $tools -Force
if (!(Test-Path "$tools\uv-LICENSE.txt")) {
    Invoke-WebRequest 'https://raw.githubusercontent.com/astral-sh/uv/0.14.0/LICENSE-MIT' -OutFile "$tools\uv-LICENSE.txt"
}
$core = @('app.py','accelerator.py','updater.py','analysis_audio.py','converter.py','stems.py','karaoke.py','studio.py','phone_link.py','video_export.py','ui','LICENSE','packaging\windows.txt' ,'packaging\verify_install.py')
$files = $core + @("$tools\uv.exe","$tools\uv-LICENSE.txt")
Compress-Archive -Path $files -DestinationPath "$build\payload.zip" -Force
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $compiler /nologo /win32icon:packaging\lumen.ico /target:winexe /platform:x64 /optimize+ /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:Microsoft.CSharp.dll "/resource:$build\payload.zip,payload.zip" "/out:$build\Lumen-Setup.exe" packaging\Setup.cs
if ($LASTEXITCODE) {throw 'Installer compilation failed'}
$version = [regex]::Match((Get-Content updater.py -Raw), 'VERSION = "([0-9.]+)"').Groups[1].Value
if (!$version -or !(Select-String -Path packaging\Setup.cs -SimpleMatch "AssemblyVersion(`"$version.0`")")) {throw 'Version mismatch'}
Compress-Archive -Path $core -DestinationPath "$build\changes.zip" -Force
"[assembly: System.Reflection.AssemblyVersion(`"$version.0`")]" | Set-Content -Encoding ascii "$build\Version.cs"
& $compiler /nologo /win32icon:packaging\lumen.ico /target:winexe /platform:x64 /optimize+ /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll "/resource:$build\changes.zip,changes.zip" "/out:$build\Lumen-Update.exe" packaging\Update.cs "$build\Version.cs"
if ($LASTEXITCODE) {throw 'Updater compilation failed'}
$checksums = foreach ($file in 'Lumen-Setup.exe','Lumen-Update.exe') {
    $hash = (Get-FileHash "$build\$file").Hash.ToLowerInvariant()
    "$hash  $file"
}
$checksums | Set-Content -Encoding ascii "$build\SHA256SUMS.txt"
Get-Item "$build\Lumen-Setup.exe","$build\Lumen-Update.exe" | Select-Object FullName,Length
