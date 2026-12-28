$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (Test-Path '.local\pg\PG_VERSION') {
    $ctl = 'C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe'
    & $ctl -D .local/pg status
    if ($LASTEXITCODE -ne 0) {
        & $ctl -D .local/pg -l .local/postgres.log -o "-h 127.0.0.1 -p 55432" start
        if ($LASTEXITCODE) { throw 'PostgreSQL did not start. Check .local/postgres.log.' }
    }
}
& $python manage.py runserver 127.0.0.1:8000
