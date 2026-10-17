# Run from repository root after installing and starting Docker Desktop.
$ErrorActionPreference = 'Stop'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  throw 'Docker not found. Install Docker Desktop and enable Linux containers.'
}
Write-Host 'Starting Arabic AI Voice Studio on localhost:3000 ...'
docker compose up --build
