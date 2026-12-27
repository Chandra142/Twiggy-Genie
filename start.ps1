# Starts both Twiggy Genie backend (FastAPI + MCP on :8000) and frontend (Vite on :5173).
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Ensuring SQLite database is seeded (idempotent)..." -ForegroundColor Cyan
& "$Root\backend\.venv\Scripts\python.exe" "$Root\backend\scripts\seed.py"

Write-Host "Starting backend + MCP server on http://127.0.0.1:8000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\backend'; .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000"

Write-Host "Starting frontend on http://127.0.0.1:5173 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$Root\frontend'; npm run dev -- --host 127.0.0.1 --port 5173"

Write-Host ""
Write-Host "Twiggy Genie is starting!" -ForegroundColor Yellow
Write-Host "  Frontend : http://127.0.0.1:5173"
Write-Host "  API Docs : http://127.0.0.1:8000/docs"
Write-Host "  MCP      : http://127.0.0.1:8000/mcp"
Write-Host "  Demo login: demo@twiggygenie.local / DemoUser@123"
