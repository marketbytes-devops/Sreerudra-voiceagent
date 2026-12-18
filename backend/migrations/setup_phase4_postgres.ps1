$ErrorActionPreference = "Stop"

Set-Location E:\sreerudra-receptionist
Write-Host "Starting PostgreSQL 16 and Redis 7 containers..."
docker compose up -d db redis

for ($i = 0; $i -lt 30; $i++) {
    docker compose exec -T db pg_isready -U postgres 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 1
}

Write-Host "Resetting clean sreerudra database and loading docs/05_Database/schema.sql..."
docker compose exec -T db psql -U postgres -c "DROP DATABASE IF EXISTS sreerudra WITH (FORCE);"
docker compose exec -T db psql -U postgres -c "CREATE DATABASE sreerudra;"
Get-Content -Raw docs\05_Database\schema.sql | docker compose exec -T db psql -U postgres -d sreerudra -v ON_ERROR_STOP=1

Write-Host "Running schema checks (docs/05_Database/test_schema.sql)..."
Get-Content -Raw docs\05_Database\test_schema.sql | docker compose exec -T db psql -U postgres -d sreerudra -v ON_ERROR_STOP=1

Write-Host "Loading application runtime schema (backend/migrations/pg_app_tables.sql)..."
Get-Content -Raw backend\migrations\pg_app_tables.sql | docker compose exec -T db psql -U postgres -d sreerudra -v ON_ERROR_STOP=1
