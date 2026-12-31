$ErrorActionPreference = "Stop"
python -m pip install -U pip
pip install -e ".[desktop,fallback]" pyinstaller
pyinstaller --noconfirm installer/theory_studio.spec
$iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if (!(Test-Path $iscc)) { $iscc = "ISCC.exe" }
& $iscc installer/theory_studio.iss
Get-ChildItem dist/TheoryStudio-Setup-*.exe
