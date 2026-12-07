# Set up an isolated Chopify v1.4.0 checkout on Windows.
# Review this script before running. It does not download or process any videos.
$ErrorActionPreference = "Stop"

param(
    [string]$InstallRoot = "$env:USERPROFILE\AI\chopify",
    [switch]$InstallDependencies
)

$Python = Get-Command py -ErrorAction SilentlyContinue
if (-not $Python) {
    throw "Python launcher 'py' was not found. Install Python 3.11 x64 first."
}
$Git = Get-Command git -ErrorAction SilentlyContinue
if (-not $Git) {
    throw "Git was not found. Install Git for Windows first."
}
$FFmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
$FFprobe = Get-Command ffprobe -ErrorAction SilentlyContinue
if (-not $FFmpeg -or -not $FFprobe) {
    Write-Warning "FFmpeg/ffprobe not found on PATH. Install a full FFmpeg build before running Chopify."
}

$Parent = Split-Path -Parent $InstallRoot
New-Item -ItemType Directory -Force -Path $Parent | Out-Null
if (Test-Path $InstallRoot) {
    throw "Target already exists: $InstallRoot. Inspect it manually; this script will not overwrite it."
}

Write-Host "Cloning reviewed release tag v1.4.0..."
git clone --depth 1 --branch v1.4.0 https://github.com/mehbul/chopify.git $InstallRoot
if ($LASTEXITCODE -ne 0) { throw "Git clone failed." }

Push-Location $InstallRoot
try {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create Python 3.11 virtual environment." }

    & ".\.venv\Scripts\python.exe" --version
    Write-Host "Checkout ready at $InstallRoot"
    Write-Host "Pinned release: v1.4.0"
    Write-Host "No media has been downloaded or processed."

    if ($InstallDependencies) {
        Write-Warning "This will install Python packages from the pinned repository requirements."
        $answer = Read-Host "Type INSTALL to continue"
        if ($answer -ne "INSTALL") { throw "Dependency installation cancelled." }
        & ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
        if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed." }
        & ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
        if ($LASTEXITCODE -ne 0) { throw "Chopify dependency installation failed." }
        & ".\.venv\Scripts\python.exe" -m compileall -q chopify.py dashboard.py projects.py captions.py branding.py semantic.py download_and_transcribe.py score_clips.py render_clips.py tighten.py
        if ($LASTEXITCODE -ne 0) { throw "Python compile check failed." }
        Write-Host "Dependencies installed and Python compile check passed."
    } else {
        Write-Host "Dependencies not installed. Re-run with -InstallDependencies after reviewing requirements.txt."
    }
}
finally {
    Pop-Location
}
