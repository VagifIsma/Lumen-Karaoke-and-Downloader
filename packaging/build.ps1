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
$files = @('app.py','analysis_audio.py','converter.py','stems.py','karaoke.py','studio.py','phone_link.py','video_export.py','ui','LICENSE','packaging\windows.txt','packaging\verify_install.py',"$tools\uv.exe","$tools\uv-LICENSE.txt")
Compress-Archive -Path $files -DestinationPath "$build\payload.zip" -Force
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $compiler /nologo /win32icon:packaging\lumen.ico /target:winexe /platform:x64 /optimize+ /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:Microsoft.CSharp.dll "/resource:$build\payload.zip,payload.zip" "/out:$build\Lumen-Setup.exe" packaging\Setup.cs
if ($LASTEXITCODE) {throw 'Installer compilation failed'}
$hash = (Get-FileHash "$build\Lumen-Setup.exe").Hash.ToLowerInvariant()
"$hash  Lumen-Setup.exe" | Set-Content -Encoding ascii "$build\SHA256SUMS.txt"
Get-Item "$build\Lumen-Setup.exe" | Select-Object FullName,Length
