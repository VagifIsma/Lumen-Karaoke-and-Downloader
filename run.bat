@echo off
setlocal
cd /d "%~dp0"
title Lumen

rem Prefer Python 3.12, 3.11 or 3.10: stem splitting (PyTorch 2.2) needs one of them.
set "PYCMD="
for %%V in (3.12 3.11 3.10) do (
  if not defined PYCMD (
    py -%%V -c "import sys" >nul 2>&1 && set "PYCMD=py -%%V"
  )
)
if not defined PYCMD (
  where python >nul 2>&1 && set "PYCMD=python"
)
if not defined PYCMD (
  echo Python was not found. Install Python 3.12, then run this again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Setting up Lumen for the first time. This can take a minute...
  %PYCMD% -m venv .venv
  if errorlevel 1 (
    echo Could not create a virtual environment.
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Could not install dependencies.
    pause
    exit /b 1
  )
)

if exist ".no_stems" goto launch
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info < (3,13) else 1)" 1>nul 2>nul
if errorlevel 1 (
  echo Stem splitting needs Python 3.10 to 3.12. Continuing without it.
  goto launch
)
".venv\Scripts\python.exe" -c "import torch, demucs, numpy" 1>nul 2>nul
if errorlevel 1 (
  echo Installing Demucs. This can take several minutes...
  nvidia-smi 1>nul 2>nul
  if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install torch==2.2.2 torchaudio==2.2.2
  ) else (
    echo Installing GPU PyTorch for your NVIDIA card...
    ".venv\Scripts\python.exe" -m pip install torch==2.2.2 torchaudio==2.2.2 --index-url https://download.pytorch.org/whl/cu121
    if errorlevel 1 ".venv\Scripts\python.exe" -m pip install torch==2.2.2 torchaudio==2.2.2
  )
  ".venv\Scripts\python.exe" -m pip install demucs "numpy<2"
  if errorlevel 1 (
    echo Could not install stem tools. Continuing without stem splitting.
    echo skipped> ".no_stems"
  ) else (
    nvidia-smi 1>nul 2>nul
    if not errorlevel 1 (
      echo Making sure the GPU PyTorch build is still in place...
      ".venv\Scripts\python.exe" -m pip install torch==2.2.2 torchaudio==2.2.2 --index-url https://download.pytorch.org/whl/cu121
    )
  )
) else (
  nvidia-smi 1>nul 2>nul
  if not errorlevel 1 (
    ".venv\Scripts\python.exe" -c "import torch, sys; sys.exit(0 if torch.cuda.is_available() else 1)" 1>nul 2>nul
    if errorlevel 1 (
      echo Switching PyTorch to the GPU build...
      ".venv\Scripts\python.exe" -m pip install torch==2.2.2 torchaudio==2.2.2 --index-url https://download.pytorch.org/whl/cu121
    )
  )
)

:launch
".venv\Scripts\python.exe" -c "import aiohttp, qrcode, PIL" 2>nul
if errorlevel 1 ".venv\Scripts\python.exe" -m pip install "aiohttp>=3.11,<4" "qrcode[pil]>=8,<9"
if not exist ".no_stems" (
  ".venv\Scripts\python.exe" -c "import sys; sys.version_info >= (3,13) and sys.exit(0); from importlib.metadata import version; sys.exit(version('av') != '16.1.0' or version('faster-whisper') != '1.2.1')" 2>nul
  if errorlevel 1 (
    echo Installing local lyric recognition...
    ".venv\Scripts\python.exe" -m pip install "faster-whisper==1.2.1" "av==16.1.0" "numpy<2"
    if errorlevel 1 echo Sing along unavailable. Retry setup on the next launch.
  )
)
".venv\Scripts\python.exe" app.py
if errorlevel 1 pause
