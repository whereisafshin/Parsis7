$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$py=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $py -m PyInstaller --version
if($LASTEXITCODE -ne 0){throw 'Install requirements-build.txt in the project virtual environment first.'}
& $py -m PyInstaller --noconfirm --onedir --windowed --noupx --name Parsis7 --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets --exclude-module PySide6.QtWebEngineQuick --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --specpath build --workpath build\pyinstaller --distpath dist main.py
if($LASTEXITCODE -ne 0){throw 'Packaging failed'}
Write-Output "Build complete: dist\Parsis7\Parsis7.exe"
